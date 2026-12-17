from datetime import date, time

import pytest

from vagtlon.beregning import (
    Indstillinger,
    Vagt,
    aarsfribeloeb,
    beregn_maaned,
    fribeloeb_status,
    timer_tilbage,
)
from vagtlon.fejl import BrugerFejl

IND = Indstillinger(
    timeloen=146.90,
    fritvalg_procent=10,
    traekprocent=37,
    maanedsfradrag=4000,
    su_maaneder=12,
    fribeloeb_laveste=20749,
    fribeloeb_mellemste=23598,
)


def vagt(dag: date, start: int, slut: int, pause: int = 0) -> Vagt:
    return Vagt(None, dag, time(start), time(slut), pause)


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
    assert IND.effektiv_timeloen == pytest.approx(161.59)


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
    assert timer_tilbage(status, ind) == 0


def test_timer_tilbage():
    status = fribeloeb_status([], IND, date(2026, 6, 1))
    assert timer_tilbage(status, IND) == pytest.approx(12 * 20749 / (161.59 * 0.92))
