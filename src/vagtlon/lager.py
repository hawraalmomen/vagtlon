"""Gemmer indstillinger (JSON) og vagter (SQLite) i brugerens datamappe."""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date, time
from pathlib import Path

from vagtlon.beregning import Indstillinger, Vagt
from vagtlon.fejl import BrugerFejl


def datamappe() -> Path:
    """Standard er ~/.vagtlon. Kan ændres med miljøvariablen VAGTLON_HOME."""
    return Path(os.environ.get("VAGTLON_HOME", Path.home() / ".vagtlon"))


def _indstillinger_sti() -> Path:
    return datamappe() / "indstillinger.json"


def gem_indstillinger(ind: Indstillinger) -> None:
    datamappe().mkdir(parents=True, exist_ok=True)
    _indstillinger_sti().write_text(json.dumps(asdict(ind), indent=2), encoding="utf-8")


def hent_indstillinger() -> Indstillinger:
    sti = _indstillinger_sti()
    if not sti.exists():
        raise BrugerFejl("Du har ikke sat vagtlon op endnu. Kør først: vagtlon opsaet")
    try:
        return Indstillinger(**json.loads(sti.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, TypeError):
        raise BrugerFejl(f"Indstillingerne i {sti} er ugyldige. Kør: vagtlon opsaet") from None


class Database:
    def __init__(self, sti: Path | None = None) -> None:
        self.sti = sti or datamappe() / "vagter.db"
        self.sti.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            forbindelse.execute(
                """CREATE TABLE IF NOT EXISTS vagter (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dato TEXT NOT NULL,
                    start TEXT NOT NULL,
                    slut TEXT NOT NULL,
                    pause_minutter INTEGER NOT NULL DEFAULT 0
                )"""
            )

    def tilfoej(self, vagt: Vagt) -> int:
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            cursor = forbindelse.execute(
                "INSERT INTO vagter (dato, start, slut, pause_minutter) VALUES (?, ?, ?, ?)",
                (
                    vagt.dato.isoformat(),
                    vagt.start.isoformat("minutes"),
                    vagt.slut.isoformat("minutes"),
                    vagt.pause_minutter,
                ),
            )
            return cursor.lastrowid

    def slet(self, vagt_id: int) -> bool:
        """Returnerer False, hvis der ikke fandtes en vagt med det id."""
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            cursor = forbindelse.execute("DELETE FROM vagter WHERE id = ?", (vagt_id,))
            return cursor.rowcount > 0

    def hent(self, aar: int | None = None, maaned: int | None = None) -> list[Vagt]:
        """Henter alle vagter, eller kun dem i et bestemt år og evt. en bestemt måned."""
        sql = "SELECT id, dato, start, slut, pause_minutter FROM vagter"
        parametre: tuple[str, ...] = ()
        if aar is not None:
            prefix = f"{aar:04d}-{maaned:02d}-" if maaned is not None else f"{aar:04d}-"
            sql += " WHERE dato LIKE ?"
            parametre = (prefix + "%",)
        sql += " ORDER BY dato, start"

        with closing(sqlite3.connect(self.sti)) as forbindelse:
            raekker = forbindelse.execute(sql, parametre).fetchall()
        return [
            Vagt(
                id=raekke[0],
                dato=date.fromisoformat(raekke[1]),
                start=time.fromisoformat(raekke[2]),
                slut=time.fromisoformat(raekke[3]),
                pause_minutter=raekke[4],
            )
            for raekke in raekker
        ]
