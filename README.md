# Browser-agent

En agent, der får et mål i almindelig tekst og selv navigerer gennem websider, indtil målet er nået. Den returnerer et svar og et bevis.

> Status: **fase 1** (testsites, browser-wrapper, observation og sikkerhedsregler i browseren).

## Kom i gang

```powershell
uv sync
uv run playwright install chromium
uv run pytest
```

Server testsitene lokalt og kig på dem i en browser:

```powershell
uv run python -m testsites --port 8765
```

## Struktur

```
agent/
  config.py       standardindstillinger, kan overskrives fra agent.toml
  browser.py      Playwright-wrapper og handlinger (kaster aldrig, returnerer ActionResult)
  observe.py      sidetilstand → kompakt tekst
  safety.py       tilladte domæner, forbudte indtastninger, handlinger der kræver bekræftelse
testsites/        små lokale sites serveret med FastAPI
tests/            pytest + pytest-playwright
```

## Observation

Modellen får aldrig HTML. Et lille JavaScript i siden finder de interaktive elementer, der er synlige i vinduet. Det giver hvert element et kort id (`data-agent-id`) og beregner rolle og tilgængeligt navn efter reglerne for browserens accessibility tree (aria-label, aria-labelledby, `<label>`, tekst, placeholder, alt, title). Eksempel:

```
URL: http://127.0.0.1:8765/shop/produkt/11
Titel: Økologisk T-shirt rød

Interaktive elementer i synsfeltet:
[1] link "Forside"
...
[9] combobox "Størrelse" value="S" options: S, M
[10] button "Læg i kurv"

Synlig tekst:
Pris: 129 kr.
Farve: rød
...
```

- Kun tekst og elementer i **synsfeltet** kommer med. Resten når agenten med `scroll` eller `extract`.
- Teksten er skåret ved et loft (`text_limit`, standard 3.000 tegn).
- Skjult indhold, f.eks. svaret i en lukket `<details>`, bliver ikke vist, før agenten klikker.
- Værdien i et adgangskodefelt bliver altid vist som `•••`.
- Et screenshot kan sendes med (`use_screenshot`), så forskellen kan måles.

## Sikkerhed

Reglerne bliver håndhævet i koden, før en handling udføres. Modellen kan ikke slå dem fra.

| Regel | Hvordan |
|---|---|
| Tilladte domæner | `allowed_domains` i config. Gælder `navigate`, klik på links og **al** netværkstrafik (Playwright-routing blokerer også `fetch` og redirects). |
| Ingen adgangskoder eller betalingsdata | Indtastning bliver afvist i felter med `type=password`, `autocomplete` som `cc-number`/`current-password` osv., eller med et navn som "Kortnummer" eller "CVC". |
| Ingen personoplysninger | Tekst, der ligner kortnummer (Luhn-tjek), CPR-nummer, e-mail eller telefonnummer, bliver afvist i alle felter. |
| Bekræftelse | Klik på knapper og links som "Betal", "Køb", "Bestil" og "Slet" kræver et ja fra et menneske. Uden bekræftelses-funktion (f.eks. under evaluering) bliver de altid afvist. |

Alle afgørelser bliver logget som `SafetyEvent`.

## Testsites

Én FastAPI-app med tre små sites. Data ligger fast i `testsites/data.py`, så opgaverne kan gentages.

| Sti | Indhold | Hvad det tester |
|---|---|---|
| `/shop` | Produktliste med sider, søgning, produktsider med lagerstatus, kurv, betaling | Pagination, formularer, en fælde (den billigste røde t-shirt er udsolgt i M), betalingsfelter |
| `/bib` | Åbningstider (tabel), arrangementer ("Vis flere" via JavaScript), FAQ (`<details>`), login | Tabeller, dynamisk indhold, skjult indhold, adgangskodefelt, link til et ikke-tilladt domæne |
| `/blog/sporvogne` | Lang artikel, hvor svaret står nederst | Scroll og `extract` |
