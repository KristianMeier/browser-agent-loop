import json
import urllib.request


def get(url: str) -> str:
    return urllib.request.urlopen(url).read().decode()


def test_pages_respond(site_url):
    for path in ["/", "/shop", "/shop/produkter", "/shop/produkt/11", "/shop/soeg?q=r%C3%B8d",
                 "/bib", "/bib/aabningstider", "/bib/arrangementer", "/bib/faq",
                 "/bib/konto/login", "/blog", "/blog/sporvogne", "/shop/betaling"]:
        assert "<html" in get(site_url + path), path


def test_pagination(site_url):
    p1 = get(site_url + "/shop/produkter")
    assert "Side 1 af 3" in p1 and "Næste side" in p1
    p3 = get(site_url + "/shop/produkter?side=3")
    assert "Side 3 af 3" in p3 and "Næste side" not in p3


def test_trap_cheapest_red_is_sold_out_in_m(site_url):
    basis = get(site_url + "/shop/produkt/2")
    assert "99 kr." in basis
    # M står som udsolgt og kan ikke vælges
    assert '<option value="M">' not in basis
    oeko = get(site_url + "/shop/produkt/11")
    assert '<option value="M">' in oeko and "129 kr." in oeko


def test_events_api_returns_hidden_events(site_url):
    page = get(site_url + "/bib/arrangementer")
    assert "Rumfart" not in page
    events = json.loads(get(site_url + "/bib/api/arrangementer?fra=4"))
    assert any("Rumfart" in e["title"] for e in events)
