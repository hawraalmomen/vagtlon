"""Kommandolinjen: læser brugerens input, kalder beregningen og skriver resultatet ud."""

import argparse
import subprocess
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from vagtlon import beregning, lager
from vagtlon.beregning import Indstillinger, Job, Vagt
from vagtlon.fejl import BrugerFejl
from vagtlon.parsing import parse_dato, parse_maaned, parse_tid, parse_tidsrum
from vagtlon.visning import (
    ESTIMAT_BEMAERKNING,
    MAANEDER,
    STANDARD_FRIBELOEB_LAVESTE,
    STANDARD_FRIBELOEB_MELLEMSTE,
    beskriv_vagt,
    kr,
    tal,
)

# ---------- opsaet ----------


def spoerg_tal(
    spoergsmaal: str, standard: float, minimum: float = 0, maksimum: float = 1e9
) -> float:
    """Spørger, indtil brugeren skriver et gyldigt tal. Enter giver standardværdien."""
    while True:
        svar = input(f"{spoergsmaal} [{tal(standard, 2)}]: ").strip().replace(",", ".")
        if not svar:
            if minimum <= standard <= maksimum:
                return standard
            print("  Du skal skrive en værdi.")
            continue
        try:
            vaerdi = float(svar)
        except ValueError:
            print("  Skriv et tal, fx 146,90")
            continue
        if minimum <= vaerdi <= maksimum:
            return vaerdi
        print(f"  Tallet skal være mellem {tal(minimum, 0)} og {tal(maksimum, 0)}.")


def decimaltal(tekst: str) -> float:
    """Bruges af argparse, så både 146,90 og 146.90 accepteres."""
    try:
        return float(tekst.replace(",", "."))
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{tekst}' er ikke et tal, fx 146,90") from None


def spoerg_tekst(spoergsmaal: str, standard: str) -> str:
    """Spørger efter en tekst. Enter giver standardværdien."""
    svar = input(f"{spoergsmaal} [{standard}]: ").strip()
    return svar or standard


def kommando_opsaet(_args: argparse.Namespace) -> int:
    try:
        nuvaerende = lager.hent_indstillinger()
    except BrugerFejl:
        nuvaerende = None

    print("Opsætning af vagtlon. Tryk Enter for at beholde værdien i [klammer].\n")
    print("Dit (første) job. Flere jobs tilføjer du bagefter med: vagtlon job tilfoej")
    job = nuvaerende.standard_job if nuvaerende else None
    navn = spoerg_tekst("  Navn på jobbet", job.navn if job else "Mit job")
    timeloen = spoerg_tal("  Timeløn i kr.", job.timeloen if job else 0, 1)
    fritvalg = spoerg_tal("  Fritvalg/opsparing i %", job.fritvalg_procent if job else 0, 0, 100)
    andre_jobs = nuvaerende.jobs[1:] if nuvaerende else ()

    print("\nDit skattekort (står på din forskudsopgørelse på skat.dk):")
    traek = spoerg_tal("  Trækprocent", nuvaerende.traekprocent if nuvaerende else 37, 0, 100)
    fradrag = spoerg_tal("  Månedsfradrag i kr.", nuvaerende.maanedsfradrag if nuvaerende else 0)

    print("\nSU (tjek fribeløbene på su.dk, de ændres hvert år):")
    su_maaneder = spoerg_tal(
        "  Antal måneder med SU i år", nuvaerende.su_maaneder if nuvaerende else 12, 0, 12
    )
    laveste = spoerg_tal(
        "  Månedsfribeløb i SU-måneder",
        nuvaerende.fribeloeb_laveste if nuvaerende else STANDARD_FRIBELOEB_LAVESTE,
    )
    mellemste = spoerg_tal(
        "  Månedsfribeløb i måneder uden SU",
        nuvaerende.fribeloeb_mellemste if nuvaerende else STANDARD_FRIBELOEB_MELLEMSTE,
    )
    aar = date.today().year
    tidligere = spoerg_tal(
        f"  Løn efter AM-bidrag, du allerede har tjent i {aar} og ikke registrerer i vagtlon",
        nuvaerende.tidligere_indkomst
        if nuvaerende and nuvaerende.tidligere_indkomst_aar == aar
        else 0,
    )

    lager.gem_indstillinger(
        Indstillinger(
            jobs=(Job(navn, timeloen, fritvalg), *andre_jobs),
            traekprocent=traek,
            maanedsfradrag=fradrag,
            su_maaneder=int(su_maaneder),
            fribeloeb_laveste=laveste,
            fribeloeb_mellemste=mellemste,
            tidligere_indkomst=tidligere,
            tidligere_indkomst_aar=aar,
        )
    )
    print("\nGemt. Registrér din første vagt med fx: vagtlon vagt 17-23")
    return 0


