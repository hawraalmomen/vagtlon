"""Streamlit-side til brugere, der hellere vil bruge browseren end terminalen.

Startes med `vagtlon web`. Siden bruger de samme moduler (beregning, lager, visning)
og den samme database som CLI'et, så det er lige meget, hvor en vagt registreres.
"""

from dataclasses import replace
from datetime import date, time

import streamlit as st

from vagtlon import beregning, lager
from vagtlon.beregning import Indstillinger, Job, Vagt
from vagtlon.fejl import BrugerFejl
from vagtlon.parsing import parse_tid
from vagtlon.visning import (
    ESTIMAT_BEMAERKNING,
    MAANEDER,
    STANDARD_FRIBELOEB_LAVESTE,
    STANDARD_FRIBELOEB_MELLEMSTE,
    beskriv_vagt,
    kr,
    tal,
)


def tidsfelt(label: str, standard: time, key: str | None = None) -> str:
    """Tekstfelt til et klokkeslæt. Bruges i stedet for st.time_input, så man kan skrive
    præcise tider (fx 17:07), og så tiden altid vises med kolon uanset sprogindstillinger."""
    return st.text_input(
        label, value=klokkeslaet(standard), key=key, help="Skriv fx 17:00, 8:30 eller 17"
    )


def laes_tider(start_tekst: str, slut_tekst: str) -> tuple[time, time]:
    """Samme parse_tid som i terminalen. Rejser BrugerFejl ved ugyldige tider."""
    start, slut = parse_tid(start_tekst), parse_tid(slut_tekst)
    if start == slut:
        raise BrugerFejl("Start og slut kan ikke være det samme tidspunkt.")
    return start, slut


def klokkeslaet(tidspunkt: time) -> str:
    return f"{tidspunkt:%H:%M}"


def vis_besked() -> None:
    """Viser en besked, der blev gemt i session_state før siden blev genindlæst."""
    besked = st.session_state.pop("besked", None)
    if besked:
        st.success(besked)


def gem_besked_og_genindlaes(besked: str) -> None:
    # st.rerun() kører hele scriptet forfra, så beskeden gemmes i session_state imellem.
    st.session_state["besked"] = besked
    st.rerun()


def side_status(ind: Indstillinger, database: lager.Database, idag: date) -> None:
    status = beregning.fribeloeb_status(database.hent(idag.year), ind, idag)
    maaned = MAANEDER[idag.month - 1]
    maanedens_vagter = database.hent(idag.year, idag.month)
    seddel = beregning.beregn_maaned(maanedens_vagter, ind)  # hele måneden
    # "Indtil videre" er kun de vagter, der allerede er gået (til og med i dag).
    indtil_nu = beregning.beregn_maaned([v for v in maanedens_vagter if v.dato <= idag], ind)

    kolonne1, kolonne2, kolonne3 = st.columns(3)
    kolonne1.metric(
        f"Indtil videre i {maaned}",
        kr(indtil_nu.netto),
        help="Udbetaling efter skat for vagter til og med i dag",
    )
    kolonne2.metric("Tilbage af fribeløbet", kr(status.tilbage))
    timer = beregning.timer_tilbage(status, ind.standard_job)
    kolonne3.metric(f"Timer tilbage hos {ind.standard_job.navn}", tal(timer, 0))
    if len(ind.jobs) > 1:
        andre = ", ".join(
            f"{tal(beregning.timer_tilbage(status, job), 0)} timer hos {job.navn}"
            for job in ind.jobs[1:]
        )
        st.caption(f"Eller i dine andre jobs: {andre}.")

    brugt = (status.optjent + status.planlagt) / status.fribeloeb if status.fribeloeb else 1.0
    st.progress(min(max(brugt, 0.0), 1.0), text=f"{tal(brugt * 100, 0)} % af fribeløbet brugt")
    if status.overskredet:
        st.error(f"Du er {kr(-status.tilbage)} over dit SU-fribeløb i {idag.year}.")

    st.subheader(f"Hele {maaned} {idag.year}, inkl. planlagte vagter")
    st.table(
        {
            "Post": [
                "Timer",
                "Før skat",
                "Heraf tillæg",
                "AM-bidrag",
                "A-skat",
                "Forventet udbetalt",
            ],
            "Beløb": [
                tal(seddel.timer),
                kr(seddel.brutto),
                kr(seddel.tillaeg),
                kr(-seddel.am_bidrag),
                kr(-seddel.a_skat),
                kr(seddel.netto),
            ],
        }
    )

    st.subheader(f"SU-fribeløb {idag.year}")
    st.table(
        {
            "Post": ["Fribeløb i år", "Tjent til i dag", "Planlagte vagter", "Tilbage"],
            "Beløb": [
                kr(status.fribeloeb),
                kr(status.optjent),
                kr(status.planlagt),
                kr(status.tilbage),
            ],
        }
    )
    st.caption(ESTIMAT_BEMAERKNING)


