from datetime import date

import pytest

from vagtlon.cli import main
from vagtlon.visning import kr


@pytest.fixture(autouse=True)
def tom_datamappe(tmp_path, monkeypatch):
    monkeypatch.setenv("VAGTLON_HOME", str(tmp_path))


def opsaet(monkeypatch):
    # Svar på spørgsmålene i rækkefølge; tomt svar = standardværdi.
    svar = iter(["Nomeco", "146,90", "10", "37", "4000", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(svar))
    assert main(["opsaet"]) == 0


def test_kr_formatering():
    assert kr(1234.5) == "1.234,50 kr."


def test_kraever_opsaetning(capsys):
    assert main(["status"]) == 1
    assert "vagtlon opsaet" in capsys.readouterr().err


def test_hele_forloebet(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["vagt", "8-18", "i-dag"]) == 0
    assert "1.615,90 kr." in capsys.readouterr().out

    assert main(["liste"]) == 0
    assert "10,0 t" in capsys.readouterr().out

    assert main([]) == 0  # uden kommando vises status
    ud = capsys.readouterr().out
    assert "Indtil videre i" in ud
    assert "Forventet udbetalt" in ud
    assert "timer hos Nomeco" in ud

    assert main(["slet", "1"]) == 0
    assert main(["slet", "1"]) == 1


def test_opsaet_spoerger_igen_ved_forkert_tal(monkeypatch, capsys):
    svar = iter(["", "abc", "146,90", "10", "37", "4000", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda _: next(svar))
    assert main(["opsaet"]) == 0
    assert "Skriv et tal" in capsys.readouterr().out


def test_forkert_input_giver_dansk_fejl_ikke_crash(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["vagt", "17.23"]) == 1
    assert "Kunne ikke forstå" in capsys.readouterr().err


def test_tom_maaned(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["liste", f"{date.today().year}-01"]) == 0
    assert "Ingen vagter" in capsys.readouterr().out


def test_flere_jobs(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["job", "tilfoej", "Eksamensvagt", "160,00"]) == 0
    assert main(["job", "tilfoej", "eksamensvagt", "150"]) == 1  # findes allerede

    assert main(["vagt", "8-12", "--job", "eksamensvagt"]) == 0
    assert "640,00 kr." in capsys.readouterr().out  # 4 timer * 160 kr.

    assert main(["vagt", "8-12", "--job", "Netto"]) == 1
    assert "Dine jobs: Nomeco, Eksamensvagt" in capsys.readouterr().err

    assert main(["liste"]) == 0
    assert "Eksamensvagt" in capsys.readouterr().out

    assert main(["job", "slet", "Eksamensvagt"]) == 1  # har stadig en vagt
    assert main(["slet", "1"]) == 0
    assert main(["job", "slet", "Eksamensvagt"]) == 0
    assert main(["job", "slet", "Nomeco"]) == 1  # standardjobbet kan ikke slettes


def test_opsaet_beholder_andre_jobs(monkeypatch):
    opsaet(monkeypatch)
    assert main(["job", "tilfoej", "Eksamensvagt", "160"]) == 0
    opsaet(monkeypatch)
    assert main(["job"]) == 0


def test_ret_vagt(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["vagt", "8-16", "21/11"]) == 0
    capsys.readouterr()

    assert main(["ret", "1", "--dato", "21/4", "--tid", "17-23", "--pause", "30"]) == 0
    ud = capsys.readouterr().out
    assert "21/11" in ud  # før
    assert "21/4" in ud and "17:00-23:00" in ud  # nu

    assert main(["ret", "1"]) == 1  # intet at rette
    assert main(["ret", "99", "--dato", "21/4"]) == 1  # findes ikke
    assert main(["ret", "1", "--pause", "999"]) == 1  # pause længere end vagten
    assert "Pausen" in capsys.readouterr().err


def test_job_med_tillaeg_og_ret_job(monkeypatch, capsys):
    opsaet(monkeypatch)
    assert main(["job", "tilfoej", "Lager", "100", "--aften", "20", "--aften-fra", "18"]) == 0
    capsys.readouterr()
    assert main(["vagt", "16-20", "7/12", "--job", "lager"]) == 0
    assert "heraf tillæg 40,00 kr." in capsys.readouterr().out  # 2 aftentimer * 20

    assert main(["job", "ret", "Lager", "--nyt-navn", "Nomeco lager", "--helligdag", "50"]) == 0
    assert "helligdag 50,00 kr./t" in capsys.readouterr().out
    assert main(["liste", f"{date.today().year}-12"]) == 0
    assert "Nomeco lager" in capsys.readouterr().out  # vagten fulgte med

    assert main(["job", "ret", "Nomeco lager"]) == 1  # intet at rette
    assert main(["job", "ret", "Nomeco lager", "--nyt-navn", "nomeco"]) == 1  # navnet findes
    assert main(["job", "ret", "Nomeco lager", "--aften-fra", "25"]) == 1  # ugyldigt klokkeslæt
