# Overdragelse

Skrevet 12. december 2026. Læs denne fil først, når du tager projektet op igen. `README.md` forklarer, hvordan det hele virker.

## Hvor er vi?

En agent får et mål i almindelig tekst, finder selv svaret i en browser og viser beviset. Den øver sig på tre små testsites, der følger med projektet.

| Del | Status |
|---|---|
| Agenten, sikkerhedsreglerne og testsitene | Færdige |
| Hjemmesiden, der viser hvert skridt | Færdig |
| Databasen | SQLite i filen `data/agent.db`, som ligger i Git. Den indeholder fem demokørsler |
| AI-modeller gennem OpenRouter | Virker fra terminalen. **Ikke prøvet fra hjemmesiden endnu** |
| Test | Alle 92 bestod 12. december 2026 |

## Kom i gang på en ny computer

Du skal bruge Git og Docker Desktop. Docker skal være startet.

```powershell
git clone https://github.com/KristianMeier/browser-agent-loop.git browser-agent
cd browser-agent
docker compose up -d --build
```

Åbn http://localhost:8200. Første gang tager det nogle minutter. Demoen virker uden nøgle og er gratis.

## Næste trin

1. **Lav en ny nøgle til OpenRouter** på https://openrouter.ai/keys, og slet den gamle. Giv den nye et lavt loft, f.eks. 2 USD, og brug den kun til dette projekt. Så kan du se præcis, hvad projektet koster.
2. **Læg nøglen i `.env`.** Kopiér `.env.example` til `.env`, udfyld `OPENROUTER_API_KEY`, og kør `docker compose up -d` igen. `.env` kommer aldrig med i Git.
3. **Prøv én kørsel med en AI-model fra hjemmesiden.** Vælg "AI-model" og Claude Haiku 5.5. Det koster ca. 0,2 cent. Tjek, at svaret er rigtigt, og at prisen bliver vist.
4. **Beslut, om repoet skal være privat.** Det er offentligt nu, og databasen følger med. Alle kan altså læse de mål, du selv skriver, når du har pushet.
5. **Valgfrit: mål Haiku og Qwen4 igen med tre gentagelser.** Hver opgave er kun kørt én gang pr. model, så tallene i README er et fingerpeg. Det er 180 kørsler og koster ca. 25 cent i alt. Det kræver Python og uv, se "Udvikling uden Docker" i README. Kør de to kommandoer her, og gør det samme med `--model qwen/qwen4-35b-a3b`:

   ```powershell
   uv run python -m eval.run_eval --repeats 3 --model anthropic/claude-haiku-5.5
   uv run python -m eval.run_eval --tasks eval/tasks_nye.jsonl --repeats 3 --model anthropic/claude-haiku-5.5
   ```

## Når du stopper for i dag

Kørslerne ligger i `data/agent.db`. Gem dem, før du skifter computer:

```powershell
docker compose down
git add data/agent.db
git commit -m "Gem kørsler"
git push
```

Kør `git pull`, før du starter på den næste computer. Brug kun én computer ad gangen, for Git kan ikke flette to udgaver af databasen.

## Godt at vide

- **Modelvalg:** Haiku 5.5 er standard (ca. 0,19 cent pr. opgave). Qwen4 koster det halve og løste lige så mange opgaver i testen. GPT-6 Luna var billigst, men ramte OpenRouters grænse for nye konti og er derfor ikke i menuen.
- **Rigtige websites:** Agenten er kun afprøvet på testsitene. Tag stilling til det, før den får lov at besøge andre sider.
- **Opgaven `ny-braetspil`** i `eval/tasks_nye.jsonl` blev omformuleret efter målingen og er ikke kørt igen.
- **Databasen vokser** med ca. 0,14 MB pr. kørsel, fordi skærmbillederne er med.
