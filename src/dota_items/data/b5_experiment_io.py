"""Read pinned B5 development evidence without executing historical producers.

Inspection reads metadata only. Replay and income payloads are opened one match at
a time after the entire population has passed identity and holdout checks.
"""

import gzip
import hashlib
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from dota_items.contracts.b5_experiment import ACTIONS, fold_for
from dota_items.data.awareness_split import is_holdout
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import digest, file_hash

MATCH_COUNT = 1169
CASE_COUNT = 15005
POPULATION_SHA = "4909b7905e5d5568831f96ca5cff385302fd28cd9a9228fde2c31c9746a80d42"
REF_NAMES = {
    "source_rows",
    "source_summary",
    "routes",
    "route_summary",
    "legacy_manifest",
    "income_plan",
    "income_manifest",
    "income_provenance",
    "income_closure",
    "closure_provenance",
}
PRODUCERS = {
    "scripts/collect_b5_farm_income.py",
    "src/dota_items/sources/gem_farm_income.py",
    "src/dota_items/sources/gem_capture.py",
    "src/dota_items/sources/gem_capture_v3.py",
    "src/dota_items/sources/gem_replay.py",
    "src/dota_items/data/awareness_split.py",
    "src/dota_items/data/source_io.py",
    "src/dota_items/storage.py",
}
COMPAT_SHA = "3f6e9ee2c222869adce45c6dfef757e719c9576bfdde82927e76d6868c47403d"
MAX_COMPRESSED = 128 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024
KINDS = ("creep", "neutral")


def _hash(value):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("invalid evidence SHA-256")
    return value


def _path(root, name):
    if type(name) is not str or not name:
        raise ValueError("missing evidence path")
    # Historical source directories include registered symlinks. Keep the original
    # path so publication rechecks its current target, as well as the pinned bytes.
    path = (root / name).absolute()
    if not path.is_file():
        raise ValueError(f"missing evidence: {name}")
    return path


def _key(row):
    return row["match"], row["hero"], row["t"]


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


@dataclass
class SourceContext:
    root: Path
    source_rows: list = field(default_factory=list)
    route_rows: list = field(default_factory=list)
    matches: dict = field(default_factory=dict)
    payload_refs: dict = field(default_factory=dict)
    binding: dict = field(default_factory=dict)
    inventory: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)

    def read(self, path, sha):
        path = _path(self.root, str(path))
        sha = _hash(sha)
        previous = self.inventory.get(str(path))
        if previous is not None and previous != sha:
            raise ValueError("conflicting source fingerprints")
        raw = read_source_bytes(path, max_bytes=MAX_COMPRESSED)
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"source fingerprint mismatch: {path.name}")
        self.inventory[str(path)] = sha
        return raw

    def verify(self):
        """Recheck consumed metadata, implementation and payloads before publication."""
        for name, sha in self.inventory.items():
            path = _path(self.root, name)
            if file_hash(path) != sha:
                raise ValueError(f"consumed source drift: {path.name}")


def _read_ref(context, ref, *, lines=False):
    if type(ref) is not dict or set(ref) != {"path", "sha256"}:
        raise ValueError("expected explicit path and SHA-256")
    raw = context.read(ref["path"], ref["sha256"])
    return (
        [parse_source_json(line) for line in raw.splitlines()] if lines else parse_source_json(raw)
    )


def _index(rows):
    result = {}
    for row in rows:
        mid, hero, t = key = _key(row)
        if (
            not _integer(mid, 1)
            or is_holdout(mid)
            or type(hero) is not str
            or not hero
            or not _integer(t)
            or type(row.get("fold")) is not int
            or row["fold"] != fold_for(mid)
            or key in result
        ):
            raise ValueError("duplicate, holdout, invalid identity or wrong fold")
        result[key] = row
    return result


