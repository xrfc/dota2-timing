"""Build and verify a local, blind laning replay book for the frozen development cohort."""

import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from dota_items.data.lane_trade_waves import build_lane_trade_waves
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow.lane_trade_sources import load_development_sources, read_opening
from dota_items.workflow.review_player_map_terrain import build_terrain

ROOT = Path(__file__).resolve().parents[3]
UI = Path(__file__).with_name("lane_trade_ui")
REGISTRY = ROOT / "knowledge/hero-capabilities/versions/7.42a/hero-registry.json"
ASSETS = ("index.html", "lane.css", "lane.js")
SHARED = {*ASSETS, "catalog.json", "terrain.json", "terrain.png"}
SCHEMA = "lane-trade-book/1"
# Sorted match IDs in the bound development receipt, encoded with encode().
COHORT_SHA256 = "6e28ae7e6b24b1c52282a211138c91cc4986c86376f685a8081e9b6f3c998178"


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return parse_source_json(read_source_bytes(path))


def _match(binding):
    frames, events, roster, provenance = read_opening(binding)
    pairs = build_lane_trade_waves(frames, roster, events)
    return binding["match_id"], pairs, provenance


def _intro_candidate(decision):
    heroes = decision["frames"][-1]["heroes"]
    partner = next(h for h in heroes if h["id"] == decision["partner"])
    return (
        sum(
            h["team"] != decision["team"]
            and hypot(h["x"] - partner["x"], h["y"] - partner["y"]) < 1200
            for h in heroes
        )
        >= 2
    )


def _entry(mid, decision):
    t, side = decision["t"], decision["team"]
    return dict(id=f"{mid}-{side}-{t}", match=mid, side=side, t=t, hero=decision["actor"])


def _check_case(entry, case, reveal):
    if (
        entry != _entry(entry["match"], case)
        or case["id"] != entry["id"]
        or reveal["id"] != entry["id"]
        or not 0 <= case["t"] < 600
        or case["frames"][-1]["t"] != case["t"]
        or not case["t"] == reveal["start"] < reveal["end"] <= 600
    ):
        raise ValueError("地图、决策时间与揭示内容未对齐")
    previous = -1
    for frame in case["frames"]:
        if not previous < frame["t"] <= case["t"]:
            raise ValueError("决策图含有时间越界的记录")
        previous = frame["t"]
        for enemy in frame["enemies"]:
            last = enemy["last"]
            if last is not None and not 0 <= last["t"] <= frame["t"]:
                raise ValueError("最后露头时间超出当时已知范围")
        shown = {h["id"] for h in frame["heroes"] if h["team"] != case["team"]}
        visible = {h["id"] for h in frame["enemies"] if h["status"] == "visible"}
        if len({h["id"] for h in frame["enemies"]}) != 5 or not shown <= visible:
            raise ValueError("地图出现未获当时视野证实的敌人")


def _build(store, workers):
    public = store / "public"
    for sub in ("case", "reveal"):
        (public / sub).mkdir(parents=True)
    files = {}

    def publish(name, payload):
        with (public / name).open("xb") as stream:
            stream.write(payload)
        files[name] = digest(payload)

    bindings = load_development_sources()
    entries, matches, intro = [], [], None
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for mid, pairs, provenance in pool.map(_match, bindings):
            for case, reveal in pairs:
                entry = _entry(mid, case)
                ident = entry["id"]
                case = dict(case, id=ident)
                reveal = dict(reveal, id=ident)
                _check_case(entry, case, reveal)
                publish(f"case/{ident}.json", encode(case))
                publish(f"reveal/{ident}.json", encode(reveal))
                entries.append(entry)
                if intro is None and _intro_candidate(case):
                    intro = ident
            matches.append({"match": mid, "waves": len(pairs), "provenance": provenance})
            if len(matches) % 10 == 0:
                print(f"已处理 {len(matches)} / {len(bindings)} 场", flush=True)
    if not entries or len(matches) != 140:
        raise ValueError("开发录像处理不完整或没有符合条件的波次")
    entries.sort(key=lambda e: (e["id"] != intro, e["match"], e["t"], e["side"]))
    heroes = read_json(REGISTRY)["heroes"]
    catalog = dict(
        cases=entries,
        matches_processed=len(matches),
        matches_with_cases=sum(bool(m["waves"]) for m in matches),
        hero_names={h["npc_name"]: h["name_zh"] for h in heroes},
    )
    terrain, png = build_terrain()
    publish("terrain.json", encode(terrain))
    publish("terrain.png", png)
    publish("catalog.json", encode(catalog))
    for name in ASSETS:
        publish(name, read_source_bytes(UI / name))
    evidence = encode(matches)
    (store / "sources.json").write_bytes(evidence)
    receipt = dict(schema=SCHEMA, files=files, sources_sha256=digest(evidence))
    (store / "receipt.json").write_bytes(encode(receipt))


def prepare(directory, workers=3):
    """Publish only after every game, every link and the complete blind map have verified."""
    if not 1 <= workers <= 6:
        raise ValueError("workers must be between 1 and 6")
    directory = Path(directory).absolute()
    if directory.exists():
        raise FileExistsError(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as staging:
        store = Path(staging) / "book"
        _build(store, workers)
        _, summary = verify(store)
        store.rename(directory)
    return summary


def verified_file(directory, files, name):
    data = read_source_bytes(directory / "public" / name)
    if digest(data) != files[name]:
        raise ValueError("文件已偏离冻结地图包")
    return data


def verify(directory):
    directory = Path(directory)
    receipt = read_json(directory / "receipt.json")
    evidence = read_source_bytes(directory / "sources.json")
    if receipt["schema"] != SCHEMA or digest(evidence) != receipt["sources_sha256"]:
        raise ValueError("地图包来源记录校验失败")
    sources = parse_source_json(evidence)
    counts = {s["match"]: s["waves"] for s in sources}
    if (
        len(sources) != 140
        or digest(encode(sorted(counts))) != COHORT_SHA256
        or any(s["match"] != s["provenance"]["match_id"] for s in sources)
    ):
        raise ValueError("地图包未覆盖完整的开发比赛集合")
    files = receipt["files"]
    catalog = parse_source_json(verified_file(directory, files, "catalog.json"))
    cases = catalog["cases"]
    by_match = Counter(e["match"] for e in cases)
    if (
        not cases
        or not by_match.keys() <= counts.keys()
        or any(by_match[k] != n for k, n in counts.items())
        or catalog["matches_processed"] != len(counts)
        or catalog["matches_with_cases"] != len(by_match)
    ):
        raise ValueError("逐场覆盖和页面目录不一致")
    expected = set(SHARED)
    for entry in cases:
        mid, side, t = entry["match"], entry["side"], entry["t"]
        ident = f"{mid}-{side}-{t}"
        if (
            type(mid) is not int
            or side not in (2, 3)
            or type(t) is not int
            or ident != entry["id"]
            or f"case/{ident}.json" in expected
        ):
            raise ValueError("波次身份无效或重复")
        pair = []
        for layer in ("case", "reveal"):
            name = f"{layer}/{ident}.json"
            expected.add(name)
            pair.append(parse_source_json(verified_file(directory, files, name)))
        _check_case(entry, *pair)
    if set(files) != expected:
        raise ValueError("地图包文件不完整或含额外路径")
    for name in SHARED - {"catalog.json"}:
        verified_file(directory, files, name)
    return files, dict(matches=len(counts), with_cases=len(by_match), waves=len(cases))
