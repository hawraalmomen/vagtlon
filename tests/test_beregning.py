from datetime import date, time

import pytest

from vagtlon.beregning import (
    Indstillinger,
    Job,
    Vagt,
    aarsfribeloeb,
    beregn_maaned,
    beregn_vagt,
    brutto,
    danske_helligdage,
    fribeloeb_status,
    timer_tilbage,
)
from vagtlon.fejl import BrugerFejl

NOMECO = Job("Nomeco", 146.90, 10)
IND = Indstillinger(
    jobs=(NOMECO,),
    traekprocent=37,
    maanedsfradrag=4000,
    su_maaneder=12,
    fribeloeb_laveste=20749,
    fribeloeb_mellemste=23598,
)


def vagt(dag: date, start: int, slut: int, pause: int = 0, job: str = "") -> Vagt:
    return Vagt(None, dag, time(start), time(slut), pause, job)


def test_almindelig_vagt():
    assert vagt(date(2026, 12, 5), 8, 16).timer == 8


def test_vagt_over_midnat():
    assert vagt(date(2026, 12, 5), 22, 6).timer == 8


def test_pause_traekkes_fra():
    assert vagt(date(2026, 12, 5), 8, 16, pause=30).timer == 7.5


def test_for_lang_pause_afvises():
    with pytest.raises(BrugerFejl):
        vagt(date(2026, 12, 5), 8, 9, pause=60)


def test_timeloen_med_fritvalg():
    assert NOMECO.effektiv_timeloen == pytest.approx(161.59)


def test_maaned_med_skat():
    seddel = beregn_maaned([vagt(date(2026, 12, 5), 8, 18)], IND)  # 10 timer
    assert seddel.brutto == pytest.approx(1615.90)
    assert seddel.am_bidrag == pytest.approx(129.272)
    # 1615,90 - 129,27 = 1486,63 er under fradraget på 4000, så ingen A-skat
    assert seddel.a_skat == 0
    assert seddel.netto == pytest.approx(1486.628)


def test_a_skat_over_fradrag():
    vagter = [vagt(date(2026, 12, d), 8, 18) for d in range(1, 5)]  # 40 timer
    seddel = beregn_maaned(vagter, IND)
    forventet = (6463.60 * 0.92 - 4000) * 0.37
    assert seddel.a_skat == pytest.approx(forventet)


def test_ingen_vagter_giver_nul():
    assert beregn_maaned([], IND).netto == 0


def test_aarsfribeloeb_hele_aaret_paa_su():
    assert aarsfribeloeb(IND) == 12 * 20749


def test_aarsfribeloeb_med_maaneder_uden_su():
    ind = Indstillinger(**{**IND.__dict__, "su_maaneder": 10})
    assert aarsfribeloeb(ind) == 10 * 20749 + 2 * 23598


def test_fribeloeb_skelner_mellem_tjent_og_planlagt():
    idag = date(2026, 12, 10)
    vagter = [
        vagt(date(2026, 12, 5), 8, 18),  # tjent
        vagt(date(2026, 12, 20), 8, 18),  # planlagt
        vagt(date(2025, 12, 20), 8, 18),  # sidste år, tæller ikke
    ]
    status = fribeloeb_status(vagter, IND, idag)
    assert status.optjent == pytest.approx(1615.90 * 0.92)
    assert status.planlagt == pytest.approx(1615.90 * 0.92)


def test_tidligere_indkomst_tæller_kun_i_samme_aar():
    ind = Indstillinger(
        **{**IND.__dict__, "tidligere_indkomst": 100000, "tidligere_indkomst_aar": 2025}
    )
    assert fribeloeb_status([], ind, date(2026, 1, 2)).optjent == 0


def test_overskredet_fribeloeb():
    ind = Indstillinger(
        **{**IND.__dict__, "tidligere_indkomst": 300000, "tidligere_indkomst_aar": 2026}
    )
    status = fribeloeb_status([], ind, date(2026, 12, 1))
    assert status.overskredet
    assert timer_tilbage(status, NOMECO) == 0


def test_timer_tilbage():
    status = fribeloeb_status([], IND, date(2026, 6, 1))
    assert timer_tilbage(status, NOMECO) == pytest.approx(12 * 20749 / (161.59 * 0.92))


# ---------- flere jobs ----------

EKSAMEN = Job("Eksamensvagt", 160.0)
TO_JOBS = Indstillinger(**{**IND.__dict__, "jobs": (NOMECO, EKSAMEN)})


def test_hver_vagt_faar_sit_eget_jobs_timeloen():
    vagter = [
        vagt(date(2026, 12, 5), 8, 18, job="Nomeco"),  # 10 t * 161,59
        vagt(date(2026, 12, 6), 8, 12, job="Eksamensvagt"),  # 4 t * 160
    ]
    assert brutto(vagter, TO_JOBS) == pytest.approx(1615.90 + 640)


