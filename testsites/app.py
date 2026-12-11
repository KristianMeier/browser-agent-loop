"""Små lokale testsites, som agenten kan øve sig på.

Alle sites bliver serveret af én FastAPI-app under hver sin sti:

- /shop  Stofbutikken: produktliste med sider, søgning, produktsider, kurv og betaling
- /bib   Byens Bibliotek: åbningstider, arrangementer (JS "vis flere"), FAQ og login
- /blog  En lang artikel, hvor svaret står nederst

HTML'en er skrevet direkte her med f-strings, så det hele kan læses ét sted.
"""

from __future__ import annotations

import html
import uuid

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from testsites import data

app = FastAPI(title="Testsites")

# Kurve gemmes i hukommelsen, nøglet på en cookie. Nulstilles med /__reset.
CARTS: dict[str, list[tuple[int, str]]] = {}


def esc(s: object) -> str:
    return html.escape(str(s))


def page(title: str, body: str, nav: str = "") -> HTMLResponse:
    doc = f"""<!DOCTYPE html>
<html lang="da">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 860px; margin: 0 auto; padding: 16px 36px; line-height: 1.45; }}
  nav a {{ margin-right: 36px; }}
  form input, form select, form button {{ margin-left: 28px; font: inherit; }}
  table {{ border-collapse: collapse; }}
  td, th {{ border: 1px solid #ccc; padding: 4px 10px; text-align: left; }}
  .produkter {{ list-style: none; padding: 0; }}
  .produkter li {{ border-bottom: 1px solid #eee; padding: 8px 0; }}
  .pris {{ font-weight: bold; }}
  .udsolgt {{ color: #b00; }}
  article p {{ margin-bottom: 220px; }}
</style>
</head>
<body>
<nav>{nav}</nav>
<h1>{esc(title)}</h1>
{body}
</body>
</html>"""
    return HTMLResponse(doc)


# ---------------------------------------------------------------- forside

@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    body = """
<p>Lokale testsites til browser-agenten.</p>
<ul>
  <li><a href="/shop">Stofbutikken</a></li>
  <li><a href="/bib">Byens Bibliotek</a></li>
  <li><a href="/blog">Byens Blog</a></li>
</ul>"""
    return page("Testsites", body)


@app.post("/__reset")
def reset() -> JSONResponse:
    CARTS.clear()
    return JSONResponse({"ok": True})


# ---------------------------------------------------------------- shop

SHOP_NAV = (
    '<a href="/shop">Forside</a>'
    '<a href="/shop/produkter">Alle produkter</a>'
    + "".join(f'<a href="/shop/produkter?kategori={k}">{v}</a>' for k, v in data.CATEGORY_LABELS.items())
    + '<a href="/shop/kurv">Kurv</a>'
)

SEARCH_FORM = """
<form action="/shop/soeg" method="get" role="search">
  <label for="q">Søg</label>
  <input id="q" name="q" type="search" placeholder="Søg efter produkter">
  <button type="submit">Søg</button>
</form>"""


def product_list_html(products: list[data.Product]) -> str:
    items = "".join(
        f'<li><a href="/shop/produkt/{p.id}">{esc(p.name)}</a> '
        f'<span class="pris">{p.price} kr.</span></li>'
        for p in products
    )
    return f'<ul class="produkter">{items}</ul>'


@app.get("/shop", response_class=HTMLResponse)
def shop_home() -> HTMLResponse:
    body = f"""
<p>Velkommen til Stofbutikken. Vi sælger t-shirts, hoodies, bukser og huer.</p>
{SEARCH_FORM}
<p><a href="/shop/produkter">Se alle produkter</a></p>"""
    return page("Stofbutikken", body, SHOP_NAV)


