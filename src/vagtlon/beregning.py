"""Al beregning af løn, tillæg, skat og fribeløb.

Modulet læser og skriver ingenting, så alle funktioner kan testes direkte.
"""

from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from functools import cache

from dateutil.easter import easter

from vagtlon.fejl import BrugerFejl

AM_BIDRAG_SATS = 0.08  # 8 % af lønnen før skat


@cache
def danske_helligdage(aar: int) -> frozenset[date]:
    """Helligdage i Danmark. De fleste ligger et fast antal dage fra påskedag."""
    paaske = easter(aar)
    dage = {date(aar, 1, 1), date(aar, 12, 25), date(aar, 12, 26)}
    # skærtorsdag, langfredag, påskedag, 2. påskedag, Kristi himmelfart, pinsedag, 2. pinsedag
    for dage_fra_paaske in (-3, -2, 0, 1, 39, 49, 50):
        dage.add(paaske + timedelta(days=dage_fra_paaske))
    if aar < 2024:  # store bededag blev afskaffet fra 2024
        dage.add(paaske + timedelta(days=26))
    return frozenset(dage)


@dataclass(frozen=True)
class Job:
    navn: str
    timeloen: float
    fritvalg_procent: float = 0.0
    # Tillæg i kr. pr. time. 0 betyder, at jobbet ikke har det tillæg.
    aftentillaeg: float = 0.0
    aften_fra: time = time(18, 0)
    aften_til: time = time(6, 0)
    helligdagstillaeg: float = 0.0
    overarbejdstillaeg: float = 0.0
    overarbejde_efter_timer: float = 0.0  # timer i én vagt, før der er overarbejde

    def __post_init__(self) -> None:
        if not self.navn.strip():
            raise BrugerFejl("Jobbet skal have et navn.")
        if self.timeloen <= 0:
            raise BrugerFejl("Timelønnen skal være større end 0.")
        if not 0 <= self.fritvalg_procent <= 100:
            raise BrugerFejl("Fritvalg skal være mellem 0 og 100 %.")
        tal = (
            self.aftentillaeg,
            self.helligdagstillaeg,
            self.overarbejdstillaeg,
            self.overarbejde_efter_timer,
        )
        if min(tal) < 0:
            raise BrugerFejl("Tillæg og timer kan ikke være negative.")

    @property
    def effektiv_timeloen(self) -> float:
        """Timeløn inklusive fritvalg, fx 146,90 + 10 % = 161,59. Uden tillæg."""
        return self.timeloen * (1 + self.fritvalg_procent / 100)

    def er_aften(self, tidspunkt: time) -> bool:
        """Om et klokkeslæt ligger i aftenperioden. Perioden kan gå over midnat (18-06)."""
        fra, til = self.aften_fra, self.aften_til
        if fra == til:
            return False
        if fra < til:
            return fra <= tidspunkt < til
        return tidspunkt >= fra or tidspunkt < til


@dataclass(frozen=True)
class Indstillinger:
    jobs: tuple[Job, ...]  # det første job er standard
    traekprocent: float
    maanedsfradrag: float
    su_maaneder: int
    fribeloeb_laveste: float
    fribeloeb_mellemste: float
    tidligere_indkomst: float = 0.0
    tidligere_indkomst_aar: int = 0

    def __post_init__(self) -> None:
        if not self.jobs:
            raise BrugerFejl("Du skal have mindst ét job.")

    @property
    def standard_job(self) -> Job:
        return self.jobs[0]

    def find_job(self, navn: str) -> Job | None:
        """Finder et job ud fra navnet uden at skelne mellem store og små bogstaver."""
        for job in self.jobs:
            if job.navn.lower() == navn.strip().lower():
                return job
        return None

    def job_for_vagt(self, vagt: "Vagt") -> Job:
        """Vagter uden job (eller med et job, der ikke findes) bruger standardjobbet."""
        return self.find_job(vagt.job) or self.standard_job

    def med_job_rettet(self, gammelt: Job, nyt: Job) -> "Indstillinger":
        """Returnerer nye indstillinger, hvor ét job er udskiftet. Rækkefølgen bevares."""
        if nyt.navn.lower() != gammelt.navn.lower() and self.find_job(nyt.navn):
            raise BrugerFejl(f"Du har allerede et job ved navn '{nyt.navn}'.")
        return replace(self, jobs=tuple(nyt if j == gammelt else j for j in self.jobs))


