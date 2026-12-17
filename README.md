# vagtlon

**Kan jeg tage den ekstra vagt, uden at jeg skal betale SU tilbage?**

`vagtlon` er et lille værktøj for studerende på SU med et timelønnet studiejob. Det kan bruges både i terminalen og i browseren. Du skriver dine vagter ind, og værktøjet viser:

- hvad du har tjent indtil videre i denne måned, og hvad du kan forvente at få udbetalt (før skat, tillæg, AM-bidrag, A-skat)
- hvor meget du har tjent i år i forhold til dit SU-fribeløb
- hvor mange timer du kan arbejde mere i år, før du rammer fribeløbet

## Hvorfor?

Tjener du mere end dit årlige fribeløb, skal du betale noget af eller hele din SU tilbage. SU's egen beregner på su.dk regner selve grænsen ud, men den holder ikke styr på, hvad du tjener vagt for vagt i løbet af året. Det gør `vagtlon`. Planlagte vagter tæller også med, så du kan se konsekvensen, før du siger ja til dem.

Alle data ligger lokalt på din egen computer (`~/.vagtlon`). Løn- og skatteoplysninger sendes ingen steder hen.

## Installation

Kræver [uv](https://docs.astral.sh/uv/). Afhængighederne er Streamlit og python-dateutil, og uv installerer dem selv.

```bash
uv tool install git+https://github.com/hawraalmomen/vagtlon
```

Eller fra en klon af repoet:

```bash
git clone https://github.com/hawraalmomen/vagtlon
cd vagtlon
uv sync
uv run vagtlon --help
```

## Brug

```bash
vagtlon opsaet                  # første gang: dit job, trækprocent, fradrag og SU
vagtlon vagt 17-23              # vagt i dag fra 17 til 23
vagtlon vagt 22-6 i-går         # vagt over midnat i går
vagtlon vagt 8-16 20/12 --pause 30   # planlagt vagt med 30 min ubetalt pause
vagtlon liste                   # vagter i denne måned (eller fx: vagtlon liste 11)
vagtlon job tilfoej Eksamensvagt 160   # tilføj et ekstra job med sin egen timeløn
vagtlon vagt 8-12 --job Eksamensvagt   # vagt i et andet job end standardjobbet
vagtlon job                     # vis dine jobs og tillæg
vagtlon job ret Nomeco --aften 25 --helligdag 50   # tilføj tillæg til et job
vagtlon job ret Nomeco --overarbejde 40 --overarbejde-efter 8
vagtlon job slet Eksamensvagt   # slet et job uden vagter
vagtlon ret 3 --dato 21/4       # ret vagt nummer 3 (også --tid 17-23, --pause, --job)
vagtlon slet 3                  # slet vagt nummer 3
vagtlon                         # status: løn denne måned og SU-fribeløb i år
vagtlon web                     # åbn vagtlon i browseren (http://localhost:8501)
```

### I browseren

Foretrækker du ikke terminalen, så kør `vagtlon web` (eller `uv run vagtlon web` fra en klon). Siden har fire faner: **Status** (udbetaling, fribeløb og timer tilbage), **Vagter** (registrér, ret og slet vagter; tider skrives præcist, fx 17:07), **Jobs** (tilføj, ret og slet jobs og deres tillæg) og **Indstillinger**. Den bruger samme database som terminalen, så du kan skifte frit mellem dem. Stop siden med Ctrl+C i terminalen.

Eksempel på `vagtlon status`:

```
Indtil videre: 1.480,78 kr. efter skat

Hele måneden (estimat, inkl. planlagte vagter)
  Timer:                         21,5
  Før skat:              3.474,19 kr.
  AM-bidrag:              -277,93 kr.
  A-skat:                    0,00 kr.
  Forventet udbetalt:    3.196,25 kr.

SU-fribeløb 2026 (løn efter AM-bidrag)
  Fribeløb i år:       248.988,00 kr.
  Tjent til i dag:     122.006,95 kr.
  Planlagte vagter:      1.189,30 kr.
  Tilbage:             125.791,75 kr.

Inden for fribeløbet kan du arbejde ca. dette mere i 2026:
  846 timer hos Nomeco
```

## Sådan regner den

- **Indtil videre** er udbetalingen efter skat for månedens vagter til og med i dag. **Forventet udbetalt** er hele måneden inkl. planlagte vagter.
- **Løn før skat** = (timer × timeløn + tillæg) × (1 + fritvalg %). Hver vagt bruger satserne fra sit eget job, og alle jobs tæller med i fribeløbet. Vagter over midnat og ubetalt pause håndteres.
- **Tillæg** angives i kr. pr. time for hvert job:
  - *Aftentillæg* for de minutter, der ligger i jobbets aftenperiode (standard 18:00–06:00).
  - *Helligdagstillæg* for de minutter, der ligger på en dansk helligdag. Påske, pinse og Kristi himmelfart regnes ud fra påskedag, og store bededag tæller kun før 2024.
  - *Overarbejdstillæg* for timer ud over et antal timer i én vagt.
  Vagten gennemgås minut for minut, så en vagt fra 16 til 02 eller ind i juledag får præcis de rigtige tillæg.
- **AM-bidrag** = 8 % af lønnen før skat.
- **A-skat** = (løn − AM-bidrag − månedsfradrag) × trækprocent, dog aldrig under 0.
- **Årsfribeløb** = månedsfribeløbet i SU-måneder + det mellemste fribeløb i måneder uden SU. Standardværdierne er 2026-satserne fra su.dk (20.749 og 23.598 kr. pr. måned). Opdatér dem med `vagtlon opsaet`, når satserne ændres.
- **Indkomst i forhold til fribeløbet** = løn efter AM-bidrag. Startede du midt i året, kan du i opsætningen skrive, hvad du allerede har tjent.

**Begrænsninger:** Resultatet er et estimat. Weekendtillæg, feriepenge og pension er ikke med, og SU's endelige opgørelse bygger på din årsopgørelse fra Skattestyrelsen. Ændrer du timelønnen eller tillæggene for et job, gælder de nye satser også for jobbets tidligere vagter. Tillæg lægges sammen, hvis fx en aftentime også er på en helligdag. Pausen trækkes kun fra grundlønnen, fordi appen ikke ved, hvornår på vagten den blev holdt. Overarbejde regnes pr. vagt, ikke pr. uge. "Timer tilbage" er regnet uden tillæg.

## Opbygning

```
src/vagtlon/
├── cli.py         # kommandoerne i terminalen (argparse)
├── web.py         # siden i browseren (Streamlit)
├── visning.py     # fælles tekster og danske talformater
├── beregning.py   # løn, tillæg, helligdage, skat og fribeløb: rene funktioner uden input/output
├── parsing.py     # forstår "17-23", "i-går", "5/12" osv.
├── lager.py       # indstillinger (JSON) og vagter (SQLite)
└── fejl.py        # BrugerFejl: fejl, der vises som en venlig besked
tests/             # pytest-tests for hvert modul
```

**Valg:**

- **argparse frem for Typer/Click:** argparse er indbygget i Python, så CLI'et ikke kræver en ekstra pakke.
- **SQLite frem for en JSON-fil til vagterne:** SQLite er indbygget, kan filtrere på måned med SQL og skriver sikkert til disken.
- **To brugerflader, én logik:** `beregning.py` og `lager.py` ved intet om terminalen eller browseren. CLI'et og Streamlit-siden kalder de samme funktioner, så en beregning kun findes ét sted.
- **CLI og Streamlit:** CLI'et er hurtigst for brugere, der er vant til terminalen. Streamlit-siden er til alle andre og kræver ingen HTML eller JavaScript.
- **Ingen server eller API:** Appen har kun én bruger på egen computer, så et Flask-API ville være ekstra kode uden gevinst. Streamlit kører kun lokalt (localhost), og der sendes ingen brugsstatistik.
- **Tillæg pr. job:** Satserne ligger på jobbet, fordi forskellige jobs har forskellige overenskomster. Helligdagene regnes ud i koden (med `python-dateutil` til påskedag) i stedet for at blive hentet fra et API, så appen virker uden netværk.
- **CRUD:** Både vagter og jobs kan oprettes, vises, rettes og slettes. Omdøbes et job, får dets vagter det nye navn. Standardjobbet og jobs med vagter kan ikke slettes.
- **Flere jobs:** Jobs gemmes i indstillingerne, og hver vagt husker navnet på sit job. Vagter uden job bruger det første job (standard). Data fra version 1 med én timeløn flyttes automatisk over til ét job, og databasen får den nye kolonne `job` ved første start.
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
