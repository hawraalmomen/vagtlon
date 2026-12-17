"""Streamlit-side til brugere, der hellere vil bruge browseren end terminalen.

Startes med `vagtlon web`. Siden bruger de samme moduler (beregning, lager, visning)
og den samme database som CLI'et, så det er lige meget, hvor en vagt registreres.
"""

from datetime import date, time

import streamlit as st

from vagtlon import beregning, lager
from vagtlon.beregning import Indstillinger, Vagt
from vagtlon.fejl import BrugerFejl
from vagtlon.visning import (
    ESTIMAT_BEMAERKNING,
    MAANEDER,
    STANDARD_FRIBELOEB_LAVESTE,
    STANDARD_FRIBELOEB_MELLEMSTE,
    beskriv_vagt,
    kr,
    tal,
)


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
    seddel = beregning.beregn_maaned(database.hent(idag.year, idag.month), ind)

    kolonne1, kolonne2, kolonne3 = st.columns(3)
    kolonne1.metric(f"Udbetalt i {MAANEDER[idag.month - 1]}", kr(seddel.netto))
    kolonne2.metric("Tilbage af fribeløbet", kr(status.tilbage))
    kolonne3.metric("Timer tilbage i år", tal(beregning.timer_tilbage(status, ind), 0))

    brugt = (status.optjent + status.planlagt) / status.fribeloeb if status.fribeloeb else 1.0
    st.progress(min(max(brugt, 0.0), 1.0), text=f"{tal(brugt * 100, 0)} % af fribeløbet brugt")
    if status.overskredet:
        st.error(f"Du er {kr(-status.tilbage)} over dit SU-fribeløb i {idag.year}.")

    st.subheader(f"Løn for {MAANEDER[idag.month - 1]} {idag.year}")
    st.table(
        {
            "Post": ["Timer", "Før skat", "AM-bidrag", "A-skat", "Udbetalt"],
            "Beløb": [
                tal(seddel.timer),
                kr(seddel.brutto),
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
        dato = st.date_input("Dato", value=idag, format="DD/MM/YYYY")
        start = st.time_input("Start", value=time(8, 0), step=900)
        slut = st.time_input("Slut", value=time(16, 0), step=900)
        pause = st.number_input("Ubetalt pause (minutter)", min_value=0, step=5, value=0)
        if st.form_submit_button("Gem vagt", type="primary"):
            try:
                vagt = Vagt(None, dato, start, slut, int(pause))
            except BrugerFejl as fejl:
                st.error(str(fejl))
            else:
                if start == slut:
                    st.error("Start og slut kan ikke være det samme tidspunkt.")
                else:
                    database.tilfoej(vagt)
                    loen = kr(beregning.brutto([vagt], ind))
                    gem_besked_og_genindlaes(f"Vagt gemt: {beskriv_vagt(vagt)} ({loen} før skat)")

    vagter = list(reversed(database.hent(idag.year)))
    st.subheader(f"Dine vagter i {idag.year}")
    if not vagter:
        st.info("Ingen vagter endnu. Registrér din første vagt ovenfor.")
        return

    st.table({"Nr.": [v.id for v in vagter], "Vagt": [beskriv_vagt(v) for v in vagter]})
    valgt = st.selectbox(
        "Slet en vagt", vagter, format_func=lambda v: f"#{v.id}  {beskriv_vagt(v)}"
    )
    if st.button("Slet valgt vagt"):
        database.slet(valgt.id)
        gem_besked_og_genindlaes(f"Vagt #{valgt.id} er slettet.")


def side_indstillinger(ind: Indstillinger | None) -> None:
    aar = date.today().year
    with st.form("indstillinger"):
        st.subheader("Din løn")
        timeloen = st.number_input(
            "Timeløn (kr.)", min_value=0.0, value=float(ind.timeloen) if ind else 0.0, step=0.5
        )
        fritvalg = st.number_input(
            "Fritvalg/opsparing (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(ind.fritvalg_procent) if ind else 0.0,
        )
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
            if timeloen <= 0:
                st.error("Skriv din timeløn.")
                return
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
    status_fane, vagter_fane, indstillinger_fane = st.tabs(["Status", "Vagter", "Indstillinger"])
    with status_fane:
        side_status(ind, database, idag)
    with vagter_fane:
        side_vagter(ind, database, idag)
    with indstillinger_fane:
        side_indstillinger(ind)


main()