@dataclass(frozen=True)
class Vagt:
    id: int | None
    dato: date
    start: time
    slut: time
    pause_minutter: int = 0
    job: str = ""  # tom = standardjobbet

    def __post_init__(self) -> None:
        if self.pause_minutter < 0:
            raise BrugerFejl("Pausen kan ikke være negativ.")
        if self.timer <= 0:
            raise BrugerFejl("Pausen er lige så lang som eller længere end vagten.")

    @property
    def begyndelse(self) -> datetime:
        return datetime.combine(self.dato, self.start)

    @property
    def afslutning(self) -> datetime:
        slut = datetime.combine(self.dato, self.slut)
        if slut <= self.begyndelse:  # vagten går over midnat
            slut += timedelta(days=1)
        return slut

    @property
    def timer(self) -> float:
        """Arbejdstimer, dvs. uden den ubetalte pause."""
        minutter = (self.afslutning - self.begyndelse).total_seconds() / 60
        return (minutter - self.pause_minutter) / 60


@dataclass(frozen=True)
class VagtLoen:
    grundloen: float
    aftentillaeg: float
    helligdagstillaeg: float
    overarbejdstillaeg: float
    fritvalg: float

    @property
    def tillaeg(self) -> float:
        return self.aftentillaeg + self.helligdagstillaeg + self.overarbejdstillaeg

    @property
    def i_alt(self) -> float:
        return self.grundloen + self.tillaeg + self.fritvalg


def beregn_vagt(vagt: Vagt, job: Job) -> VagtLoen:
    """Løn for én vagt. Vagten gennemgås minut for minut for at finde aften- og helligdagstid.

    Minut for minut er simpelt og håndterer vagter over midnat og ind i en helligdag.
    Pausen trækkes kun fra grundlønnen, fordi vi ikke ved, hvornår på vagten den blev holdt.
    """
    aften_minutter = 0
    helligdag_minutter = 0
    tidspunkt = vagt.begyndelse
    while tidspunkt < vagt.afslutning:
        if job.er_aften(tidspunkt.time()):
            aften_minutter += 1
        if tidspunkt.date() in danske_helligdage(tidspunkt.year):
            helligdag_minutter += 1
        tidspunkt += timedelta(minutes=1)

    overarbejde_timer = 0.0
    if job.overarbejde_efter_timer > 0:
        overarbejde_timer = max(0.0, vagt.timer - job.overarbejde_efter_timer)

    grundloen = vagt.timer * job.timeloen
    aften = aften_minutter / 60 * job.aftentillaeg
    helligdag = helligdag_minutter / 60 * job.helligdagstillaeg
    overarbejde = overarbejde_timer * job.overarbejdstillaeg
    fritvalg = (grundloen + aften + helligdag + overarbejde) * job.fritvalg_procent / 100
    return VagtLoen(grundloen, aften, helligdag, overarbejde, fritvalg)


@dataclass(frozen=True)
class Loenseddel:
    timer: float
    brutto: float
    am_bidrag: float
    a_skat: float
    tillaeg: float = 0.0  # den del af brutto, der er tillæg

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
    """Løn før skat inkl. tillæg og fritvalg. Hver vagt bruger sit eget jobs satser."""
    return sum(beregn_vagt(v, ind.job_for_vagt(v)).i_alt for v in vagter)


def beregn_maaned(vagter: list[Vagt], ind: Indstillinger) -> Loenseddel:
    """Estimerer lønsedlen for én måned ud fra trækprocent og månedsfradrag."""
    lonninger = [beregn_vagt(v, ind.job_for_vagt(v)) for v in vagter]
    loen = sum(vl.i_alt for vl in lonninger)
    am_bidrag = loen * AM_BIDRAG_SATS
    skattepligtig = max(0.0, loen - am_bidrag - ind.maanedsfradrag)
    a_skat = skattepligtig * ind.traekprocent / 100
    tillaeg = sum(vl.tillaeg for vl in lonninger)
    return Loenseddel(sum(v.timer for v in vagter), loen, am_bidrag, a_skat, tillaeg)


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


def timer_tilbage(status: FribeloebStatus, job: Job) -> float:
    """Ca. hvor mange timer man kan arbejde mere i år i et job (regnet uden tillæg)."""
    pr_time = job.effektiv_timeloen * (1 - AM_BIDRAG_SATS)
    return max(0.0, status.tilbage / pr_time)