def side_vagter(ind: Indstillinger, database: lager.Database, idag: date) -> None:
    with st.form("ny_vagt", clear_on_submit=True):
        st.subheader("Registrér en vagt")
        # Valgmuligheden vises kun, når der er mere end ét job.
        job = (
            st.selectbox("Job", ind.jobs, format_func=lambda j: j.navn)
            if len(ind.jobs) > 1
            else ind.standard_job
        )
        dato = st.date_input("Dato", value=idag, format="DD/MM/YYYY")
        start_tekst = tidsfelt("Start", time(8), key="ny_start")
        slut_tekst = tidsfelt("Slut", time(16), key="ny_slut")
        pause = st.number_input("Ubetalt pause (minutter)", min_value=0, step=5, value=0)
        if st.form_submit_button("Gem vagt", type="primary"):
            try:
                start, slut = laes_tider(start_tekst, slut_tekst)
                vagt = Vagt(None, dato, start, slut, int(pause), job.navn)
            except BrugerFejl as fejl:
                st.error(str(fejl))
            else:
                database.tilfoej(vagt)
                loen = beregning.beregn_vagt(vagt, job)
                tillaeg = f", heraf tillæg {kr(loen.tillaeg)}" if loen.tillaeg else ""
                beskrivelse = beskriv_vagt(vagt, jobnavn(ind, vagt))
                gem_besked_og_genindlaes(
                    f"Vagt gemt: {beskrivelse} ({kr(loen.i_alt)} før skat{tillaeg})"
                )

    vagter = list(reversed(database.hent()))  # nyeste først
    st.subheader("Dine vagter")
    if not vagter:
        st.info("Ingen vagter endnu. Registrér din første vagt ovenfor.")
        return

    beskrivelser = [beskriv_vagt(v, jobnavn(ind, v)) for v in vagter]
    st.table({"Nr.": [v.id for v in vagter], "Vagt": beskrivelser})

    st.subheader("Ret eller slet en vagt")
    valgt = st.selectbox(
        "Vælg vagt",
        vagter,
        format_func=lambda v: f"#{v.id}  {beskriv_vagt(v, jobnavn(ind, v))}",
    )
    ret_vagt(ind, database, valgt)
    if st.button("Slet valgt vagt"):
        database.slet(valgt.id)
        gem_besked_og_genindlaes(f"Vagt #{valgt.id} er slettet.")


def ret_vagt(ind: Indstillinger, database: lager.Database, vagt: Vagt) -> None:
    """Formular, der er udfyldt med den valgte vagts nuværende værdier."""
    # key indeholder vagtens id, så felterne nulstilles, når man vælger en anden vagt.
    with st.form(f"ret_{vagt.id}"):
        job = (
            st.selectbox(
                "Job",
                ind.jobs,
                index=ind.jobs.index(ind.job_for_vagt(vagt)),
                format_func=lambda j: j.navn,
                key=f"ret_job_{vagt.id}",
            )
            if len(ind.jobs) > 1
            else ind.standard_job
        )
        dato = st.date_input(
            "Dato", value=vagt.dato, format="DD/MM/YYYY", key=f"ret_dato_{vagt.id}"
        )
        start_tekst = tidsfelt("Start", vagt.start, key=f"ret_start_{vagt.id}")
        slut_tekst = tidsfelt("Slut", vagt.slut, key=f"ret_slut_{vagt.id}")
        pause = st.number_input(
            "Ubetalt pause (minutter)",
            min_value=0,
            step=5,
            value=vagt.pause_minutter,
            key=f"ret_pause_{vagt.id}",
        )
        if st.form_submit_button("Gem ændringer", type="primary"):
            try:
                start, slut = laes_tider(start_tekst, slut_tekst)
                ny = Vagt(vagt.id, dato, start, slut, int(pause), job.navn)
            except BrugerFejl as fejl:
                st.error(str(fejl))
                return
            database.opdater(ny)
            gem_besked_og_genindlaes(
                f"Vagt #{vagt.id} rettet: {beskriv_vagt(ny, jobnavn(ind, ny))}"
            )