def _plan(plan):
    if plan.get("schema") != "b5-farm-plan/1":
        raise ValueError("unsupported farm plan")
    matches = {}
    cases = []
    for match in plan["matches"]:
        mid = match["match"]
        if not _integer(mid, 1) or is_holdout(mid) or mid in matches:
            raise ValueError("duplicate or holdout match in plan")
        if match["patch"] != 60 or not _integer(match["duration"], 1):
            raise ValueError("plan patch or duration mismatch")
        for row in match["cases"]:
            if row["match"] != mid or row["action"] not in (*ACTIONS, "unknown"):
                raise ValueError("plan case identity or action mismatch")
        matches[mid] = match
        cases.extend(match["cases"])
    _index(cases)
    if len(matches) != MATCH_COUNT or len(cases) != CASE_COUNT:
        raise ValueError("incomplete frozen development population")
    if digest(sorted(cases, key=_key)) != POPULATION_SHA:
        raise ValueError("plan changed frozen identities, actions or folds")
    return matches, cases


def inspect_sources(registry, *, root):
    """Inspect all metadata before opening any income/state/normalized payload.

    The closure is a pinned historical reference, not a re-execution of its raw
    replay audit. Actual income values are independently recomputed on read_match.
    """
    if (
        registry.get("schema") != "b5-farm-risk-sources/1"
        or set(registry.get("refs", {})) != REF_NAMES
        or set(registry.get("directories", {})) != {"data_root", "income_batch"}
    ):
        raise ValueError("unregistered B5 source registry")
    context = SourceContext(Path(root).resolve())
    refs = registry["refs"]
    plan = _read_ref(context, refs["income_plan"])
    context.matches, cases = _plan(plan)  # All holdout checks precede payload access.
    context.source_rows = _read_ref(context, refs["source_rows"], lines=True)
    context.route_rows = _read_ref(context, refs["routes"])
    source, routes, planned = map(_index, (context.source_rows, context.route_rows, cases))
    if source.keys() != routes.keys() or source.keys() != planned.keys():
        raise ValueError("source, route and plan populations differ")
    if any(routes[k]["action"] != planned[k]["action"] for k in planned):
        raise ValueError("route actions differ from frozen plan")
    if (plan["rows_sha256"], plan["routes_sha256"]) != (
        refs["source_rows"]["sha256"],
        refs["routes"]["sha256"],
    ):
        raise ValueError("plan is bound to different source rows or routes")
    legacy = _read_ref(context, refs["legacy_manifest"])
    route_summary = _read_ref(context, refs["route_summary"])
    bound = context.binding = _read_ref(context, refs["income_manifest"])
    provenance = _read_ref(context, refs["income_provenance"])
    closure = _read_ref(context, refs["income_closure"])
    closure_provenance = _read_ref(context, refs["closure_provenance"])
    producers = bound.get("implementation_sha256", {})
    if (
        bound.get("schema") != "b5-farm-run/1"
        or bound["plan_sha256"] != digest(plan)
        or set(producers) != PRODUCERS
        or provenance["producer_sha256"] != producers
        or provenance["manifest_sha256"] != refs["income_manifest"]["sha256"]
        or provenance["plan_sha256"] != refs["income_plan"]["sha256"]
        or provenance["pending_matches"]
        or set(provenance["completed_matches"]) != set(context.matches)
    ):
        raise ValueError("income plan, producer or completed census mismatch")
    for name, sha in producers.items():
        context.read(name, sha)
    # The recorded audit implementation is evidence, never imported or executed.
    for name, sha in provenance["audit_implementation_sha256"].items():
        context.read(name, sha)
    if closure.get("schema") != "b5-farm-income-independent-closure/1":
        raise ValueError("unregistered historical accounting evidence")
    if (
        closure.get("matches_complete") != MATCH_COUNT
        or closure.get("opportunities_complete") != CASE_COUNT
    ):
        raise ValueError("accounting evidence population mismatch")
    context.read(closure_provenance["script_source_path"], closure_provenance["script_sha256"])
    source_summary = _read_ref(context, refs["source_summary"])
    if (
        source_summary.get("rows_sha256") != refs["source_rows"]["sha256"]
        or route_summary.get("rows_sha256") != refs["source_rows"]["sha256"]
        or source_summary.get("lane_manifest_sha256") != refs["legacy_manifest"]["sha256"]
    ):
        raise ValueError("legacy feature population differs from route source")
    states = {row["match"]: row["sha256"] for row in route_summary["state_sources"]}
    if len(states) != len(route_summary["state_sources"]) or set(states) != set(context.matches):
        raise ValueError("route state population mismatch")
    data_root = context.root / registry["directories"]["data_root"]
    batch_root = context.root / registry["directories"]["income_batch"]
    names = {f"{mid}.json" for mid in context.matches}
    if set(provenance["records_sha256"]) != names:
        raise ValueError("income record census mismatch")
    if {p.name for p in batch_root.glob("*.json")} != names | {"manifest.json"}:
        raise ValueError("missing or extra income payload")
    context.read(batch_root / "manifest.json", refs["income_manifest"]["sha256"])
    total_bytes = 0
    for mid, match in context.matches.items():
        pinned = legacy["inputs_sha256"][str(mid)]
        meta_name, receipt_name = f"meta/{mid}.json", f"receipts/{mid}.json"
        if (pinned[meta_name], pinned[receipt_name]) != (
            match["meta_sha256"],
            match["receipt_sha256"],
        ):
            raise ValueError(f"{mid}: historical metadata references contradict plan")
        meta = parse_source_json(context.read(data_root / meta_name, match["meta_sha256"]))
        receipt = parse_source_json(context.read(data_root / receipt_name, match["receipt_sha256"]))
        if (meta.get("match_id"), meta.get("duration"), meta.get("patch")) != (
            mid,
            match["duration"],
            60,
        ):
            raise ValueError(f"{mid}: metadata contradicts registered population")
        if receipt.get("match_id") != mid or receipt.get("demo_sha256") != match["demo_sha256"]:
            raise ValueError(f"{mid}: receipt contradicts plan")
        state_name, normalized_name = f"state-v3/{mid}.jsonl.gz", f"parsed/{mid}.normalized.json.gz"
        if states[mid] != pinned[state_name]:
            raise ValueError(f"{mid}: state provenance disagrees")
        payloads = {
            "state": (data_root / state_name, pinned[state_name]),
            "normalized": (data_root / normalized_name, pinned[normalized_name]),
            "income": (batch_root / f"{mid}.json", provenance["records_sha256"][f"{mid}.json"]),
        }
        for path, sha in payloads.values():
            _hash(sha)
            path = _path(context.root, str(path))
            total_bytes += path.stat().st_size
        income_path, income_sha = payloads["income"]
        relative = income_path.relative_to(context.root).as_posix()
        if closure_provenance["inputs_sha256"].get(relative) != income_sha:
            raise ValueError(f"{mid}: closure references different income bytes")
        context.payload_refs[mid] = payloads
    context.summary = {
        "matches": len(context.matches),
        "opportunities": len(source),
        "payload_bytes": total_bytes,
        "payloads_opened": 0,
        "closure_reference_only": True,
        "closure_reexecuted": False,
        "raw_replays_read": 0,
        "exact_patch_reverified": False,
    }
    return context


