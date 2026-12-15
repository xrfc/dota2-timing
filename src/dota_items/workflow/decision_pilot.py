"""Rehearse a bounded, anonymous pilot. The command has no real study reader."""

from hashlib import sha256
from json import loads
from time import monotonic

from dota_items.contracts.decision_pilot import (
    GAMES,
    INVENTORY,
    MAX_BYTES,
    MAX_SECONDS,
    PER_GAME,
    PILOT,
    Registration,
    WindowPin,
    require_prefix,
)
from dota_items.contracts.transition_player import SLOTS, START, STOP
from dota_items.data.decision_pilot import measure, summarize, summarize_evidence
from dota_items.data.review_study_projection import CAPTURE_SCHEMA
from dota_items.storage import digest, json_bytes

from .decision_pilot_fixture import SAMPLE_MATCHES, rehearsal_source
from .transition_coverage import aligned_frames, transition_clock
from .transition_player import bound_players

# Independent fixture pins, never real identifiers. No discovery or fallback.
REGISTRATION = Registration(
    "817cfdeeb985535e1772c17b3640c3628e3d43d1be1dcb2ebff0a11b4bddca63",
    "e3c2e09eba7a130bf1ffd3542e1bacfe03100bd5f6aa53e31a5cf61d790b4973",
)
REHEARSAL = (
    WindowPin(
        100,
        "2ac7209172be1303d1c1fa9c4a917a532d4050ebf4e7fd7adc95eb25e7539d22",
        "f1759e9e3d622d187111f0834c1ebb9bcf4b6bd149f1658a7a1450c2ea077ab0",
    ),
    WindowPin(
        101,
        "80e1cc0ea3675c875066069891b270e31af2df8f13abbf92f44b4ebf5dbc6215",
        "2c5e7931fe08e6d55f358779904c97109b0ee3270b17f876833896dfc8253384",
    ),
    WindowPin(
        102,
        "21404d0bdb30cfdf5cac8a00e6513dcb54cfc41567a78c6be7481cb7f5336767",
        "f6dbf9457ef1604c1881d9a24962d89033cee6ef4abb47d06dcba1f5a47c4c03",
    ),
)


def _measure(pin, inputs, check):
    capture, manifest, registry, frames = inputs
    if (
        type(pin) is not WindowPin
        or capture.get("schema") != CAPTURE_SCHEMA
        or capture["schema"] != pin.capture_schema
        or manifest.get("patch") != pin.patch
        or manifest.get("build") != pin.build
        or type(manifest.get("match_id")) is not int
        or pin.match != manifest["match_id"]
        or digest([capture, manifest, registry]) != pin.source_sha256
    ):
        raise ValueError("Unexpected source or source order")
    players = bound_players(capture, manifest, registry, SLOTS)
    clock = transition_clock(capture, manifest, verify_events=True)

    def verified():
        hashed = sha256()
        for frame in aligned_frames(frames, clock, stop_exclusive=STOP):
            check()
            if frame["t"] >= START:
                hashed.update(json_bytes(frame))
                yield frame
        if hashed.hexdigest() != pin.window_sha256:
            raise ValueError("Different in-scope pilot observations")
        if digest([capture, manifest, registry]) != pin.source_sha256:
            raise ValueError("Changed pilot source during frame iteration")

    def events():
        # Read from the authenticated header after the frame iterator has
        # finished. Do not retain another alias to an earlier event list.
        yield from capture["events"]

    return measure(
        players,
        verified(),
        events(),
        capture["parser_evidence"]["post_game_tick"],
        check=check,
    )


def _legacy_report(games, mode, details):
    summary = summarize(games, details=details)
    if details:
        summary["verified"] = dict(
            ordered_roster_size=len(SAMPLE_MATCHES) if games else 0,
            pinned_sources=len(games),
            validated_clocks=len(games),
            window_digests=len(games),
            bound_observers=len(games) * len(SLOTS),
        )
    return dict(
        schema=INVENTORY if details else PILOT,
        mode=mode,
        real_matches=0,
        real_fits=0,
        role_inference=False,
        source="invented-capture/3",
        patch="7.42a",
        build=6999,
        start=START,
        stop_exclusive=STOP,
        event_time_basis="reception_tick",
        design=dict(
            games=GAMES,
            slots_per_game=len(SLOTS),
            scheduled=PER_GAME * GAMES,
            workers=1,
            max_elapsed_seconds=MAX_SECONDS,
            max_output_bytes=MAX_BYTES,
        ),
        **summary,
    )


def _batch(*, empty, details, evidence):
    """The only permitted readers are no reader and the fixed in-memory fixture."""
    if type(empty) is not bool or type(details) is not bool:
        raise ValueError("Choose empty or synthetic rehearsal")
    mode = "empty" if empty else "synthetic"

    def check():
        nonlocal previous
        now = monotonic()
        if not previous <= now < start + MAX_SECONDS:
            raise TimeoutError("Pilot time limit reached")
        previous = now

    stage = "timer"
    try:
        start = previous = monotonic()
        stage = "registration"
        games = []
        if not empty:
            for pin in require_prefix(
                REHEARSAL, sample_matches=SAMPLE_MATCHES, registration=REGISTRATION
            ):
                check()
                stage = "fixture"
                inputs = rehearsal_source(pin.match)
                stage = "source verification and measurement"
                games.append(_measure(pin, inputs, check))
                del inputs
                check()
        stage = "aggregation"
        payload = (
            dict(mode=mode, **summarize_evidence(games))
            if evidence
            else _legacy_report(games, mode, details)
        )
        # Stage a single immutable document in memory. No files, progress
        # events, exception payloads or intermediate match reports are output.
        stage = "publication"
        report = json_bytes(payload)
        if len(report) > MAX_BYTES:
            stage = "output limit"
            raise ValueError
        if type(report) is not bytes or sha256(report).hexdigest() != digest(payload):
            raise ValueError("Incomplete rehearsal buffer")
        check()
        return report
    except TimeoutError:
        failure = TimeoutError("Pilot time limit reached")
    except KeyboardInterrupt:
        failure = KeyboardInterrupt("Pilot interrupted")
    except SystemExit:
        failure = SystemExit("Pilot interrupted")
    except Exception:
        failure = ValueError(f"Pilot stopped at {stage}")
    # Leave the except block before raising, discarding even the implicit
    # exception context. A third-party diagnostic could carry source details.
    raise failure


def rehearsal(*, empty=False, details=False):
    """Return the fixed /1 or /2 report as an entire document."""
    return _batch(empty=empty, details=details, evidence=False)


def rehearsal_evidence(*, empty=False):
    """Expose verified anonymous counts only, including distinct receipt rows."""
    return loads(_batch(empty=empty, details=True, evidence=True))
