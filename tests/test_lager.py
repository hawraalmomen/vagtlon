from datetime import date, time

import pytest

from vagtlon import lager
from vagtlon.beregning import Indstillinger, Vagt
from vagtlon.fejl import BrugerFejl


@pytest.fixture(autouse=True)
def tom_datamappe(tmp_path, monkeypatch):
    monkeypatch.setenv("VAGTLON_HOME", str(tmp_path))


def test_gem_og_hent_vagter():
    db = lager.Database()
    vagt_id = db.tilfoej(Vagt(None, date(2026, 12, 5), time(17), time(23), 30))
    db.tilfoej(Vagt(None, date(2026, 11, 5), time(8), time(16)))

    vagter = db.hent(2026, 12)
    assert len(vagter) == 1
    assert vagter[0].id == vagt_id
    assert vagter[0].start == time(17)
    assert vagter[0].pause_minutter == 30
    assert len(db.hent(2026)) == 2
    assert len(db.hent()) == 2


def test_slet_vagt():
    db = lager.Database()
    vagt_id = db.tilfoej(Vagt(None, date(2026, 12, 5), time(17), time(23)))
    assert db.slet(vagt_id) is True
    assert db.slet(vagt_id) is False
    assert db.hent() == []


def test_manglende_indstillinger_giver_venlig_fejl():
    with pytest.raises(BrugerFejl, match="opsaet"):
        lager.hent_indstillinger()


def test_oedelagt_indstillingsfil(tmp_path):
    (tmp_path / "indstillinger.json").write_text("{ikke json")
    with pytest.raises(BrugerFejl, match="ugyldige"):
        lager.hent_indstillinger()


def test_gem_og_hent_indstillinger():
    ind = Indstillinger(146.9, 10, 37, 4000, 12, 20749, 23598)
    lager.gem_indstillinger(ind)
    assert lager.hent_indstillinger() == ind