def _capture(capture, match):
    if (
        capture.get("match_id") != match["match"]
        or capture.get("schema") != "gem-farm-income/2"
        or capture.get("compat_manifest_sha256") != COMPAT_SHA
        or capture.get("sampling") != "first_tick_start_before_entity_updates"
        or capture.get("ownership") != "player_resource_selected_hero_and_team_slot"
        or capture.get("window_convention") != "integer game seconds [t,t+seconds)"
    ):
        raise ValueError("capture identity or semantics mismatch")
    recipients = capture["recipients"]
    slots, resources = set(), set()
    for identity in recipients.values():
        team, slot, resource = (identity[k] for k in ("team", "slot", "resource_index"))
        if (
            type(team) is not int
            or team not in (2, 3)
            or not _integer(slot)
            or slot > 4
            or not _integer(resource)
            or resource >= 30
        ):
            raise ValueError("invalid recipient identity")
        slots.add((team, slot))
        resources.add(resource)
    if len(recipients) != 10 or len(slots) != 10 or len(resources) != 10:
        raise ValueError("ambiguous capture recipients")
    needed = {(r["hero"], r["t"] + n) for r in match["cases"] for n in (0, 20, 30)}
    bounds = {(b["hero"], b["t"]): b for b in capture["boundaries"]}
    if (
        len(bounds) != len(capture["boundaries"])
        or set(bounds) != needed
        or any(h not in recipients for h, _ in needed)
    ):
        raise ValueError("capture endpoint population differs")
    for b in bounds.values():
        if b["status"] not in ("observed", "missing_endpoint") or not _integer(b["t"]):
            raise ValueError("invalid capture endpoint")
        if any(b[k] is not None and not _integer(b[k]) for k in KINDS):
            raise ValueError("invalid cumulative income")
        if b["status"] == "missing_endpoint":
            if any(b[k] is not None for k in (*KINDS, "tick", "net_tick")):
                raise ValueError("missing endpoint contains values")
        elif not all(_integer(b[k]) for k in ("tick", "net_tick")):
            raise ValueError("observed endpoint missing tick identity")
    for event in capture["events"]:
        if (
            event["hero"] not in recipients
            or event["kind"] not in KINDS
            or not _integer(event["value"])
            or not _integer(event["tick"])
            or type(event["t"]) is not int
        ):
            raise ValueError("invalid income event")
    counts = capture["gold_event_counts"]
    if any(not _integer(v) for v in counts.values()) or any(
        counts.get(reason, 0) != sum(e["kind"] == kind for e in capture["events"])
        for reason, kind in (("13", "creep"), ("14", "neutral"))
    ):
        raise ValueError("income event census mismatch")
    return bounds