def jobnavn(ind: Indstillinger, vagt: Vagt) -> str | None:
    """Jobnavnet vises kun, når man har mere end ét job."""
    return ind.job_for_vagt(vagt).navn if len(ind.jobs) > 1 else None


def job_formular(noegle: str, job: Job | None, knap: str) -> Job | None:
    """Formular til at oprette (job=None) eller rette et job.

    Returnerer det nye Job, når der trykkes på knappen og værdierne er gyldige, ellers None.
    noegle gør felternes key unikke, så flere formularer kan være på siden samtidig.
    """
    with st.form(noegle, clear_on_submit=job is None):
        navn = st.text_input("Navn", value=job.navn if job else "", key=f"{noegle}_navn")
        venstre, hoejre = st.columns(2)
        timeloen = venstre.number_input(
            "Timeløn (kr.)",
            min_value=0.0,
            step=0.5,
            value=float(job.timeloen) if job else 0.0,
            key=f"{noegle}_timeloen",
        )
        fritvalg = hoejre.number_input(
            "Fritvalg/opsparing (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(job.fritvalg_procent) if job else 0.0,
            key=f"{noegle}_fritvalg",
        )

        st.markdown("**Tillæg** i kr. pr. time (0 = intet tillæg)")
        kol1, kol2, kol3 = st.columns(3)
        aften = kol1.number_input(
            "Aftentillæg",
            min_value=0.0,
            value=float(job.aftentillaeg) if job else 0.0,
            key=f"{noegle}_aften",
        )
        with kol2:
            aften_fra = tidsfelt(
                "Aften fra", job.aften_fra if job else time(18), key=f"{noegle}_aften_fra"
            )
        with kol3:
            aften_til = tidsfelt(
                "Aften til", job.aften_til if job else time(6), key=f"{noegle}_aften_til"
            )
        kol1, kol2, kol3 = st.columns(3)
        helligdag = kol1.number_input(
            "Helligdagstillæg",
            min_value=0.0,
            value=float(job.helligdagstillaeg) if job else 0.0,
            key=f"{noegle}_helligdag",
        )
        overarbejde = kol2.number_input(
            "Overarbejdstillæg",
            min_value=0.0,
            value=float(job.overarbejdstillaeg) if job else 0.0,
            key=f"{noegle}_overarbejde",
        )
        overarbejde_efter = kol3.number_input(
            "Overarbejde efter (timer pr. vagt)",
            min_value=0.0,
            step=0.5,
            value=float(job.overarbejde_efter_timer) if job else 0.0,
            key=f"{noegle}_overarbejde_efter",
        )

        if st.form_submit_button(knap, type="primary"):
            try:
                return Job(
                    navn.strip(),
                    timeloen,
                    fritvalg,
                    aften,
                    parse_tid(aften_fra),
                    parse_tid(aften_til),
                    helligdag,
                    overarbejde,
                    overarbejde_efter,
                )
            except BrugerFejl as fejl:
                st.error(str(fejl))
    return None


def side_jobs(ind: Indstillinger, database: lager.Database) -> None:
    st.subheader("Dine jobs")
    st.table(
        {
            "Job": [j.navn for j in ind.jobs],
            "Timeløn": [kr(j.timeloen) for j in ind.jobs],
            "Fritvalg": [f"{tal(j.fritvalg_procent)} %" for j in ind.jobs],
            "Aften": [kr(j.aftentillaeg) for j in ind.jobs],
            "Helligdag": [kr(j.helligdagstillaeg) for j in ind.jobs],
            "Overarbejde": [kr(j.overarbejdstillaeg) for j in ind.jobs],
        }
    )
    st.caption("Det første job er standard og bruges, når du ikke vælger et andet.")

    # Opret
    st.subheader("Tilføj et job")
    nyt = job_formular("nyt_job", None, "Tilføj job")
    if nyt:
        if ind.find_job(nyt.navn):
            st.error(f"Du har allerede et job ved navn '{nyt.navn}'.")
        else:
            lager.gem_indstillinger(replace(ind, jobs=(*ind.jobs, nyt)))
            gem_besked_og_genindlaes(f"Job tilføjet: {nyt.navn}")

    # Ret og slet
    st.subheader("Ret eller slet et job")
    valgt = st.selectbox("Vælg job", ind.jobs, format_func=lambda j: j.navn, key="vaelg_job")
    noegle = f"ret_job_{ind.jobs.index(valgt)}"
    rettet = job_formular(noegle, valgt, "Gem ændringer i job")
    if rettet:
        try:
            lager.gem_indstillinger(ind.med_job_rettet(valgt, rettet))
        except BrugerFejl as fejl:
            st.error(str(fejl))
        else:
            if rettet.navn != valgt.navn:
                database.omdoeb_job(valgt.navn, rettet.navn)
            gem_besked_og_genindlaes(f"Job rettet: {rettet.navn}")

    if valgt != ind.standard_job and st.button("Slet valgt job"):
        antal = database.antal_vagter_for_job(valgt.navn)
        if antal:
            st.error(f"{valgt.navn} har {antal} vagter. Slet dem først under Vagter.")
        else:
            lager.gem_indstillinger(replace(ind, jobs=tuple(j for j in ind.jobs if j != valgt)))
            gem_besked_og_genindlaes(f"Job slettet: {valgt.navn}")


