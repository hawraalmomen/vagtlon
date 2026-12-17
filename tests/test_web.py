from datetime import date, time
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vagtlon import lager
from vagtlon.beregning import Indstillinger, Vagt

SIDE = str(Path(__file__).parents[1] / "src" / "vagtlon" / "web.py")


@pytest.fixture(autouse=True)
def tom_datamappe(tmp_path, monkeypatch):
    monkeypatch.setenv("VAGTLON_HOME", str(tmp_path))


def gem_standard_indstillinger():
    lager.gem_indstillinger(Indstillinger(146.9, 10, 37, 4000, 12, 20749, 23598))


def test_foerste_besoeg_viser_opsaetning():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    assert not side.exception
    assert "Velkommen" in side.info[0].value


def test_gem_indstillinger_i_browseren():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.number_input[0].set_value(146.9)
    side.button[0].click().run()
    assert not side.exception
    assert lager.hent_indstillinger().timeloen == 146.9
    assert "gemt" in side.success[0].value


def test_timeloen_skal_udfyldes():
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.button[0].click().run()
    assert "timeløn" in side.error[0].value


def test_registrer_vagt():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.time_input[0].set_value(time(8))
    side.time_input[1].set_value(time(18))
    side.button[0].click().run()  # "Gem vagt"
    assert not side.exception
    assert len(lager.Database().hent()) == 1
    assert "1.615,90 kr." in side.success[0].value


def test_for_lang_pause_giver_fejl_ikke_crash():
    gem_standard_indstillinger()
    side = AppTest.from_file(SIDE, default_timeout=30).run()
    side.time_input[0].set_value(time(8))
    side.time_input[1].set_value(time(9))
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
    assert side.metric[2].label == "Timer tilbage i år"

    slet_knap = next(b for b in side.button if b.label == "Slet valgt vagt")
    slet_knap.click().run()
    assert lager.Database().hent() == []
    assert "slettet" in side.success[0].value
