import json
import sqlite3
from datetime import date, time

import pytest

from vagtlon import lager
from vagtlon.beregning import Indstillinger, Job, Vagt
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
    jobs = (Job("Nomeco", 146.9, 10), Job("Eksamensvagt", 160))
    ind = Indstillinger(jobs, 37, 4000, 12, 20749, 23598)
    lager.gem_indstillinger(ind)
    assert lager.hent_indstillinger() == ind


def test_indstillinger_fra_version_1_laves_om_til_et_job(tmp_path):
    gammel = {
        "timeloen": 146.9,
        "fritvalg_procent": 10,
        "traekprocent": 37,
        "maanedsfradrag": 4000,
        "su_maaneder": 12,
        "fribeloeb_laveste": 20749,
        "fribeloeb_mellemste": 23598,
    }
    (tmp_path / "indstillinger.json").write_text(json.dumps(gammel))
    assert lager.hent_indstillinger().jobs == (Job("Mit job", 146.9, 10),)


def test_database_fra_version_1_faar_job_kolonne(tmp_path):
    sti = tmp_path / "vagter.db"
    with sqlite3.connect(sti) as forbindelse:
        forbindelse.execute(
            "CREATE TABLE vagter (id INTEGER PRIMARY KEY AUTOINCREMENT, dato TEXT NOT NULL, "
            "start TEXT NOT NULL, slut TEXT NOT NULL, pause_minutter INTEGER NOT NULL DEFAULT 0)"
        )
        forbindelse.execute(
            "INSERT INTO vagter (dato, start, slut) VALUES ('2026-12-05', '08:00', '16:00')"
        )
    forbindelse.close()

    db = lager.Database(sti)
    assert db.hent()[0].job == ""
    db.tilfoej(Vagt(None, date(2026, 12, 6), time(8), time(16), job="Nomeco"))
    assert db.hent()[1].job == "Nomeco"


def test_antal_vagter_for_job():
    db = lager.Database()
    db.tilfoej(Vagt(None, date(2026, 12, 5), time(8), time(16), job="Nomeco"))
    assert db.antal_vagter_for_job("nomeco") == 1
    assert db.antal_vagter_for_job("Eksamensvagt") == 0


def test_opdater_vagt():
    db = lager.Database()
    vagt_id = db.tilfoej(Vagt(None, date(2026, 11, 21), time(8), time(16)))
    rettet = Vagt(vagt_id, date(2026, 4, 21), time(9), time(17), 30, "Nomeco")
    assert db.opdater(rettet) is True
    assert db.hent_en(vagt_id) == rettet
    assert db.opdater(Vagt(999, date(2026, 4, 21), time(9), time(17))) is False
    assert db.hent_en(999) is None


def test_job_med_tillaeg_gemmes_og_hentes():
    job = Job("Lager", 150, 10, 25, time(17), time(7), 50, 30, 8)
    ind = Indstillinger((job,), 37, 4000, 12, 20749, 23598)
    lager.gem_indstillinger(ind)
    assert lager.hent_indstillinger() == ind


def test_omdoeb_job_flytter_vagter():
    db = lager.Database()
    db.tilfoej(Vagt(None, date(2026, 12, 5), time(8), time(16), job="Nomeco"))
    db.omdoeb_job("nomeco", "Nomeco lager")
    assert db.hent()[0].job == "Nomeco lager"