def side_indstillinger(ind: Indstillinger | None) -> None:
    aar = date.today().year
    with st.form("indstillinger"):
        # Første gang skal man oprette sit job her. Bagefter rettes jobs under fanen Jobs.
        if ind is None:
            st.subheader("Dit job (tillæg og flere jobs tilføjer du bagefter under Jobs)")
            navn = st.text_input("Navn på jobbet", value="Mit job")
            timeloen = st.number_input("Timeløn (kr.)", min_value=0.0, step=0.5)
            fritvalg = st.number_input("Fritvalg/opsparing (%)", min_value=0.0, max_value=100.0)
        st.subheader("Dit skattekort (står på din forskudsopgørelse)")
        traek = st.number_input(
            "Trækprocent",
            min_value=0.0,
            max_value=100.0,
            value=float(ind.traekprocent) if ind else 37.0,
        )
        fradrag = st.number_input(
            "Månedsfradrag (kr.)", min_value=0.0, value=float(ind.maanedsfradrag) if ind else 0.0
        )
        st.subheader("SU (tjek fribeløbene på su.dk, de ændres hvert år)")
        su_maaneder = st.number_input(
            "Antal måneder med SU i år",
            min_value=0,
            max_value=12,
            value=ind.su_maaneder if ind else 12,
        )
        laveste = st.number_input(
            "Månedsfribeløb i SU-måneder (kr.)",
            min_value=0.0,
            value=float(ind.fribeloeb_laveste) if ind else STANDARD_FRIBELOEB_LAVESTE,
        )
        mellemste = st.number_input(
            "Månedsfribeløb i måneder uden SU (kr.)",
            min_value=0.0,
            value=float(ind.fribeloeb_mellemste) if ind else STANDARD_FRIBELOEB_MELLEMSTE,
        )
        tidligere = st.number_input(
            f"Løn efter AM-bidrag, du allerede har tjent i {aar} uden for vagtlon (kr.)",
            min_value=0.0,
            value=float(ind.tidligere_indkomst)
            if ind and ind.tidligere_indkomst_aar == aar
            else 0.0,
        )

        if st.form_submit_button("Gem indstillinger", type="primary"):
            if ind is None:
                if timeloen <= 0:
                    st.error("Skriv din timeløn.")
                    return
                try:
                    jobs: tuple[Job, ...] = (Job(navn.strip(), timeloen, fritvalg),)
                except BrugerFejl as fejl:
                    st.error(str(fejl))
                    return
            else:
                jobs = ind.jobs
            lager.gem_indstillinger(
                Indstillinger(
                    jobs=jobs,
                    traekprocent=traek,
                    maanedsfradrag=fradrag,
                    su_maaneder=int(su_maaneder),
                    fribeloeb_laveste=laveste,
                    fribeloeb_mellemste=mellemste,
                    tidligere_indkomst=tidligere,
                    tidligere_indkomst_aar=aar,
                )
            )
            gem_besked_og_genindlaes("Indstillingerne er gemt.")


def main() -> None:
    st.set_page_config(page_title="vagtlon", page_icon="💰")
    st.title("vagtlon")
    st.caption("Hold styr på dine vagter, din løn og dit SU-fribeløb.")
    vis_besked()

    try:
        ind = lager.hent_indstillinger()
    except BrugerFejl:
        st.info("Velkommen! Udfyld dine oplysninger for at komme i gang.")
        side_indstillinger(None)
        return

    database = lager.Database()
    idag = date.today()
    faner = st.tabs(["Status", "Vagter", "Jobs", "Indstillinger"])
    status_fane, vagter_fane, jobs_fane, indstillinger_fane = faner
    with status_fane:
        side_status(ind, database, idag)
    with vagter_fane:
        side_vagter(ind, database, idag)
    with jobs_fane:
        side_jobs(ind, database)
    with indstillinger_fane:
        side_indstillinger(ind)


main()
