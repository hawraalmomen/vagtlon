# vagtlon

**Kan jeg tage den ekstra vagt, uden at jeg skal betale SU tilbage?**

`vagtlon` er et lille værktøj til terminalen for studerende på SU med et timelønnet studiejob. Du skriver dine vagter ind, og værktøjet viser:

- hvad du kan forvente at få udbetalt i denne måned (før skat, AM-bidrag, A-skat, udbetalt)
- hvor meget du har tjent i år i forhold til dit SU-fribeløb
- hvor mange timer du kan arbejde mere i år, før du rammer fribeløbet

## Hvorfor?

Tjener du mere end dit årlige fribeløb, skal du betale noget af eller hele din SU tilbage. SU's egen beregner på su.dk regner selve grænsen ud, men den holder ikke styr på, hvad du tjener vagt for vagt i løbet af året. Det gør `vagtlon`. Planlagte vagter tæller også med, så du kan se konsekvensen, før du siger ja til dem.

Alle data ligger lokalt på din egen computer (`~/.vagtlon`). Løn- og skatteoplysninger sendes ingen steder hen.

## Installation

Kræver [uv](https://docs.astral.sh/uv/).

```bash
uv tool install git+https://github.com/<dit-brugernavn>/vagtlon
```

Eller fra en klon af repoet:

```bash
git clone https://github.com/<dit-brugernavn>/vagtlon
cd vagtlon
uv sync
uv run vagtlon --help
```

## Brug

```bash
vagtlon opsaet                  # første gang: timeløn, fritvalg, trækprocent, fradrag og SU
vagtlon vagt 17-23              # vagt i dag fra 17 til 23
vagtlon vagt 22-6 i-går         # vagt over midnat i går
vagtlon vagt 8-16 20/12 --pause 30   # planlagt vagt med 30 min ubetalt pause
vagtlon liste                   # vagter i denne måned (eller fx: vagtlon liste 11)
vagtlon slet 3                  # slet vagt nummer 3
vagtlon                         # status: løn denne måned og SU-fribeløb i år
```

Eksempel på `vagtlon status`:

```
Løn for december 2026 (estimat, inkl. planlagte vagter)
  Timer:                    21,5
  Før skat:         3.474,19 kr.
  AM-bidrag:         -277,93 kr.
  A-skat:               0,00 kr.
  Udbetalt:         3.196,25 kr.

SU-fribeløb 2026 (løn efter AM-bidrag)
  Fribeløb i år:       248.988,00 kr.
  Tjent til i dag:     122.006,95 kr.
  Planlagte vagter:      1.189,30 kr.
  Tilbage:             125.791,75 kr.

Du kan arbejde ca. 846 timer mere i 2026 inden for fribeløbet.
```

## Sådan regner den

- **Løn før skat** = timer × timeløn × (1 + fritvalg %). Vagter over midnat og ubetalt pause håndteres.
- **AM-bidrag** = 8 % af lønnen før skat.
- **A-skat** = (løn − AM-bidrag − månedsfradrag) × trækprocent, dog aldrig under 0.
- **Årsfribeløb** = månedsfribeløbet i SU-måneder + det mellemste fribeløb i måneder uden SU. Standardværdierne er 2026-satserne fra su.dk (20.749 og 23.598 kr. pr. måned). Opdatér dem med `vagtlon opsaet`, når satserne ændres.
- **Indkomst i forhold til fribeløbet** = løn efter AM-bidrag. Startede du midt i året, kan du i opsætningen skrive, hvad du allerede har tjent.

**Begrænsninger:** Resultatet er et estimat. Aften-, weekend- og helligdagstillæg, feriepenge og pension er ikke med, og SU's endelige opgørelse bygger på din årsopgørelse fra Skattestyrelsen.

## Opbygning

```
src/vagtlon/
├── cli.py         # kommandoerne og al udskrift (argparse)
├── beregning.py   # løn, skat og fribeløb: rene funktioner uden input/output
├── parsing.py     # forstår "17-23", "i-går", "5/12" osv.
├── lager.py       # indstillinger (JSON) og vagter (SQLite)
└── fejl.py        # BrugerFejl: fejl, der vises som en venlig besked
tests/             # pytest-tests for hvert modul
```

**Valg:**

- **argparse frem for Typer/Click:** argparse er indbygget i Python, så værktøjet har ingen afhængigheder og kan altid installeres.
- **SQLite frem for en JSON-fil til vagterne:** SQLite er indbygget, kan filtrere på måned med SQL og skriver sikkert til disken.
- **Beregning adskilt fra brugerfladen:** `beregning.py` ved intet om terminalen. Derfor kan den testes direkte og genbruges, hvis der senere kommer en grafisk brugerflade.
- **BrugerFejl:** forkert input giver en forståelig besked på dansk i stedet for en Python-traceback.

## Udvikling

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

GitHub Actions kører de samme tjek ved hvert push.

Datamappen kan flyttes med miljøvariablen `VAGTLON_HOME` (testene bruger den til at køre i en tom mappe).
