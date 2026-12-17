"""Fælles tekster og talformater, som både CLI'et og Streamlit-siden bruger."""

from vagtlon.beregning import Vagt

UGEDAGE = ["man", "tir", "ons", "tor", "fre", "lør", "søn"]
MAANEDER = [
    "januar", "februar", "marts", "april", "maj", "juni",
    "juli", "august", "september", "oktober", "november", "december",
]  # fmt: skip

# Månedsfribeløb for 2026 fra su.dk. Brugeren kan ændre dem i opsætningen.
STANDARD_FRIBELOEB_LAVESTE = 20749.0
STANDARD_FRIBELOEB_MELLEMSTE = 23598.0

ESTIMAT_BEMAERKNING = "Tallene er et estimat. SU's endelige opgørelse bygger på din årsopgørelse."


def kr(beloeb: float) -> str:
    """1234.5 -> '1.234,50 kr.' (dansk talformat)."""
    if abs(beloeb) < 0.005:  # undgå "-0,00 kr."
        beloeb = 0.0
    return f"{beloeb:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " kr."


def tal(vaerdi: float, decimaler: int = 1) -> str:
    return f"{vaerdi:.{decimaler}f}".replace(".", ",")


def beskriv_vagt(vagt: Vagt, jobnavn: str | None = None) -> str:
    dag = f"{UGEDAGE[vagt.dato.weekday()]} {vagt.dato.day}/{vagt.dato.month}"
    tid = f"{vagt.start:%H:%M}-{vagt.slut:%H:%M}"
    pause = f" (pause {vagt.pause_minutter} min)" if vagt.pause_minutter else ""
    job = f"  {jobnavn}" if jobnavn else ""
    return f"{dag} {vagt.dato.year}  {tid}{pause}  {tal(vagt.timer)} t{job}"