def test_vagt_uden_job_bruger_standardjobbet():
    assert brutto([vagt(date(2026, 12, 5), 8, 18)], TO_JOBS) == pytest.approx(1615.90)


def test_vagt_med_slettet_job_bruger_standardjobbet():
    assert brutto([vagt(date(2026, 12, 5), 8, 18, job="Findes ikke")], TO_JOBS) == pytest.approx(
        1615.90
    )


def test_find_job_skelner_ikke_store_og_smaa_bogstaver():
    assert TO_JOBS.find_job(" eksamensVAGT ") == EKSAMEN
    assert TO_JOBS.find_job("Netto") is None


def test_alle_jobs_taeller_med_i_fribeloebet():
    vagter = [
        vagt(date(2026, 12, 5), 8, 18, job="Nomeco"),
        vagt(date(2026, 12, 6), 8, 12, job="Eksamensvagt"),
    ]
    status = fribeloeb_status(vagter, TO_JOBS, date(2026, 12, 10))
    assert status.optjent == pytest.approx((1615.90 + 640) * 0.92)


@pytest.mark.parametrize(
    ("navn", "timeloen", "fritvalg"), [("", 150, 0), ("X", 0, 0), ("X", 150, 101)]
)
def test_ugyldigt_job_afvises(navn, timeloen, fritvalg):
    with pytest.raises(BrugerFejl):
        Job(navn, timeloen, fritvalg)


def test_mindst_et_job():
    with pytest.raises(BrugerFejl):
        Indstillinger(**{**IND.__dict__, "jobs": ()})


# ---------- tillæg ----------


def test_danske_helligdage_2026():
    dage = danske_helligdage(2026)
    assert date(2026, 4, 3) in dage  # langfredag
    assert date(2026, 4, 6) in dage  # 2. påskedag
    assert date(2026, 5, 14) in dage  # Kristi himmelfart
    assert date(2026, 5, 25) in dage  # 2. pinsedag
    assert date(2026, 12, 25) in dage
    assert date(2026, 5, 1) not in dage  # store bededag er afskaffet
    assert date(2023, 5, 5) in danske_helligdage(2023)  # men fandtes i 2023


def test_aftentillaeg_over_midnat():
    job = Job("Lager", 100, aftentillaeg=20, aften_fra=time(18), aften_til=time(6))
    loen = beregn_vagt(vagt(date(2026, 12, 7), 16, 2), job)  # 16-02: 8 aftentimer (18-02)
    assert loen.grundloen == 1000
    assert loen.aftentillaeg == pytest.approx(8 * 20)


def test_helligdagstillaeg_kun_paa_helligdagen():
    job = Job("Lager", 100, helligdagstillaeg=50)
    loen = beregn_vagt(vagt(date(2026, 12, 25), 20, 4), job)  # juledag 20-24, 26/12 00-04
    assert loen.helligdagstillaeg == pytest.approx(8 * 50)  # 26/12 er også helligdag
    loen = beregn_vagt(vagt(date(2026, 12, 24), 20, 4), job)  # 24/12 er ikke helligdag
    assert loen.helligdagstillaeg == pytest.approx(4 * 50)


def test_overarbejde_efter_antal_timer():
    job = Job("Lager", 100, overarbejdstillaeg=30, overarbejde_efter_timer=8)
    loen = beregn_vagt(vagt(date(2026, 12, 7), 6, 17, pause=60), job)  # 10 timer
    assert loen.overarbejdstillaeg == pytest.approx(2 * 30)
    assert beregn_vagt(vagt(date(2026, 12, 7), 8, 16), job).overarbejdstillaeg == 0


def test_fritvalg_beregnes_ogsaa_af_tillaeg():
    job = Job("Lager", 100, fritvalg_procent=10, aftentillaeg=20)
    loen = beregn_vagt(vagt(date(2026, 12, 7), 18, 20), job)  # 2 aftentimer
    assert loen.fritvalg == pytest.approx((200 + 40) * 0.10)
    assert loen.i_alt == pytest.approx(264)


def test_loenseddel_viser_tillaeg():
    ind = Indstillinger(**{**IND.__dict__, "jobs": (Job("Lager", 100, aftentillaeg=20),)})
    seddel = beregn_maaned([vagt(date(2026, 12, 7), 18, 20)], ind)
    assert seddel.tillaeg == pytest.approx(40)
    assert seddel.brutto == pytest.approx(240)


def test_ingen_aftenperiode_naar_fra_og_til_er_ens():
    job = Job("Lager", 100, aftentillaeg=20, aften_fra=time(0), aften_til=time(0))
    assert beregn_vagt(vagt(date(2026, 12, 7), 18, 23), job).aftentillaeg == 0


def test_ret_job_med_navn_der_findes_afvises():
    with pytest.raises(BrugerFejl):
        TO_JOBS.med_job_rettet(NOMECO, Job("eksamensvagt", 150))


def test_negativt_tillaeg_afvises():
    with pytest.raises(BrugerFejl):
        Job("Lager", 100, aftentillaeg=-5)
