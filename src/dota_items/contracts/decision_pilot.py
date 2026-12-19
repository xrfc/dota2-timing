"""Limits and independent, ordered source identities for a rehearsal. No file access."""

from dataclasses import asdict, dataclass

from .review_study import LIMITS, PATCH, partition_for
from .review_study_versions import protocol_digest, require_digest
from .transition_player import SLOTS, START, STOP

PILOT = "transition-evidence-rehearsal/1"
INVENTORY = "transition-evidence-rehearsal/2"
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
    patch: str = PATCH
    build: int = 6999
    capture_schema: str = "review-study-capture/3"
    start: int = START
    stop_exclusive: int = STOP

    def __post_init__(self):
        if (
            type(self.match) is not int
            or self.match <= 0
            or partition_for(self.match) != "development"
        ):
            raise ValueError("Expected a development match")
        if (
            self.patch != PATCH
            or type(self.build) is not int
            or self.build != 6999
            or self.capture_schema != "review-study-capture/3"
            or type(self.start) is not int
            or type(self.stop_exclusive) is not int
            or (self.start, self.stop_exclusive) != (START, STOP)
        ):
            raise ValueError("Different pilot version or observation window")
        require_digest(self.source_sha256, "Pilot source")
        require_digest(self.window_sha256, "Pilot observations")


@dataclass(frozen=True, slots=True)
class Registration:
    """Trust anchor supplied independently of the proposed roster and captures."""

    order_sha256: str
    prefix_sha256: str

    def __post_init__(self):
        require_digest(self.order_sha256, "Pre-registered order")
        require_digest(self.prefix_sha256, "Pre-registered sources")


def require_prefix(pins, *, sample_matches=None, registration=None):
    """Never infer the expected order from the input or its sorted identifiers."""
    if (
        type(registration) is not Registration
        or type(sample_matches) is not tuple
        or len(sample_matches) != LIMITS["development_matches"]
        or any(
            type(mid) is not int or mid <= 0 or partition_for(mid) != "development"
            for mid in sample_matches
        )
        or len(set(sample_matches)) != len(sample_matches)
        or protocol_digest(["pilot-order/1", sample_matches]) != registration.order_sha256
    ):
        raise ValueError("Expected the independently registered development order")
    if (
        type(pins) is not tuple
        or len(pins) != GAMES
        or any(type(p) is not WindowPin for p in pins)
        or tuple(p.match for p in pins) != sample_matches[:GAMES]
        or len({p.source_sha256 for p in pins}) != GAMES
        or len({p.window_sha256 for p in pins}) != GAMES
        or protocol_digest(["pilot-prefix/1", [asdict(p) for p in pins]])
        != registration.prefix_sha256
    ):
        raise ValueError("Expected the three distinct, pre-registered sources in order")
    return pins
