"""Limits and independent, ordered source identities for a rehearsal. No file access."""

from dataclasses import dataclass

from .review_study import partition_for
from .review_study_versions import require_digest
from .transition_player import SLOTS, START, STOP

PILOT = "transition-evidence-rehearsal/1"
GAMES = 3
PER_GAME = len(SLOTS) * (STOP - START)
MAX_SECONDS = 3600
MAX_BYTES = 250 * 1024**2


@dataclass(frozen=True, slots=True)
class WindowPin:
    """Pin a validated source and exactly its in-scope normalized frame stream.

    Source headers include the roster, native clock and receipts. These pins
    complement, never replace, verification of the original file references.
    """

    match: int
    source_sha256: str
    window_sha256: str

    def __post_init__(self):
        if (
            type(self.match) is not int
            or self.match <= 0
            or partition_for(self.match) != "development"
        ):
            raise ValueError("Expected a development match")
        require_digest(self.source_sha256, "Pilot source")
        require_digest(self.window_sha256, "Pilot observations")


def require_prefix(pins):
    if (
        type(pins) is not tuple
        or len(pins) != GAMES
        or any(type(p) is not WindowPin for p in pins)
        or len({p.match for p in pins}) != GAMES
        or len({p.source_sha256 for p in pins}) != GAMES
    ):
        raise ValueError("Expected the three distinct, pre-registered sources in order")
    return pins
