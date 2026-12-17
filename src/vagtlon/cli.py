"""Kommandolinjen: læser brugerens input, kalder beregningen og skriver resultatet ud."""

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

from vagtlon import beregning, lager
from vagtlon.beregning import Indstillinger, Vagt
from vagtlon.fejl import BrugerFejl
from vagtlon.parsing import parse_dato, parse_maaned, parse_tidsrum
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


def kommando_opsaet(_args: argparse.Namespace) -> int:
    try:
        nuvaerende = lager.hent_indstillinger()
    except BrugerFejl:
        nuvaerende = None

    print("Opsætning af vagtlon. Tryk Enter for at beholde værdien i [klammer].\n")
    print("Din løn (står på din lønseddel):")
    timeloen = spoerg_tal("  Timeløn i kr.", nuvaerende.timeloen if nuvaerende else 0, 1)
    fritvalg = spoerg_tal(
        "  Fritvalg/opsparing i %", nuvaerende.fritvalg_procent if nuvaerende else 0, 0, 100
    )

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
            timeloen=timeloen,
            fritvalg_procent=fritvalg,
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
    vagt = Vagt(None, parse_dato(args.dato, idag), start, slut, args.pause)

    vagt_id = lager.Database().tilfoej(vagt)
    print(f"Vagt #{vagt_id} gemt: {beskriv_vagt(vagt)}")
    print(f"Løn før skat: {kr(beregning.brutto([vagt], ind))}")
    vis_fribeloeb_kort(ind, idag)
    return 0


def kommando_liste(args: argparse.Namespace) -> int:
    idag = date.today()
    aar, maaned = parse_maaned(args.maaned, idag) if args.maaned else (idag.year, idag.month)
    vagter = lager.Database().hent(aar, maaned)

    print(f"Vagter i {MAANEDER[maaned - 1]} {aar}:")
    if not vagter:
        print("  Ingen vagter. Tilføj en med fx: vagtlon vagt 17-23")
        return 0
    for vagt in vagter:
        print(f"  #{vagt.id:<4} {beskriv_vagt(vagt)}")
    print(f"  I alt: {tal(sum(v.timer for v in vagter))} timer")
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
    else:
        timer = beregning.timer_tilbage(status, ind)
        print(f"Du kan arbejde ca. {tal(timer, 0)} timer mere i {idag.year} inden for fribeløbet.")


def kommando_status(_args: argparse.Namespace) -> int:
    ind = lager.hent_indstillinger()
    idag = date.today()
    database = lager.Database()

    seddel = beregning.beregn_maaned(database.hent(idag.year, idag.month), ind)
    print(f"Løn for {MAANEDER[idag.month - 1]} {idag.year} (estimat, inkl. planlagte vagter)")
    print(f"  Timer:         {tal(seddel.timer):>15}")
    print(f"  Før skat:      {kr(seddel.brutto):>15}")
    print(f"  AM-bidrag:     {kr(-seddel.am_bidrag):>15}")
    print(f"  A-skat:        {kr(-seddel.a_skat):>15}")
    print(f"  Udbetalt:      {kr(seddel.netto):>15}")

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
    vagt.set_defaults(funktion=kommando_vagt)

    liste = kommandoer.add_parser("liste", help="vis vagter for en måned")
    liste.add_argument("maaned", nargs="?", help="fx 12 eller 2026-12 (standard: denne måned)")
    liste.set_defaults(funktion=kommando_liste)

    slet = kommandoer.add_parser("slet", help="slet en vagt ud fra dens nummer")
    slet.add_argument("id", type=int, help="vagtens nummer fra `vagtlon liste`")
    slet.set_defaults(funktion=kommando_slet)

    status = kommandoer.add_parser("status", help="løn denne måned og SU-fribeløb i år")
    status.set_defaults(funktion=kommando_status)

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
