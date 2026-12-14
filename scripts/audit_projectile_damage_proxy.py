"""Generate a separate damage-observation diagnostic for a registered development game."""

import argparse
import json
import os
import tempfile
from pathlib import Path

from dota_items.sources.projectile_damage_proxy import associate, capture_proxy
from dota_items.storage import file_hash
from dota_items.workflow.projectile_producer import producer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--match", type=int, required=True)
    args = p.parse_args()
    root, mid = args.root, args.match
    plan = json.loads(args.plan.read_text())
    if mid not in {r["match_id"] for r in plan["matches"] if r["split"] == "development"}:
        p.error("only registered development matches are accepted")
    src = root / "observations" / f"{mid}.json"
    obs = json.loads(src.read_text())
    archive = root / "demos" / f"{mid}.dem.bz2"
    if obs["match_id"] != mid or file_hash(archive) != obs["archive_sha256"]:
        p.error("launch source identity mismatch")
    out = root / "damage-proxies" / f"{mid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        p.error("output exists")
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        engine = producer(__file__, proxy=True)
        alerts, combat, mapping, identity, counts = capture_proxy(archive, Path(d), mid)
        if identity["game_build"] != obs["build"]:
            raise ValueError("game build changed")
        rows, summary = associate(obs["shots"], alerts, combat, mapping, obs["tick_interval_s"])
        if producer(__file__, proxy=True) != engine:
            raise ValueError("Proxy producer changed during extraction")
        result = dict(
            producer=engine,
            extractor_sha256=engine["sources_sha256"]["sources.projectile_damage_proxy"],
            schema="projectile-damage-proxy/1",
            match_id=mid,
            build=obs["build"],
            archive_sha256=obs["archive_sha256"],
            launch_observations_sha256=file_hash(src),
            plan_sha256=file_hash(args.plan),
            scope="development only",
            combat_clock="combat-wire seconds against pause-adjusted engine ticks",
            coverage={**counts, **summary, "eligible_launches": len(rows)},
            shots=rows,
        )
        tmp = Path(d) / "records.json"
        tmp.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")))
        os.link(tmp, out)
        print(json.dumps(result["coverage"]))


if __name__ == "__main__":
    main()
