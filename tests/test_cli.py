from datetime import date

import pytest

from vagtlon.cli import main
from vagtlon.visning import kr


@pytest.fixture(autouse=True)
def tom_datamappe(tmp_path, monkeypatch):
    monkeypatch.setenv("VAGTLON_HOME", str(tmp_path))


def opsaet(monkeypatch):
    # Svar på spørgsmålene i rækkefølge; tomt svar = standardværdi.
    svar = iter(["146,90", "10", "37", "4000", "", "", "", ""])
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
    assert "Udbetalt" in ud
    assert "timer mere" in ud

    assert main(["slet", "1"]) == 0
    assert main(["slet", "1"]) == 1


def test_opsaet_spoerger_igen_ved_forkert_tal(monkeypatch, capsys):
    svar = iter(["abc", "146,90", "10", "37", "4000", "", "", "", ""])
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