# ---------- vagt / liste / slet ----------


def kommando_vagt(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    idag = date.today()
    start, slut = parse_tidsrum(args.tidsrum)
    job = find_job_eller_fejl(ind, args.job) if args.job else ind.standard_job
    vagt = Vagt(None, parse_dato(args.dato, idag), start, slut, args.pause, job.navn)

    vagt_id = lager.Database().tilfoej(vagt)
    print(f"Vagt #{vagt_id} gemt: {beskriv_vagt(vagt, job.navn)}")
    loen = beregning.beregn_vagt(vagt, job)
    tillaeg = f" (heraf tillæg {kr(loen.tillaeg)})" if loen.tillaeg else ""
    print(f"Løn før skat: {kr(loen.i_alt)}{tillaeg}")
    vis_fribeloeb_kort(ind, idag)
    return 0


def find_job_eller_fejl(ind: Indstillinger, navn: str) -> Job:
    job = ind.find_job(navn)
    if job is None:
        navne = ", ".join(j.navn for j in ind.jobs)
        raise BrugerFejl(f"Du har intet job ved navn '{navn}'. Dine jobs: {navne}")
    return job


def jobnavn(ind: Indstillinger, vagt: Vagt) -> str | None:
    """Jobnavnet vises kun, når man har mere end ét job."""
    return ind.job_for_vagt(vagt).navn if len(ind.jobs) > 1 else None


def kommando_liste(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    idag = date.today()
    aar, maaned = parse_maaned(args.maaned, idag) if args.maaned else (idag.year, idag.month)
    vagter = lager.Database().hent(aar, maaned)

    print(f"Vagter i {MAANEDER[maaned - 1]} {aar}:")
    if not vagter:
        print("  Ingen vagter. Tilføj en med fx: vagtlon vagt 17-23")
        return 0
    for vagt in vagter:
        print(f"  #{vagt.id:<4} {beskriv_vagt(vagt, jobnavn(ind, vagt))}")
    print(f"  I alt: {tal(sum(v.timer for v in vagter))} timer")
    return 0


def kommando_ret(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    database = lager.Database()
    gammel = database.hent_en(args.id)
    if gammel is None:
        raise BrugerFejl(
            f"Der findes ingen vagt med nummer {args.id}. Se numrene med: vagtlon liste"
        )
    if not (args.dato or args.tid or args.pause is not None or args.job):
        raise BrugerFejl("Skriv, hvad der skal rettes, fx: vagtlon ret 3 --dato 21/4")

    # replace() laver en ny Vagt med de ændrede felter. Valideringen i Vagt kører igen.
    ny = gammel
    if args.dato:
        ny = replace(ny, dato=parse_dato(args.dato, date.today()))
    if args.tid:
        start, slut = parse_tidsrum(args.tid)
        ny = replace(ny, start=start, slut=slut)
    if args.pause is not None:
        ny = replace(ny, pause_minutter=args.pause)
    if args.job:
        ny = replace(ny, job=find_job_eller_fejl(ind, args.job).navn)

    database.opdater(ny)
    print(f"Vagt #{ny.id} rettet:")
    print(f"  Før: {beskriv_vagt(gammel, jobnavn(ind, gammel))}")
    print(f"  Nu:  {beskriv_vagt(ny, jobnavn(ind, ny))}")
    return 0


def kommando_slet(args: argparse.Namespace) -> int:
    if not lager.Database().slet(args.id):
        raise BrugerFejl(
            f"Der findes ingen vagt med nummer {args.id}. Se numrene med: vagtlon liste"
        )
    print(f"Vagt #{args.id} er slettet.")
    return 0


# ---------- status ----------


def vis_fribeloeb_kort(ind: Indstillinger, idag: date) -> None:
    status = beregning.fribeloeb_status(lager.Database().hent(idag.year), ind, idag)
    if status.overskredet:
        print(f"ADVARSEL: Du er {kr(-status.tilbage)} over dit SU-fribeløb i {idag.year}.")
        return
    print(f"Inden for fribeløbet kan du arbejde ca. dette mere i {idag.year}:")
    for job in ind.jobs:
        print(f"  {tal(beregning.timer_tilbage(status, job), 0)} timer hos {job.navn}")


def kommando_status(_args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    idag = date.today()
    database = lager.Database()

    maaned = MAANEDER[idag.month - 1]
    maanedens_vagter = database.hent(idag.year, idag.month)
    seddel = beregning.beregn_maaned(maanedens_vagter, ind)  # hele måneden
    # "Indtil videre" er kun de vagter, der allerede er gået (til og med i dag).
    indtil_nu = beregning.beregn_maaned([v for v in maanedens_vagter if v.dato <= idag], ind)
    print(f"Indtil videre i {maaned}: {kr(indtil_nu.netto)} efter skat\n")
    print(f"Hele {maaned} {idag.year} (estimat, inkl. planlagte vagter)")
    linjer = [("Timer:", tal(seddel.timer)), ("Før skat:", kr(seddel.brutto))]
    if seddel.tillaeg:
        linjer.append(("Heraf tillæg:", kr(seddel.tillaeg)))
    linjer += [
        ("AM-bidrag:", kr(-seddel.am_bidrag)),
        ("A-skat:", kr(-seddel.a_skat)),
        ("Forventet udbetalt:", kr(seddel.netto)),
    ]
    for tekst, vaerdi in linjer:
        print(f"  {tekst:<20}{vaerdi:>15}")

    status = beregning.fribeloeb_status(database.hent(idag.year), ind, idag)
    print(f"\nSU-fribeløb {idag.year} (løn efter AM-bidrag)")
    print(f"  Fribeløb i år:      {kr(status.fribeloeb):>15}")
    print(f"  Tjent til i dag:    {kr(status.optjent):>15}")
    print(f"  Planlagte vagter:   {kr(status.planlagt):>15}")
    print(f"  Tilbage:            {kr(status.tilbage):>15}")
    print()
    vis_fribeloeb_kort(ind, idag)
    print(f"\nBemærk: {ESTIMAT_BEMAERKNING}")
    return 0


# ---------- job (opret, vis, ret, slet) ----------

# Tillægsfelterne er de samme i `job tilfoej` og `job ret`: (argument, felt i Job).
TILLAEGS_ARGUMENTER = [
    ("fritvalg", "fritvalg_procent"),
    ("aften", "aftentillaeg"),
    ("aften_fra", "aften_fra"),
    ("aften_til", "aften_til"),
    ("helligdag", "helligdagstillaeg"),
    ("overarbejde", "overarbejdstillaeg"),
    ("overarbejde_efter", "overarbejde_efter_timer"),
]


def beskriv_job(job: Job) -> str:
    dele = [f"{kr(job.timeloen)}/t", f"{tal(job.fritvalg_procent)} % fritvalg"]
    if job.aftentillaeg:
        periode = f"{job.aften_fra:%H:%M}-{job.aften_til:%H:%M}"
        dele.append(f"aften {kr(job.aftentillaeg)}/t ({periode})")
    if job.helligdagstillaeg:
        dele.append(f"helligdag {kr(job.helligdagstillaeg)}/t")
    if job.overarbejdstillaeg:
        efter = tal(job.overarbejde_efter_timer)
        dele.append(f"overarbejde {kr(job.overarbejdstillaeg)}/t efter {efter} t")
    return ", ".join(dele)


def aendringer(args: argparse.Namespace) -> dict[str, object]:
    """De tillægsfelter, brugeren har skrevet i kommandoen (None = ikke angivet)."""
    felter: dict[str, object] = {}
    for argument, felt in TILLAEGS_ARGUMENTER:
        vaerdi = getattr(args, argument)
        if vaerdi is not None:
            felter[felt] = parse_tid(vaerdi) if felt in ("aften_fra", "aften_til") else vaerdi
    return felter


def kommando_job_liste(_args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    print("Dine jobs (det første er standard):")
    for job in ind.jobs:
        print(f"  {job.navn}: {beskriv_job(job)}")
    return 0


def kommando_job_tilfoej(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    if ind.find_job(args.navn):
        raise BrugerFejl(f"Du har allerede et job ved navn '{args.navn}'.")
    job = Job(args.navn.strip(), args.timeloen, **aendringer(args))
    lager.gem_indstillinger(replace(ind, jobs=(*ind.jobs, job)))
    print(f"Job tilføjet: {job.navn}: {beskriv_job(job)}")
    print(f"Registrér en vagt med fx: vagtlon vagt 17-23 --job {job.navn}")
    return 0


def kommando_job_ret(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    gammelt = find_job_eller_fejl(ind, args.navn)
    felter = aendringer(args)
    if args.timeloen is not None:
        felter["timeloen"] = args.timeloen
    if args.nyt_navn:
        felter["navn"] = args.nyt_navn.strip()
    if not felter:
        raise BrugerFejl("Skriv, hvad der skal rettes, fx: vagtlon job ret Nomeco --aften 25")

    nyt = replace(gammelt, **felter)  # Job.__post_init__ validerer de nye værdier
    lager.gem_indstillinger(ind.med_job_rettet(gammelt, nyt))
    if nyt.navn != gammelt.navn:
        lager.Database().omdoeb_job(gammelt.navn, nyt.navn)
    print(f"Job rettet: {nyt.navn}: {beskriv_job(nyt)}")
    return 0


def kommando_job_slet(args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    job = find_job_eller_fejl(ind, args.navn)
    if job == ind.standard_job:
        raise BrugerFejl("Dit første job er standard og kan ikke slettes. Ret det i stedet.")
    antal = lager.Database().antal_vagter_for_job(job.navn)
    if antal:
        raise BrugerFejl(f"{job.navn} har {antal} vagter. Slet dem først med: vagtlon slet <nr>")
    lager.gem_indstillinger(replace(ind, jobs=tuple(j for j in ind.jobs if j != job)))
    print(f"Job slettet: {job.navn}")
    return 0


def tilfoej_tillaegs_argumenter(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--fritvalg", type=decimaltal, help="fritvalg/opsparing i %%")
    parser.add_argument("--aften", type=decimaltal, help="aftentillæg i kr. pr. time")
    parser.add_argument("--aften-fra", help="aftenperioden starter, fx 18 (standard 18:00)")
    parser.add_argument("--aften-til", help="aftenperioden slutter, fx 6 (standard 06:00)")
    parser.add_argument("--helligdag", type=decimaltal, help="helligdagstillæg i kr. pr. time")
    parser.add_argument("--overarbejde", type=decimaltal, help="overarbejdstillæg i kr. pr. time")
    parser.add_argument(
        "--overarbejde-efter", type=decimaltal, help="overarbejde efter så mange timer i én vagt"
    )


def kommando_web(_args: argparse.Namespace) -> int:
    """Starter Streamlit-siden i browseren (http://localhost:8501)."""
    side = Path(__file__).with_name("web.py")
    kommando = [sys.executable, "-m", "streamlit", "run", str(side)]
    # Kun tilgængelig fra denne computer, ingen brugsstatistik, og ingen "Deploy"-knap.
    kommando += ["--server.address", "localhost", "--browser.gatherUsageStats", "false"]
    kommando += ["--client.toolbarMode", "minimal"]
    # Varmt farvetema i stedet for Streamlits hvide standard.
    kommando += [
        "--theme.base", "light",
        "--theme.primaryColor", "#C2410C",  # brændt orange: knapper og bjælke
        "--theme.backgroundColor", "#FFF7ED",  # lys creme
        "--theme.secondaryBackgroundColor", "#FFEDD5",  # fersken: felter og bokse
        "--theme.textColor", "#431407",  # mørkebrun tekst
    ]  # fmt: skip
    return subprocess.run(kommando).returncode


# ---------- opbygning af kommandoer ----------


def byg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vagtlon",
        description="Hold styr på dine vagter, din løn og dit SU-fribeløb.",
        epilog="Uden kommando vises din status.",
    )
    parser.set_defaults(funktion=kommando_status)
    kommandoer = parser.add_subparsers(title="kommandoer", metavar="")

    opsaet = kommandoer.add_parser("opsaet", help="indtast løn, skat og SU (første gang)")
    opsaet.set_defaults(funktion=kommando_opsaet)

    vagt = kommandoer.add_parser("vagt", help="registrér en vagt, fx: vagtlon vagt 17-23 i-går")
    vagt.add_argument("tidsrum", help="start og slut, fx 17-23 eller 8:30-16")
    vagt.add_argument(
        "dato", nargs="?", default="i-dag", help="i-dag (standard), i-går, 5/12 eller 2026-12-05"
    )
    vagt.add_argument("--pause", type=int, default=0, help="ubetalt pause i minutter")
    vagt.add_argument("--job", help="hvilket job (standard: dit første job)")
    vagt.set_defaults(funktion=kommando_vagt)

    liste = kommandoer.add_parser("liste", help="vis vagter for en måned")
    liste.add_argument("maaned", nargs="?", help="fx 12 eller 2026-12 (standard: denne måned)")
    liste.set_defaults(funktion=kommando_liste)

    ret = kommandoer.add_parser("ret", help="ret en vagt, fx: vagtlon ret 3 --dato 21/4")
    ret.add_argument("id", type=int, help="vagtens nummer fra `vagtlon liste`")
    ret.add_argument("--dato", help="ny dato, fx 21/4 eller i-går")
    ret.add_argument("--tid", help="nyt tidsrum, fx 17-23")
    ret.add_argument("--pause", type=int, help="ny pause i minutter")
    ret.add_argument("--job", help="nyt job")
    ret.set_defaults(funktion=kommando_ret)

    slet = kommandoer.add_parser("slet", help="slet en vagt ud fra dens nummer")
    slet.add_argument("id", type=int, help="vagtens nummer fra `vagtlon liste`")
    slet.set_defaults(funktion=kommando_slet)

    status = kommandoer.add_parser("status", help="løn denne måned og SU-fribeløb i år")
    status.set_defaults(funktion=kommando_status)

    job = kommandoer.add_parser("job", help="se, tilføj, ret eller slet jobs og tillæg")
    job.set_defaults(funktion=kommando_job_liste)
    job_kommandoer = job.add_subparsers(metavar="")
    job_kommandoer.add_parser("liste", help="vis dine jobs").set_defaults(
        funktion=kommando_job_liste
    )
    tilfoej = job_kommandoer.add_parser("tilfoej", help="fx: vagtlon job tilfoej Eksamensvagt 160")
    tilfoej.add_argument("navn")
    tilfoej.add_argument("timeloen", type=decimaltal, help="timeløn i kr., fx 146,90")
    tilfoej_tillaegs_argumenter(tilfoej)
    tilfoej.set_defaults(funktion=kommando_job_tilfoej)
    ret_job = job_kommandoer.add_parser("ret", help="fx: vagtlon job ret Nomeco --aften 25")
    ret_job.add_argument("navn", help="navnet på det job, der skal rettes")
    ret_job.add_argument("--nyt-navn", help="nyt navn til jobbet")
    ret_job.add_argument("--timeloen", type=decimaltal, help="ny timeløn i kr.")
    tilfoej_tillaegs_argumenter(ret_job)
    ret_job.set_defaults(funktion=kommando_job_ret)
    slet_job = job_kommandoer.add_parser("slet", help="slet et job uden vagter")
    slet_job.add_argument("navn")
    slet_job.set_defaults(funktion=kommando_job_slet)

    web = kommandoer.add_parser("web", help="åbn vagtlon i browseren")
    web.set_defaults(funktion=kommando_web)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = byg_parser().parse_args(argv)
    try:
        return args.funktion(args)
    except BrugerFejl as fejl:
        print(f"Fejl: {fejl}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAfbrudt.", file=sys.stderr)
        return 130