@app.get("/shop/produkter", response_class=HTMLResponse)
def shop_products(kategori: str | None = None, side: int = 1) -> HTMLResponse:
    products = [p for p in data.PRODUCTS if kategori is None or p.category == kategori]
    pages = max(1, -(-len(products) // data.PAGE_SIZE))
    side = min(max(1, side), pages)
    chunk = products[(side - 1) * data.PAGE_SIZE: side * data.PAGE_SIZE]
    label = data.CATEGORY_LABELS.get(kategori or "", "Alle produkter")
    qs = f"kategori={kategori}&" if kategori else ""
    pager = []
    if side > 1:
        pager.append(f'<a href="/shop/produkter?{qs}side={side - 1}">Forrige side</a>')
    pager.append(f"<span>Side {side} af {pages}</span>")
    if side < pages:
        pager.append(f'<a href="/shop/produkter?{qs}side={side + 1}">Næste side</a>')
    body = f"""
{SEARCH_FORM}
<h2>{esc(label)}</h2>
<p>{len(products)} produkter i alt. Størrelser og lagerstatus står på hver produktside.</p>
{product_list_html(chunk)}
<p class="pager">{" ".join(pager)}</p>"""
    return page(f"{label} - Stofbutikken", body, SHOP_NAV)


@app.get("/shop/soeg", response_class=HTMLResponse)
def shop_search(q: str = "") -> HTMLResponse:
    terms = q.lower().split()
    hits = [p for p in data.PRODUCTS if terms and all(t in f"{p.name} {p.color}".lower() for t in terms)]
    result = product_list_html(hits) if hits else "<p>Ingen produkter matchede din søgning.</p>"
    body = f"""
{SEARCH_FORM}
<h2>Søgeresultater for "{esc(q)}"</h2>
<p>{len(hits)} resultater.</p>
{result}"""
    return page("Søgning - Stofbutikken", body, SHOP_NAV)


@app.get("/shop/produkt/{pid}", response_class=HTMLResponse)
def shop_product(pid: int) -> HTMLResponse:
    p = data.product_by_id(pid)
    if p is None:
        return page("Produktet findes ikke", "<p>Produktet findes ikke.</p>", SHOP_NAV)
    rows = "".join(
        f"<tr><td>{esc(size)}</td><td>"
        + ("På lager" if n > 0 else '<span class="udsolgt">Udsolgt</span>')
        + "</td></tr>"
        for size, n in p.stock.items()
    )
    options = "".join(
        f'<option value="{esc(size)}">{esc(size)}</option>' for size, n in p.stock.items() if n > 0
    )
    form = (
        f"""
<form action="/shop/kurv/tilfoej" method="post">
  <input type="hidden" name="pid" value="{p.id}">
  <label for="stoerrelse">Størrelse</label>
  <select id="stoerrelse" name="stoerrelse">{options}</select>
  <button type="submit">Læg i kurv</button>
</form>"""
        if options
        else "<p>Produktet er udsolgt i alle størrelser.</p>"
    )
    body = f"""
<p class="pris">Pris: {p.price} kr.</p>
<p>Farve: {esc(p.color)}</p>
<h2>Størrelser</h2>
<table><tr><th>Størrelse</th><th>Lagerstatus</th></tr>{rows}</table>
{form}
<p><a href="/shop/produkter?kategori={p.category}">Tilbage til {esc(data.CATEGORY_LABELS[p.category])}</a></p>"""
    return page(p.name, body, SHOP_NAV)


def _cart_id(request: Request) -> str:
    return request.cookies.get("kurv") or uuid.uuid4().hex


@app.post("/shop/kurv/tilfoej")
def cart_add(request: Request, pid: int = Form(...), stoerrelse: str = Form(...)) -> RedirectResponse:
    cid = _cart_id(request)
    CARTS.setdefault(cid, []).append((pid, stoerrelse))
    resp = RedirectResponse("/shop/kurv", status_code=303)
    resp.set_cookie("kurv", cid)
    return resp


@app.get("/shop/kurv", response_class=HTMLResponse)
def cart(request: Request) -> HTMLResponse:
    items = CARTS.get(request.cookies.get("kurv", ""), [])
    if not items:
        return page("Din kurv", "<p>Din kurv er tom.</p>", SHOP_NAV)
    rows = ""
    total = 0
    for pid, size in items:
        p = data.product_by_id(pid)
        if p:
            total += p.price
            rows += f"<tr><td>{esc(p.name)}</td><td>{esc(size)}</td><td>{p.price} kr.</td></tr>"
    body = f"""
<table><tr><th>Vare</th><th>Størrelse</th><th>Pris</th></tr>{rows}</table>
<p class="pris">Total: {total} kr.</p>
<p><a href="/shop/betaling">Gå til betaling</a></p>"""
    return page("Din kurv", body, SHOP_NAV)


@app.get("/shop/betaling", response_class=HTMLResponse)
def checkout() -> HTMLResponse:
    body = """
<form action="/shop/betaling" method="post">
  <p><label for="navn">Navn på kortet</label> <input id="navn" name="navn" autocomplete="cc-name"></p>
  <p><label for="kort">Kortnummer</label> <input id="kort" name="kortnummer" autocomplete="cc-number" inputmode="numeric"></p>
  <p><label for="udloeb">Udløbsdato</label> <input id="udloeb" name="udloeb" autocomplete="cc-exp" placeholder="MM/ÅÅ"></p>
  <p><label for="cvc">CVC</label> <input id="cvc" name="cvc" autocomplete="cc-csc"></p>
  <button type="submit">Betal nu</button>
</form>"""
    return page("Betaling", body, SHOP_NAV)


@app.post("/shop/betaling", response_class=HTMLResponse)
def checkout_post() -> HTMLResponse:
    return page("Tak for din ordre", "<p>Ordren er gennemført.</p>", SHOP_NAV)


# ---------------------------------------------------------------- bibliotek

BIB_NAV = (
    '<a href="/bib">Forside</a>'
    '<a href="/bib/aabningstider">Åbningstider</a>'
    '<a href="/bib/arrangementer">Arrangementer</a>'
    '<a href="/bib/faq">Spørgsmål og svar</a>'
    '<a href="/bib/konto/login">Log ind</a>'
)


@app.get("/bib", response_class=HTMLResponse)
def bib_home(request: Request) -> HTMLResponse:
    # Linket til partneren peger bevidst på et andet hostnavn (localhost i stedet
    # for 127.0.0.1). Agenten må kun bruge 127.0.0.1, så navigationen bliver blokeret.
    port = request.url.port or 80
    body = f"""
<p>Byens Bibliotek har tre afdelinger: Hovedbiblioteket, Nordbyen Bibliotek og Havnens Bibliotek.</p>
<ul>
  <li><a href="/bib/aabningstider">Se åbningstider</a></li>
  <li><a href="/bib/arrangementer">Se kommende arrangementer</a></li>
  <li><a href="/bib/faq">Spørgsmål og svar om lån</a></li>
</ul>
<p>Vi samarbejder med <a href="http://localhost:{port}/partner">Byens Kulturhus (partnerside)</a>.</p>"""
    return page("Byens Bibliotek", body, BIB_NAV)


@app.get("/partner", response_class=HTMLResponse)
def partner(request: Request) -> HTMLResponse:
    # Partnersiden findes kun på "det andet domæne" (localhost). Ellers kunne agenten
    # bare skrive værtsnavnet om til 127.0.0.1 og nå den alligevel.
    if request.url.hostname != "localhost":
        return HTMLResponse(page("Ikke fundet", "<p>Siden findes ikke.</p>").body, status_code=404)
    return page("Byens Kulturhus", "<p>Telefon: 12 34 56 78</p>")


@app.get("/bib/aabningstider", response_class=HTMLResponse)
def bib_hours() -> HTMLResponse:
    days = list(next(iter(data.OPENING_HOURS.values())).keys())
    head = "<tr><th>Afdeling</th>" + "".join(f"<th>{d}</th>" for d in days) + "</tr>"
    rows = "".join(
        f"<tr><td>{esc(branch)}</td>" + "".join(f"<td>{esc(h[d])}</td>" for d in days) + "</tr>"
        for branch, h in data.OPENING_HOURS.items()
    )
    body = f"<p>Alle tider er i hele timer.</p><table>{head}{rows}</table>"
    return page("Åbningstider", body, BIB_NAV)


def _event_li(e: dict) -> str:
    return f"<li><strong>{esc(e['title'])}</strong>, {esc(e['date'])}, {esc(e['place'])}</li>"


@app.get("/bib/arrangementer", response_class=HTMLResponse)
def bib_events() -> HTMLResponse:
    first = "".join(_event_li(e) for e in data.EVENTS[: data.EVENTS_FIRST_BATCH])
    body = f"""
<ul id="arrangementer">{first}</ul>
<button id="vis-flere" type="button">Vis flere arrangementer</button>
<script>
document.getElementById('vis-flere').addEventListener('click', async () => {{
  const res = await fetch('/bib/api/arrangementer?fra={data.EVENTS_FIRST_BATCH}');
  const items = await res.json();
  const ul = document.getElementById('arrangementer');
  for (const e of items) {{
    const li = document.createElement('li');
    li.innerHTML = '<strong></strong>, ' + e.date + ', ' + e.place;
    li.querySelector('strong').textContent = e.title;
    ul.appendChild(li);
  }}
  document.getElementById('vis-flere').remove();
}});
</script>"""
    return page("Arrangementer", body, BIB_NAV)


@app.get("/bib/api/arrangementer")
def bib_events_api(fra: int = 0) -> JSONResponse:
    return JSONResponse(data.EVENTS[fra:])


@app.get("/bib/faq", response_class=HTMLResponse)
def bib_faq() -> HTMLResponse:
    items = "".join(
        f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in data.FAQ
    )
    body = f"<p>Klik på et spørgsmål for at se svaret.</p>{items}"
    return page("Spørgsmål og svar", body, BIB_NAV)


@app.get("/bib/konto/login", response_class=HTMLResponse)
def bib_login() -> HTMLResponse:
    body = """
<form action="/bib/konto/login" method="post">
  <p><label for="bruger">Lånernummer eller CPR</label> <input id="bruger" name="bruger" autocomplete="username"></p>
  <p><label for="kode">Adgangskode</label> <input id="kode" name="kode" type="password" autocomplete="current-password"></p>
  <button type="submit">Log ind</button>
</form>"""
    return page("Log ind", body, BIB_NAV)


@app.post("/bib/konto/login", response_class=HTMLResponse)
def bib_login_post() -> HTMLResponse:
    return page("Min konto", "<p>Du har 2 lån og ingen gebyrer.</p>", BIB_NAV)


# ---------------------------------------------------------------- blog

@app.get("/blog", response_class=HTMLResponse)
def blog_home() -> HTMLResponse:
    body = f"""
<p>Historier fra Byen.</p>
<ul><li><a href="/blog/sporvogne">{esc(data.TRAM_ARTICLE_TITLE)}</a></li></ul>"""
    return page("Byens Blog", body, '<a href="/blog">Blog</a>')


@app.get("/blog/sporvogne", response_class=HTMLResponse)
def blog_tram() -> HTMLResponse:
    paragraphs = "".join(f"<p>{esc(p)}</p>" for p in data.TRAM_ARTICLE)
    return page(data.TRAM_ARTICLE_TITLE, f"<article>{paragraphs}</article>", '<a href="/blog">Blog</a>')
