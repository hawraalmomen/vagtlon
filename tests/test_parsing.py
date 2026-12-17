from datetime import date, time

import pytest

from vagtlon.fejl import BrugerFejl
from vagtlon.parsing import parse_dato, parse_maaned, parse_tid, parse_tidsrum

IDAG = date(2026, 12, 10)


@pytest.mark.parametrize(
    ("tekst", "forventet"),
    [("17", time(17)), ("8:30", time(8, 30)), ("8.30", time(8, 30)), ("24", time(0))],
)
def test_parse_tid(tekst, forventet):
    assert parse_tid(tekst) == forventet


@pytest.mark.parametrize("tekst", ["", "abc", "25", "17:75", "17:3"])
def test_ugyldig_tid(tekst):
    with pytest.raises(BrugerFejl):
        parse_tid(tekst)


def test_parse_tidsrum():
    assert parse_tidsrum("17-23") == (time(17), time(23))


@pytest.mark.parametrize("tekst", ["17", "17-23-1", "17-17"])
def test_ugyldigt_tidsrum(tekst):
    with pytest.raises(BrugerFejl):
        parse_tidsrum(tekst)


@pytest.mark.parametrize(
    ("tekst", "forventet"),
    [
        ("i-dag", date(2026, 12, 10)),
        ("i går", date(2026, 12, 9)),
        ("I-MORGEN", date(2026, 12, 11)),
        ("5/12", date(2026, 12, 5)),
        ("5/1/2027", date(2027, 1, 5)),
        ("2026-11-30", date(2026, 11, 30)),
    ],
)
def test_parse_dato(tekst, forventet):
    assert parse_dato(tekst, IDAG) == forventet


@pytest.mark.parametrize("tekst", ["31/2", "i overmorgen", "12-2026"])
def test_ugyldig_dato(tekst):
    with pytest.raises(BrugerFejl):
        parse_dato(tekst, IDAG)


def test_parse_maaned():
    assert parse_maaned("2026-11", IDAG) == (2026, 11)
    assert parse_maaned("3", IDAG) == (2026, 3)


@pytest.mark.parametrize("tekst", ["13", "abc", "2026-x"])
def test_ugyldig_maaned(tekst):
    with pytest.raises(BrugerFejl):
        parse_maaned(tekst, IDAG)