def _income(record, match, bound):
    if record.get("payload_sha256") != digest(
        {k: v for k, v in record.items() if k != "payload_sha256"}
    ):
        raise ValueError("income payload digest mismatch")
    if record["binding"] != bound or record["source"] != match:
        raise ValueError("income source or producer mismatch")
    capture = record["capture"]
    bounds = _capture(capture, match)
    events = defaultdict(list)
    for event in capture["events"]:
        events[event["hero"], event["kind"]].append((event["t"], event["value"]))
    expected = []
    for case in match["cases"]:
        hero, t = case["hero"], case["t"]
        windows = {}
        for n in (30, 20):
            start, end = bounds.get((hero, t)), bounds.get((hero, t + n))
            status = "complete"
            if t + n > match["duration"]:
                status = "truncated"
            elif (
                not start
                or not end
                or start["status"] == "missing_endpoint"
                or end["status"] == "missing_endpoint"
            ):
                status = "missing_endpoint"
            amounts = {}
            for kind in KINDS:
                counter = None
                if (
                    status == "complete"
                    and start.get(kind) is not None
                    and end.get(kind) is not None
                ):
                    counter = end[kind] - start[kind]
                    if counter < 0:
                        raise ValueError("decreasing cumulative income")
                logged = (
                    sum(v for s, v in events[hero, kind] if t <= s < t + n)
                    if t + n <= match["duration"]
                    else None
                )
                amounts[kind] = {
                    "counter": counter,
                    "event": logged,
                    "difference": None if counter is None else counter - logged,
                }
            if status == "complete" and any(a["counter"] is None for a in amounts.values()):
                status = "missing_counter"
            windows[str(n)] = {"status": status, **amounts}
        expected.append({**case, "windows": windows})
    if record["rows"] != expected:
        raise ValueError("income rows differ from captured endpoints and events")
    return record["rows"]


