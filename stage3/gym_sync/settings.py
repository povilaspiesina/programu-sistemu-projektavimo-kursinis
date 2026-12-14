"""Kliento (tenant) nustatymai, keičiantys pagrindinio modulio elgesį tik to kliento duomenims."""

from dataclasses import dataclass

MAX_COMPLETE_TOLERANCE = 1000


@dataclass(frozen=True)
class TenantSettings:
    """complete_tolerance - kiek trūkstamų įrašų leidžiama, kad klubo aprėptis būtų `complete`."""

    complete_tolerance: int = 0

    def __post_init__(self):
        value = self.complete_tolerance
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COMPLETE_TOLERANCE:
            raise ValueError(f"complete_tolerance turi būti sveikas skaičius nuo 0 iki {MAX_COMPLETE_TOLERANCE}")
