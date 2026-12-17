from datetime import date, time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vagtlon import lager
from vagtlon.beregning import Indstillinger, Job, Vagt

SIDE = str(Path(__file__).parents[1] / "src" / "vagtlon" / "web.py")


@pytest.fixture(autouse=True)
def tom_datamappe(tmp_path, monkeypatch):
    monkeypatch.setenv("VAGTLON_HOME", str(tmp_path))


def vaelg_tid(side, label, tidspunkt):
    noegle = {"Start": "ny_start", "Slut": "ny_slut"}[label]
    side.text_input(key=noegle).set_value(f"{tidspunkt:%H:%M}")


def test_tider_vises_med_kolon():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    assert side.text_input(key="ny_start").value == "08:00"


def test_praecise_tidspunkter():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.text_input(key="ny_start").set_value("17:07")
    side.text_input(key="ny_slut").set_value("22.53")
    next(b for b in side.button if b.label == "Gem vagt").click().run()
    assert not side.exception
    vagt = lager.Database().hent()[0]
    assert (vagt.start, vagt.slut) == (time(17, 7), time(22, 53))


def test_ugyldig_tid_giver_fejl_ikke_crash():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.text_input(key="ny_start").set_value("25:00")
    next(b for b in side.button if b.label == "Gem vagt").click().run()
    assert not side.exception
    assert "klokkeslæt" in side.error[0].value
    assert lager.Database().hent() == []


def gem_standard_indstillinger():
    lager.gem_indstillinger(Indstillinger((Job("Nomeco", 146.9, 10),), 37, 4000, 12, 20749, 23598))


def test_foerste_besoeg_viser_opsaetning():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    assert not side.exception
    assert "Velkommen" in side.info[0].value


def test_gem_indstillinger_i_browseren():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.number_input[0].set_value(146.9)
    side.button[0].click().run()
    assert not side.exception
    assert lager.hent_indstillinger().standard_job.timeloen == 146.9
    assert "gemt" in side.success[0].value


def test_timeloen_skal_udfyldes():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.button[0].click().run()
    assert "timeløn" in side.error[0].value


def test_registrer_vagt():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    vaelg_tid(side, "Start", time(8))
    vaelg_tid(side, "Slut", time(18))
    side.button[0].click().run()  # "Gem vagt"
    assert not side.exception
    assert len(lager.Database().hent()) == 1
    assert "1.615,90 kr." in side.success[0].value


def test_for_lang_pause_giver_fejl_ikke_crash():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    vaelg_tid(side, "Start", time(8))
    vaelg_tid(side, "Slut", time(9))
    side.number_input[0].set_value(60)
    side.button[0].click().run()
    assert not side.exception
    assert side.error
    assert lager.Database().hent() == []


def test_status_og_slet():
    gem_standard_indstillinger()
    lager.Database().tilfoej(Vagt(None, date.today(), time(8), time(18)))
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    assert not side.exception
    assert side.metric[2].label == "Timer tilbage hos Nomeco"

    slet_knap = next(b for b in side.button if b.label == "Slet valgt vagt")
    slet_knap.click().run()
    assert lager.Database().hent() == []
    assert "slettet" in side.success[0].value


def test_tilfoej_job_og_vaelg_det_til_en_vagt():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.text_input(key="nyt_job_navn").set_value("Eksamensvagt")
    side.number_input(key="nyt_job_timeloen").set_value(160.0)
    next(b for b in side.button if b.label == "Tilføj job").click().run()
    assert not side.exception
    assert [j.navn for j in lager.hent_indstillinger().jobs] == ["Nomeco", "Eksamensvagt"]

    next(s for s in side.selectbox if s.label == "Job").select(lager.hent_indstillinger().jobs[1])
    vaelg_tid(side, "Start", time(8))
    vaelg_tid(side, "Slut", time(12))
    next(b for b in side.button if b.label == "Gem vagt").click().run()
    assert not side.exception
    assert lager.Database().hent()[0].job == "Eksamensvagt"
    assert "640,00 kr." in side.success[0].value


def test_ret_job_med_tillaeg_og_nyt_navn():
    gem_standard_indstillinger()
    lager.Database().tilfoej(Vagt(None, date(2026, 12, 5), time(17), time(23), job="Nomeco"))
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.text_input(key="ret_job_0_navn").set_value("Nomeco lager")
    side.number_input(key="ret_job_0_aften").set_value(25.0)
    next(b for b in side.button if b.label == "Gem ændringer i job").click().run()

    assert not side.exception
    job = lager.hent_indstillinger().standard_job
    assert job.navn == "Nomeco lager"
    assert job.aftentillaeg == 25.0
    assert lager.Database().hent()[0].job == "Nomeco lager"  # vagten fulgte med


def test_job_med_vagter_kan_ikke_slettes():
    jobs = (Job("Nomeco", 146.9, 10), Job("Eksamensvagt", 160))
    lager.gem_indstillinger(Indstillinger(jobs, 37, 4000, 12, 20749, 23598))
    lager.Database().tilfoej(Vagt(None, date.today(), time(8), time(12), job="Eksamensvagt"))
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.selectbox(key="vaelg_job").select(jobs[1]).run()
    next(b for b in side.button if b.label == "Slet valgt job").click().run()
    assert "har 1 vagter" in side.error[0].value
    assert len(lager.hent_indstillinger().jobs) == 2


def test_ret_vagt_i_browseren():
    gem_standard_indstillinger()
    vagt_id = lager.Database().tilfoej(Vagt(None, date(2026, 11, 21), time(8), time(16)))
    side = AppTest.from_file(SIDE, default_timeout=30).run()

    dato = next(d for d in side.date_input if d.key == f"ret_dato_{vagt_id}")
    assert dato.value == date(2026, 11, 21)  # formularen er udfyldt med vagtens værdier
    dato.set_value(date(2026, 4, 21))
    side.text_input(key=f"ret_slut_{vagt_id}").set_value("18:00")
    next(b for b in side.button if b.label == "Gem ændringer").click().run()

    assert not side.exception
    rettet = lager.Database().hent_en(vagt_id)
    assert rettet.dato == date(2026, 4, 21)
    assert rettet.slut == time(18)
    assert "rettet" in side.success[0].value


def test_indtil_videre_taeller_kun_vagter_til_og_med_i_dag():
    gem_standard_indstillinger()
    idag = date.today()
    db = lager.Database()
    db.tilfoej(Vagt(None, idag, time(8), time(18)))  # 10 t, tæller med
    if idag.day < 28:  # en planlagt vagt senere i samme måned tæller ikke med
        db.tilfoej(Vagt(None, idag.replace(day=28), time(8), time(18)))
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    metric = side.metric[0]
    assert metric.label.startswith("Indtil videre i")
    assert metric.value == "1.486,63 kr."  # 1.615,90 - 8 % AM-bidrag, under fradraget
