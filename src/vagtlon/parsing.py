"""Oversætter det, brugeren skriver, til datoer og klokkeslæt."""

import re
from datetime import date, time, timedelta

from vagtlon.fejl import BrugerFejl

_TID = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?$")
_DAG_MAANED = re.compile(r"^(\d{1,2})/(\d{1,2})(?:/(\d{4}))?$")
_RELATIVE_DAGE = {"i-dag": 0, "idag": 0, "i-går": -1, "igår": -1, "i-morgen": 1, "imorgen": 1}


def parse_tid(tekst: str) -> time:
    """'17' -> 17:00, '17:30' -> 17:30, '24' -> 00:00."""
    match = _TID.match(tekst.strip())
    if not match:
        raise BrugerFejl(f"Kunne ikke forstå tidspunktet '{tekst}'. Skriv fx 17 eller 17:30.")
    timer = int(match.group(1))
    minutter = int(match.group(2) or 0)
    if timer == 24 and minutter == 0:
        return time(0, 0)
    if timer > 23 or minutter > 59:
        raise BrugerFejl(f"'{tekst}' er ikke et gyldigt klokkeslæt.")
    return time(timer, minutter)


def parse_tidsrum(tekst: str) -> tuple[time, time]:
    """'17-23' -> (17:00, 23:00)."""
    dele = tekst.split("-")
    if len(dele) != 2:
        raise BrugerFejl(
            f"Kunne ikke forstå '{tekst}'. Skriv start og slut, fx 17-23 eller 8:30-16."
        )
    start, slut = parse_tid(dele[0]), parse_tid(dele[1])
    if start == slut:
        raise BrugerFejl("Start og slut kan ikke være det samme tidspunkt.")
    return start, slut


def parse_dato(tekst: str, idag: date) -> date:
    """Forstår 'i-dag', 'i-går', 'i-morgen', '5/12', '5/12/2026' og '2026-12-05'."""
    normaliseret = tekst.strip().lower().replace(" ", "-")
    if normaliseret in _RELATIVE_DAGE:
        return idag + timedelta(days=_RELATIVE_DAGE[normaliseret])

    try:
        match = _DAG_MAANED.match(normaliseret)
        if match:
            aar = int(match.group(3) or idag.year)
            return date(aar, int(match.group(2)), int(match.group(1)))
        return date.fromisoformat(normaliseret)
    except ValueError:
        raise BrugerFejl(
            f"Kunne ikke forstå datoen '{tekst}'. Skriv fx i-går, 5/12 eller 2026-12-05."
        ) from None


def parse_maaned(tekst: str, idag: date) -> tuple[int, int]:
    """'2026-12' -> (2026, 12), '12' -> (indeværende år, 12)."""
    try:
        if "-" in tekst:
            aar, maaned = (int(del_) for del_ in tekst.split("-"))
        else:
            aar, maaned = idag.year, int(tekst)
    except ValueError:
        raise BrugerFejl(
            f"Kunne ikke forstå måneden '{tekst}'. Skriv fx 12 eller 2026-12."
        ) from None
    if not 1 <= maaned <= 12:
        raise BrugerFejl(f"Måneden skal være mellem 1 og 12, ikke {maaned}.")
    return aar, maaned
