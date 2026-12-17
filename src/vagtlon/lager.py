"""Gemmer indstillinger (JSON) og vagter (SQLite) i brugerens datamappe."""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import date, time
from pathlib import Path
from typing import Any

from vagtlon.beregning import Indstillinger, Job, Vagt
from vagtlon.fejl import BrugerFejl


def datamappe() -> Path:
    """Standard er ~/.vagtlon. Kan ændres med miljøvariablen VAGTLON_HOME."""
    return Path(os.environ.get("VAGTLON_HOME", Path.home() / ".vagtlon"))


def _indstillinger_sti() -> Path:
    return datamappe() / "indstillinger.json"


def _til_json(vaerdi: object) -> str:
    """JSON kan ikke gemme klokkeslæt direkte, så de gemmes som tekst, fx "18:00"."""
    if isinstance(vaerdi, time):
        return vaerdi.isoformat("minutes")
    raise TypeError(f"Kan ikke gemme {type(vaerdi).__name__} som JSON")


def gem_indstillinger(ind: Indstillinger) -> None:
    datamappe().mkdir(parents=True, exist_ok=True)
    tekst = json.dumps(asdict(ind), indent=2, default=_til_json)
    _indstillinger_sti().write_text(tekst, encoding="utf-8")


def _job_fra_json(data: dict[str, Any]) -> Job:
    for felt in ("aften_fra", "aften_til"):
        if felt in data:
            data[felt] = time.fromisoformat(data[felt])
    return Job(**data)


def _fra_json(data: dict[str, Any]) -> Indstillinger:
    # Version 1 havde én timeløn i stedet for en liste af jobs. Den laves om til ét job.
    if "jobs" not in data:
        data["jobs"] = [
            {
                "navn": "Mit job",
                "timeloen": data.pop("timeloen"),
                "fritvalg_procent": data.pop("fritvalg_procent"),
            }
        ]
    data["jobs"] = tuple(_job_fra_json(job) for job in data["jobs"])
    return Indstillinger(**data)


def hent_indstillinger() -> Indstillinger:
    sti = _indstillinger_sti()
    if not sti.exists():
        raise BrugerFejl("Du har ikke sat vagtlon op endnu. Kør først: vagtlon opsaet")
    try:
        return _fra_json(json.loads(sti.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, TypeError, KeyError, ValueError, BrugerFejl):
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
                    pause_minutter INTEGER NOT NULL DEFAULT 0,
                    job TEXT NOT NULL DEFAULT ''
                )"""
            )
            # Databaser fra version 1 mangler kolonnen "job". Gamle vagter får '' (standardjob).
            kolonner = [raekke[1] for raekke in forbindelse.execute("PRAGMA table_info(vagter)")]
            if "job" not in kolonner:
                forbindelse.execute("ALTER TABLE vagter ADD COLUMN job TEXT NOT NULL DEFAULT ''")

    def tilfoej(self, vagt: Vagt) -> int:
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            cursor = forbindelse.execute(
                "INSERT INTO vagter (dato, start, slut, pause_minutter, job) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    vagt.dato.isoformat(),
                    vagt.start.isoformat("minutes"),
                    vagt.slut.isoformat("minutes"),
                    vagt.pause_minutter,
                    vagt.job,
                ),
            )
            return cursor.lastrowid

    def slet(self, vagt_id: int) -> bool:
        """Returnerer False, hvis der ikke fandtes en vagt med det id."""
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            cursor = forbindelse.execute("DELETE FROM vagter WHERE id = ?", (vagt_id,))
            return cursor.rowcount > 0

    def opdater(self, vagt: Vagt) -> bool:
        """Gemmer ændringer i en eksisterende vagt. Returnerer False, hvis id'et ikke findes."""
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            cursor = forbindelse.execute(
                "UPDATE vagter SET dato = ?, start = ?, slut = ?, pause_minutter = ?, job = ? "
                "WHERE id = ?",
                (
                    vagt.dato.isoformat(),
                    vagt.start.isoformat("minutes"),
                    vagt.slut.isoformat("minutes"),
                    vagt.pause_minutter,
                    vagt.job,
                    vagt.id,
                ),
            )
            return cursor.rowcount > 0

    def hent_en(self, vagt_id: int) -> Vagt | None:
        return next((v for v in self.hent() if v.id == vagt_id), None)

    def omdoeb_job(self, gammelt_navn: str, nyt_navn: str) -> None:
        """Når et job skifter navn, skal dets vagter følge med."""
        with closing(sqlite3.connect(self.sti)) as forbindelse, forbindelse:
            forbindelse.execute(
                "UPDATE vagter SET job = ? WHERE lower(job) = lower(?)", (nyt_navn, gammelt_navn)
            )

    def antal_vagter_for_job(self, navn: str) -> int:
        """Bruges til at forhindre, at man sletter et job, der stadig har vagter."""
        with closing(sqlite3.connect(self.sti)) as forbindelse:
            (antal,) = forbindelse.execute(
                "SELECT COUNT(*) FROM vagter WHERE lower(job) = lower(?)", (navn,)
            ).fetchone()
        return antal

    def hent(self, aar: int | None = None, maaned: int | None = None) -> list[Vagt]:
        """Henter alle vagter, eller kun dem i et bestemt år og evt. en bestemt måned."""
        sql = "SELECT id, dato, start, slut, pause_minutter, job FROM vagter"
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
                job=raekke[5],
            )
            for raekke in raekker
        ]
