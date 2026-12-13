"""Publish a complete, offline casebook from the original 140 development matches."""

import re
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from dota_items.data import review_route_coverage
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.workflow.review_casebook_evidence import (
    load_development_evidence,
    read_match_evidence,
)
from dota_items.workflow.review_casebook_towers import load_tower_landmarks
from dota_items.workflow.review_player_map_frames import iter_development_maps
from dota_items.workflow.review_player_map_pack import encoded, sha
from dota_items.workflow.review_player_map_terrain import build_terrain
from dota_items.workflow.review_player_selection import CLOSEOUT_SHA256, REPORT_ROOT
from dota_items.workflow.review_player_server import UI as MAP_UI
from dota_items.workflow.review_player_server import player_view

UI = Path(__file__).with_name("review_casebook_ui")
PUBLICATION_SHA256 = "b232f5401c56075e46ce1a159a831c995fe4ffa9624a1018da377a5bf2250489"
VIEWER_SHA256 = "bf93541c63053366a19bdb63f32705fbf613d4c7e56f519ad222d153027d66b0"
LEGACY_SCHEMA = "carry-development-casebook/1"
SCHEMA = "carry-development-casebook/2"
ASSETS = {
    "index.html",
    "casebook.js",
    "lane-context.js",
    "casebook.css",
    "map.js",
    "map.css",
    "style.css",
    "terrain.json",
    "terrain.png",
    "catalog.json",
}
LAYERS = ("case", "action", "outcome")
CLIP_ID = re.compile(r"[a-f0-9]{64}\Z")


def case_view(clip, frame, labels, bounds):
    frame = dict(frame)
    contacts = frame.pop("enemy_contacts")
    tower = frame.pop("tower_context")
    key = clip["decision_key"]
    if key["t"] != frame["t"] or [p["hero"] for p in frame["points"] if p["kind"] == "self"] != [
        key["hero"]
    ]:
        raise ValueError("地图与当前英雄或决策秒不符")
    for point in frame["points"]:
        if not (
            bounds["min_x"] <= point["x"] <= bounds["max_x"]
            and bounds["min_y"] <= point["y"] <= bounds["max_y"]
        ):
            raise ValueError("决策秒位置超出已核验底图范围")
    result = player_view(clip, labels)
    enemies = contacts["enemies"]
    current = {
        e["hero"]: (e["last_seen"]["x"], e["last_seen"]["y"])
        for e in enemies
        if e["last_seen"] is not None and e["last_seen"]["t"] == key["t"]
    }
    if (
        contacts["t"] != key["t"]
        or contacts["observer_team"] != frame["observer_team"]
        or len(enemies) != 5
        or len({e["hero"] for e in enemies}) != 5
        or current != {p["hero"]: (p["x"], p["y"]) for p in frame["points"] if p["kind"] == "enemy"}
    ):
        raise ValueError("敌方五人记录与本场决策秒地图不符")
    for e in enemies:
        seen = e["last_seen"]
        if seen is not None and not (
            contacts["window_start"] <= seen["t"] <= key["t"]
            and seen["age_seconds"] == key["t"] - seen["t"]
            and bounds["min_x"] <= seen["x"] <= bounds["max_x"]
            and bounds["min_y"] <= seen["y"] <= bounds["max_y"]
        ):
            raise ValueError("敌方最后露头时间或位置无效")
    result["enemy_contacts"] = dict(
        contacts, enemies=[dict(e, hero_label=labels.get(e["hero"], e["hero"])) for e in enemies]
    )
    result["tower_context"] = tower
    result["match"] = key["match"]
    result["reasons"] = [
        {k: r[k] for k in ("observed_at", "code", "text")}
        for r in clip["reasons"]
        if r["observed_at"] is not None
    ]
    for field in (
        "headline",
        "conditional_plans",
        "missing_evidence",
        "tradeoffs",
        "change_conditions",
        "limits",
    ):
        result[field] = clip[field]
    result["decision_map"] = dict(
        frame,
        points=[
            dict(p, hero_label=labels.get(p["hero"], p["hero"])) if "hero" in p else p
            for p in frame["points"]
        ],
    )
    return result