def _normalized(raw, match, heroes):
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        expanded = stream.read(MAX_EXPANDED + 1)
    if len(expanded) > MAX_EXPANDED:
        raise ValueError("normalized payload exceeds expansion limit")
    value = parse_source_json(expanded)
    # gem-adapter/3.1 canonicalize_match deliberately emits patch=None. The
    # historical metadata supplies its patch code; a present value may not
    # contradict it. This does not establish an exact semantic patch version.
    if (
        value.get("schema_version") != "gem-adapter/3.1"
        or not _integer(value.get("match_id"), 1)
        or not _integer(value.get("duration"), 1)
        or (value["match_id"], value["duration"]) != (match["match"], match["duration"])
        or "patch" not in value
        or value["patch"] is not None
        and (type(value["patch"]) is not int or value["patch"] != match["patch"])
    ):
        raise ValueError("normalized schema, identity, duration or patch contradicts plan")
    context = value.get("context", {})
    if context.get("schema_version") != "coach-context/1":
        raise ValueError("unregistered normalized context schema")
    channels = context.get("channels", {})
    if not isinstance(channels.get("combat_log"), list):
        raise ValueError("normalized combat log is absent")
    deaths = {hero: [] for hero in heroes}
    for event in channels["combat_log"]:
        payload = event["payload"]
        hero = payload.get("target_name")
        if payload.get("log_type") != "DEATH" or hero not in heroes:
            continue
        if payload.get("target_is_illusion") is True:
            continue
        if (
            payload.get("target_is_illusion") is not False
            or payload.get("target_is_hero") is not True
        ):
            raise ValueError("death event has ambiguous hero identity")
        if type(event.get("time")) is not int:
            raise ValueError("death event is not in the registered integer-second convention")
        deaths[hero].append(event["time"])
    return {hero: sorted(seconds) for hero, seconds in deaths.items()}


def _states(raw, match):
    wanted = defaultdict(set)
    for case in match["cases"]:
        wanted[case["hero"]].update(range(case["t"], case["t"] + 31))
    lives = {hero: {} for hero in wanted}
    identities = {}
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        header_line = stream.readline(MAX_EXPANDED + 1)
        if len(header_line) > MAX_EXPANDED:
            raise ValueError("state header exceeds expansion limit")
        header = parse_source_json(header_line)
        if (
            header.get("schema") != "gem-state-capture/3"
            or header.get("match_id") != match["match"]
            or header.get("coordinates") != "cell space (cell*128+vec), map centre 16384"
        ):
            raise ValueError("state header identity or coordinates mismatch")
        last, count, total = None, 0, 0
        for line in iter(lambda: stream.readline(MAX_EXPANDED + 1), b""):
            total += len(line)
            if total > MAX_EXPANDED:
                raise ValueError("state payload exceeds expansion limit")
            frame = parse_source_json(line)
            second = frame["t"]
            if type(second) is not int or last is not None and second <= last:
                raise ValueError("state seconds are not strictly increasing")
            last, count = second, count + 1
            for hero, needed in wanted.items():
                if second not in needed:
                    continue
                found = [h for h in frame["heroes"] if h.get("hero") == hero]
                if len(found) > 1:
                    raise ValueError("duplicate hero in state frame")
                if not found:
                    lives[hero][second] = None
                    continue
                own = found[0]
                identity = own.get("player_id"), own.get("team")
                if identity[0] is None or identity[1] not in (2, 3):
                    lives[hero][second] = None
                    continue
                if hero in identities and identities[hero] != identity:
                    raise ValueError("hero ownership changed within requested windows")
                identities[hero] = identity
                state = own.get("life_state")
                lives[hero][second] = state if type(state) is int and state in (0, 1, 2) else None
        if header.get("seconds") != count:
            raise ValueError("state frame census differs from header")
    return lives


def read_match(context, mid):
    """Verify one registered match and return detached income/death/life observations."""
    if type(mid) is not int or mid not in context.matches or is_holdout(mid):
        raise ValueError("match was not admitted by complete preflight")
    match = context.matches[mid]
    refs = context.payload_refs[mid]
    record = parse_source_json(context.read(*refs["income"]))
    income = _income(record, match, context.binding)
    heroes = {case["hero"] for case in match["cases"]}
    deaths = _normalized(context.read(*refs["normalized"]), match, heroes)
    lives = _states(context.read(*refs["state"]), match)
    context.summary["payloads_opened"] += 3
    return income, deaths, lives
