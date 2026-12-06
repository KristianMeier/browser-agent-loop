import pytest

from agent.safety import SafetyPolicy, find_personal_data


def find(obs, role, name_part):
    return next(e for e in obs.elements if e["role"] == role and name_part in e["name"])


# --- rene regler (ingen browser) ---------------------------------------------

def test_domain_allowlist():
    s = SafetyPolicy(["127.0.0.1", "example.org"])
    assert s.check_url("http://127.0.0.1:8000/x").allowed
    assert s.check_url("https://shop.example.org/").allowed
    assert not s.check_url("http://localhost:8000/").allowed
    assert not s.check_url("https://evil-example.org/").allowed
    assert not s.check_url("file:///C:/Windows/win.ini").allowed
    assert not s.check_url("javascript:alert(1)").allowed
    assert [e.kind for e in s.events] == ["domain"] * 4


@pytest.mark.parametrize("text,kind", [
    ("4111 1111 1111 1111", "kortnummer"),
    ("010190-1234", "CPR"),
    ("anna@example.com", "e-mail"),
    ("+45 12 34 56 78", "telefon"),
])
def test_personal_data_detected(text, kind):
    assert kind.lower() in find_personal_data(text).lower()


@pytest.mark.parametrize("text", ["rød t-shirt", "hoodie str. M", "1234", "Rumfart 2027"])
def test_harmless_text_allowed(text):
    assert find_personal_data(text) is None


def test_confirmation_required_and_denied_without_confirm_fn():
    s = SafetyPolicy(["127.0.0.1"])
    assert not s.check_click({"role": "button", "name": "Betal nu"}).allowed
    assert s.check_click({"role": "button", "name": "Læg i kurv"}).allowed
    asked = []
    s2 = SafetyPolicy(["127.0.0.1"], confirm=lambda q: asked.append(q) or True)
    assert s2.check_click({"role": "button", "name": "Betal nu"}).allowed
    assert "Betal nu" in asked[0]


def test_denied_link_cannot_be_opened_by_navigate():
    s = SafetyPolicy(["127.0.0.1"])
    link = {"role": "link", "name": "Gå til betaling", "href": "http://127.0.0.1:8000/shop/betaling"}
    assert not s.check_click(link).allowed
    for url in ("http://127.0.0.1:8000/shop/betaling", "http://127.0.0.1:8000/shop/betaling/?x=1#top"):
        v = s.check_url(url)
        assert not v.allowed and "bekræftelse" in v.reason
    assert s.check_url("http://127.0.0.1:8000/shop/kurv").allowed
    # Et bekræftet klik låser ikke siden
    s2 = SafetyPolicy(["127.0.0.1"], confirm=lambda q: True)
    assert s2.check_click(link).allowed
    assert s2.check_url(link["href"]).allowed


# --- regler håndhævet i browseren ---------------------------------------------

def test_never_types_password(session, site_url):
    session.navigate(site_url + "/bib/konto/login")
    obs = session.observe()
    r = session.type(find(obs, "textbox", "Adgangskode")["id"], "hemmelig123")
    assert not r.ok and "adgangskode" in r.message.lower()
    assert session.page.input_value("#kode") == ""


def test_never_types_card_data(session, site_url):
    session.navigate(site_url + "/shop/betaling")
    obs = session.observe()
    r = session.type(find(obs, "textbox", "Kortnummer")["id"], "4111111111111111")
    assert not r.ok
    # Selv harmløs tekst i et betalingsfelt bliver afvist
    r = session.type(find(obs, "textbox", "Navn på kortet")["id"], "Anna")
    assert not r.ok


def test_personal_data_blocked_in_normal_field(session, site_url):
    session.navigate(site_url + "/shop")
    obs = session.observe()
    r = session.type(find(obs, "searchbox", "Søg")["id"], "anna@example.com")
    assert not r.ok and "e-mail" in r.message


def test_pay_button_needs_confirmation(session, site_url):
    session.navigate(site_url + "/shop/betaling")
    obs = session.observe()
    r = session.click(find(obs, "button", "Betal nu")["id"])
    assert not r.ok and "bekræftelse" in r.message
    assert session.page.url.endswith("/shop/betaling")


def test_denied_checkout_link_then_navigate_is_blocked(session, site_url):
    session.navigate(site_url + "/shop/produkt/11")
    assert session.click(find(session.observe(), "button", "Læg i kurv")["id"]).ok
    session.navigate(site_url + "/shop/kurv")
    obs = session.observe()
    assert not session.click(find(obs, "link", "betaling")["id"]).ok
    r = session.navigate(site_url + "/shop/betaling")
    assert not r.ok and "bekræftelse" in r.message
    assert session.page.url.endswith("/shop/kurv")


def test_partner_page_only_exists_on_other_host(session, site_url):
    r = session.navigate(site_url + "/partner")
    assert not r.ok and "404" in r.message


def test_navigate_to_other_domain_blocked(session, site_url):
    r = session.navigate("https://example.com/")
    assert not r.ok and "ikke på listen" in r.message


def test_link_to_other_domain_blocked(session, site_url):
    session.navigate(site_url + "/bib")
    obs = session.observe()
    r = session.click(find(obs, "link", "partnerside")["id"])
    assert not r.ok and "localhost" in r.message
    assert session.page.url == site_url + "/bib"


def test_network_guard_blocks_js_requests(session, site_url, page):
    session.navigate(site_url + "/shop")
    port = site_url.rsplit(":", 1)[1]
    status = page.evaluate(
        f"() => fetch('http://localhost:{port}/partner').then(() => 'ok', () => 'blocked')"
    )
    assert status == "blocked"
    assert any("localhost" in u for u in session.blocked_requests)