def expected_paths(catalog, coverage, schema=SCHEMA):
    ids = set()
    matches = set()
    for match in catalog["matches"]:
        mid = match["match"]
        if type(mid) is not int or mid in matches or not match["clips"]:
            raise ValueError("复盘册比赛索引不完整")
        matches.add(mid)
        for clip in match["clips"]:
            ident = clip["clip_id"]
            if not CLIP_ID.fullmatch(ident) or ident in ids:
                raise ValueError("复盘册片段索引无效")
            ids.add(ident)
    if (
        catalog["start"] not in ids
        or coverage["matches"] != len(matches)
        or coverage["clips"] != len(ids)
        or coverage["maps"] != len(ids)
    ):
        raise ValueError("复盘册登记范围与实际内容不同")
    assets = ASSETS - {"lane-context.js"} if schema == LEGACY_SCHEMA else ASSETS
    return assets | {f"{stage}/{ident}.json" for stage in LAYERS for ident in ids}


def read_book(directory, *, publication_sha256=None):
    """Verify the completed publication before exposing any bytes to the browser."""
    raw = read_source_bytes(directory / "receipt.json")
    if publication_sha256 is not None and sha(raw) != publication_sha256:
        raise ValueError("复盘册回执与原开发发布摘要不符")
    receipt = parse_source_json(raw)
    if (
        receipt["schema"] not in (SCHEMA, LEGACY_SCHEMA)
        or receipt["closeout_sha256"] != CLOSEOUT_SHA256
    ):
        raise ValueError("复盘册的来源版本无效")
    root = directory / "public"
    catalog_bytes = read_source_bytes(root / "catalog.json")
    fingerprints = receipt["public_files"]
    if set(fingerprints) != expected_paths(
        parse_source_json(catalog_bytes), receipt["coverage"], receipt["schema"]
    ):
        raise ValueError("复盘册文件清单不完整")
    if sha(read_source_bytes(directory / "sources.json")) != receipt["sources_sha256"]:
        raise ValueError("复盘册来源清单已变化")
    files = {}
    for name in fingerprints:
        data = catalog_bytes if name == "catalog.json" else read_source_bytes(root / name)
        if sha(data) != fingerprints[name]:
            raise ValueError("复盘册文件内容与冻结摘要不符")
        files["/" + name] = data
    if receipt["schema"] == SCHEMA:
        # Only v2 carries the joint window/missingness contract. Verify all
        # source bytes first so a malformed record cannot mask a broken pin.
        for name, data in files.items():
            if name.startswith("/outcome/"):
                review_route_coverage.validate_outcome(parse_source_json(data))
    return files, receipt["coverage"]


def read_viewer(directory):
    """Attach the current display only after authenticating the original v2 publication."""
    files, _ = read_book(directory, publication_sha256=PUBLICATION_SHA256)
    old = b'<script src="/casebook.js" defer></script>'
    new = b'<script src="/viewer.js" defer></script>'
    entry = files["/index.html"]
    if entry.count(old) != 1:
        raise ValueError("原复盘页入口与登记版本不符")
    script = read_source_bytes(UI / "viewer.js")
    if sha(script) != VIEWER_SHA256:
        raise ValueError("当前界面脚本与登记版本不符")
    return {
        **files,
        "/viewer.html": entry.replace(old, new),
        # The original start is a retrospectively complete example. Send only
        # the original match, second and hero ordering to the current interface.
        "/viewer-catalog.json": encoded(
            {"matches": parse_source_json(files["/catalog.json"])["matches"]}
        ),
        "/viewer.js": script,
    }


def audit_coverage(directory):
    """Audit the authenticated development book without loading original recordings."""
    files, coverage = read_book(directory, publication_sha256=PUBLICATION_SHA256)

    def records():
        for match in parse_source_json(files["/catalog.json"])["matches"]:
            for entry in match["clips"]:
                stages = [
                    parse_source_json(files[f"/{layer}/{entry['clip_id']}.json"])
                    for layer in LAYERS
                ]
                yield match["match"], entry, *stages

    return {
        "schema": "carry-route-coverage/1",
        "publication_sha256": PUBLICATION_SHA256,
        "public_files": len(files),
        "development_only": True,
        "real_fits": 0,
        **review_route_coverage.summarize(records(), coverage),
    }


