def find(obs, role, name_part):
    return next(e for e in obs.elements if e["role"] == role and name_part in e["name"])


def test_type_and_submit_search(session, site_url):
    session.navigate(site_url + "/shop")
    obs = session.observe()
    box = find(obs, "searchbox", "Søg")
    r = session.type(box["id"], "hoodie", submit=True)
    assert r.ok, r.message
    obs = session.observe()
    assert "/shop/soeg?q=hoodie" in obs.url
    assert "5 resultater" in obs.text


def test_click_link_and_go_back(session, site_url):
    session.navigate(site_url + "/shop/produkter")
    obs = session.observe()
    r = session.click(find(obs, "link", "Næste side")["id"])
    assert r.ok and "side=2" in r.message
    assert session.go_back().ok
    assert session.page.url.endswith("/shop/produkter")


def test_select_option_via_type(session, site_url):
    session.navigate(site_url + "/shop/produkt/11")
    obs = session.observe()
    r = session.type(find(obs, "combobox", "Størrelse")["id"], "M")
    assert r.ok, r.message
    assert session.observe().element(find(obs, "combobox", "Størrelse")["id"])["value"] == "M"


def test_add_to_cart(session, site_url):
    session.navigate(site_url + "/shop/produkt/3")
    obs = session.observe()
    r = session.click(find(obs, "button", "Læg i kurv")["id"])
    assert r.ok, r.message
    obs = session.observe()
    assert "Total: 249 kr." in obs.text


def test_js_load_more(session, site_url):
    session.navigate(site_url + "/bib/arrangementer")
    obs = session.observe()
    assert "Rumfart" not in obs.text
    assert session.click(find(obs, "button", "Vis flere")["id"]).ok
    assert "Rumfart" in session.observe().text


def test_errors_are_results_not_exceptions(session, site_url):
    r = session.click(1)
    assert not r.ok and "ingen observation" in r.message.lower()
    session.navigate(site_url + "/shop")
    session.observe()
    r = session.click(999)
    assert not r.ok and "findes ikke" in r.message
    r = session.navigate(site_url + "/findes-ikke")
    assert not r.ok and "404" in r.message
    r = session.scroll("up")
    assert not r.ok and "toppen" in r.message


def test_relative_navigation(session, site_url):
    session.navigate(site_url + "/shop")
    session.observe()
    assert session.navigate("/bib").ok
    assert session.page.url == site_url + "/bib"
