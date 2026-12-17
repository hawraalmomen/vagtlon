"""Al beregning af løn, skat og fribeløb.

Modulet læser og skriver ingenting, så alle funktioner kan testes direkte.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from vagtlon.fejl import BrugerFejl

AM_BIDRAG_SATS = 0.08  # 8 % af lønnen før skat


@dataclass(frozen=True)
class Indstillinger:
    timeloen: float
    fritvalg_procent: float
    traekprocent: float
    maanedsfradrag: float
    su_maaneder: int
    fribeloeb_laveste: float
    fribeloeb_mellemste: float
    tidligere_indkomst: float = 0.0
    tidligere_indkomst_aar: int = 0

    @property
    def effektiv_timeloen(self) -> float:
        """Timeløn inklusive fritvalg, fx 146,90 + 10 % = 161,59."""
        return self.timeloen * (1 + self.fritvalg_procent / 100)


@dataclass(frozen=True)
class Vagt:
    id: int | None
    dato: date
    start: time
    slut: time
    pause_minutter: int = 0

    def __post_init__(self) -> None:
        if self.pause_minutter < 0:
            raise BrugerFejl("Pausen kan ikke være negativ.")
        if self.timer <= 0:
            raise BrugerFejl("Pausen er lige så lang som eller længere end vagten.")

    @property
    def timer(self) -> float:
        begyndelse = datetime.combine(self.dato, self.start)
        afslutning = datetime.combine(self.dato, self.slut)
        if afslutning <= begyndelse:  # vagten går over midnat
            afslutning += timedelta(days=1)
        minutter = (afslutning - begyndelse).total_seconds() / 60 - self.pause_minutter
        return minutter / 60


@dataclass(frozen=True)
class Loenseddel:
    timer: float
    brutto: float
    am_bidrag: float
    a_skat: float

    @property
    def netto(self) -> float:
        return self.brutto - self.am_bidrag - self.a_skat


@dataclass(frozen=True)
class FribeloebStatus:
    fribeloeb: float
    optjent: float  # indkomst efter AM-bidrag til og med i dag
    planlagt: float  # indkomst efter AM-bidrag fra fremtidige vagter

    @property
    def tilbage(self) -> float:
        return self.fribeloeb - self.optjent - self.planlagt

    @property
    def overskredet(self) -> bool:
        return self.tilbage < 0


def brutto(vagter: list[Vagt], ind: Indstillinger) -> float:
    return sum(v.timer for v in vagter) * ind.effektiv_timeloen


def beregn_maaned(vagter: list[Vagt], ind: Indstillinger) -> Loenseddel:
    """Estimerer lønsedlen for én måned ud fra trækprocent og månedsfradrag."""
    loen = brutto(vagter, ind)
    am_bidrag = loen * AM_BIDRAG_SATS
    skattepligtig = max(0.0, loen - am_bidrag - ind.maanedsfradrag)
    a_skat = skattepligtig * ind.traekprocent / 100
    return Loenseddel(sum(v.timer for v in vagter), loen, am_bidrag, a_skat)


def aarsfribeloeb(ind: Indstillinger) -> float:
    """Laveste fribeløb i SU-måneder, mellemste i de øvrige måneder."""
    andre_maaneder = 12 - ind.su_maaneder
    return ind.su_maaneder * ind.fribeloeb_laveste + andre_maaneder * ind.fribeloeb_mellemste


def fribeloeb_status(vagter: list[Vagt], ind: Indstillinger, idag: date) -> FribeloebStatus:
    i_aar = [v for v in vagter if v.dato.year == idag.year]
    gaaet = [v for v in i_aar if v.dato <= idag]
    kommende = [v for v in i_aar if v.dato > idag]

    tidligere = ind.tidligere_indkomst if ind.tidligere_indkomst_aar == idag.year else 0.0
    efter_am = 1 - AM_BIDRAG_SATS
    return FribeloebStatus(
        fribeloeb=aarsfribeloeb(ind),
        optjent=tidligere + brutto(gaaet, ind) * efter_am,
        planlagt=brutto(kommende, ind) * efter_am,
    )


def timer_tilbage(status: FribeloebStatus, ind: Indstillinger) -> float:
    """Hvor mange timer man kan arbejde mere i år, før fribeløbet er brugt."""
    pr_time = ind.effektiv_timeloen * (1 - AM_BIDRAG_SATS)
    return max(0.0, status.tilbage / pr_time)