def _publish(root):
    report, labels, manifest, receipt = load_development_evidence()
    terrain, png = build_terrain()
    store = root / "public"
    for stage in LAYERS:
        (store / stage).mkdir(parents=True)
    hashes = {}

    def add(name, data):
        if name in hashes:
            raise ValueError("重复发布同名文件")
        with (store / name).open("xb") as f:
            f.write(data)
        hashes[name] = sha(data)

    style = read_source_bytes(REPORT_ROOT / "style.css")
    if sha(style) != manifest["files"]["style.css"] or sha(png) != terrain["png_sha256"]:
        raise ValueError("原报告样式或地图底图与其来源不符")
    add("style.css", style)
    add("terrain.json", encoded(terrain))
    add("terrain.png", png)

    groups = defaultdict(list)
    for clip in report["clips"]:
        groups[clip["decision_key"]["match"]].append(clip)
    bindings = {item["match_id"]: item for item in receipt["prepared"]}
    sources, contents = {}, []
    routes, unknown_routes, known = Counter(), Counter(), Counter()
    marker_totals = Counter()
    missing = defaultdict(Counter)
    first_observed = None
    for mid, maps, provenance in iter_development_maps(
        report, tower_geometry=load_tower_landmarks()
    ):
        clips = sorted(
            groups[mid], key=lambda c: (c["decision_key"]["t"], c["decision_key"]["hero"])
        )
        if (
            mid in sources
            or maps.keys() != {c["clip_id"] for c in clips}
            or maps.keys() != provenance.keys()
        ):
            raise ValueError("比赛时点与原帧集合不一致")
        outcomes = read_match_evidence(bindings[mid], clips, manifest)
        sources[mid] = provenance
        entries = []
        for clip in clips:
            ident = clip["clip_id"]
            action, outcome = outcomes[ident]
            review_route_coverage.validate_outcome(outcome)
            frame = maps[ident]
            case = case_view(clip, frame, labels, terrain["bounds"])
            add(f"case/{ident}.json", encoded(case))
            add(f"action/{ident}.json", encoded(action))
            add(f"outcome/{ident}.json", encoded(outcome))
            entries.append(dict(clip_id=ident, t=frame["t"], hero_label=case["hero_label"]))
            marker_totals.update(p["kind"] for p in frame["points"])
            routes[action["action"] or "unknown"] += 1
            if action["action"] is None:
                unknown_routes[action["missing_reason"]] += 1
            complete = action["action"] is not None
            for obs in outcome["observations"]:
                if obs["value"] is None:
                    missing[obs["task"]][obs["missing_reason"]] += 1
                    if obs["task"].endswith("_30"):
                        complete = False
                else:
                    known[obs["task"]] += 1
            if first_observed is None and complete:
                first_observed = ident
        contents.append(dict(match=mid, clips=entries))

    n = len(report["clips"])
    if set(sources) != set(receipt["sample_matches"]) or sum(routes.values()) != n:
        raise ValueError("全部开发比赛尚未处理完毕")
    contents.sort(key=lambda row: row["match"])
    catalog = {"matches": contents, "start": first_observed or contents[0]["clips"][0]["clip_id"]}
    for name in ("index.html", "casebook.js", "casebook.css", "lane-context.js"):
        add(name, (UI / name).read_bytes())
    for name in ("map.js", "map.css"):
        add(name, (MAP_UI / name).read_bytes())
    add("catalog.json", encoded(catalog))
    coverage = dict(
        matches=len(sources),
        clips=n,
        maps=sum(len(p) for p in sources.values()),
        routes=dict(routes),
        unknown_routes=dict(unknown_routes),
        known_observations=dict(known),
        missing_observations={task: dict(counts) for task, counts in missing.items()},
        markers=dict(marker_totals),
    )
    private = encoded(sources)
    (root / "sources.json").write_bytes(private)
    (root / "receipt.json").write_bytes(
        encoded(
            dict(
                schema=SCHEMA,
                closeout_sha256=CLOSEOUT_SHA256,
                sources_sha256=sha(private),
                coverage=coverage,
                public_files=hashes,
            )
        )
    )
    read_book(root)
    return coverage


def prepare_book(directory):
    directory = Path(directory)
    if directory.exists():
        _, coverage = read_book(directory)
        if parse_source_json(read_source_bytes(directory / "receipt.json"))["schema"] != SCHEMA:
            raise ValueError("此目录保存初版复盘册，请用新的目录准备敌方信息版")
        return coverage
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent, prefix=".building-") as tmp:
        stage = Path(tmp) / "book"
        coverage = _publish(stage)
        try:
            stage.rename(directory)
        except OSError:
            if (
                not directory.is_dir()
                or (directory / "receipt.json").read_bytes()
                != (stage / "receipt.json").read_bytes()
            ):
                raise
            read_book(directory)
    return coverage
