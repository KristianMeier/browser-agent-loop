def find(obs, role, name_part):
    return next(e for e in obs.elements if e["role"] == role and name_part in e["name"])


def test_observation_has_ids_roles_and_names(session, site_url):
    session.navigate(site_url + "/shop")
    obs = session.observe()
    assert obs.url == site_url + "/shop"
    assert obs.title == "Stofbutikken"
    search = find(obs, "searchbox", "Søg")
    assert search["id"] >= 1
    find(obs, "button", "Søg")
    find(obs, "link", "Se alle produkter")
    text = obs.to_text()
    assert f'[{search["id"]}] searchbox "Søg"' in text
    assert "Velkommen til Stofbutikken" in text
    # Ingen HTML i det, modellen ser
    assert "<" not in obs.text


def test_select_shows_options(session, site_url):
    session.navigate(site_url + "/shop/produkt/11")
    obs = session.observe()
    select = find(obs, "combobox", "Størrelse")
    assert select["options"] == ["S", "M"]
    assert "options: S, M" in obs.to_text()


def test_only_text_in_viewport_and_scroll_reveals_more(session, site_url):
    session.navigate(site_url + "/blog/sporvogne")
    obs = session.observe()
    assert "hestesporvogn" in obs.text
    assert "1. april 1972" not in obs.text
    assert obs.text_outside_view > 0
    assert "uden for synsfeltet" in obs.to_text()
    for _ in range(10):
        if not session.scroll("down").ok:
            break
    obs = session.observe()
    assert "1. april 1972" in obs.text
    assert "hestesporvogn" not in obs.text


def test_text_limit(session, site_url):
    session.text_limit = 50
    session.navigate(site_url + "/blog/sporvogne")
    obs = session.observe()
    assert obs.text_truncated and len(obs.text) == 50
    assert "teksten er forkortet" in obs.to_text()


def test_closed_details_hide_answer_until_clicked(session, site_url):
    session.navigate(site_url + "/bib/faq")
    obs = session.observe()
    summary = find(obs, "button", "Hvor mange materialer")
    assert summary["expanded"] is False
    assert "30 materialer" not in obs.text
    assert session.click(summary["id"]).ok
    obs = session.observe()
    assert "30 materialer" in obs.text


def test_password_value_is_masked(session, site_url, page):
    session.navigate(site_url + "/bib/konto/login")
    page.fill("#kode", "hemmelig")
    obs = session.observe()
    pw = find(obs, "textbox", "Adgangskode")
    assert pw["value"] == "•••" and "hemmelig" not in obs.to_text()


def test_screenshot_optional(session, site_url):
    session.navigate(site_url + "/shop")
    assert session.observe().screenshot is None
    png = session.observe(screenshot=True).screenshot
    assert png and png[:4] == b"\x89PNG"
