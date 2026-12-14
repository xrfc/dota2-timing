"""Observe lane creep survival in development or an explicitly frozen validation run."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from dota_items.sources.creep_survival import observe
from dota_items.storage import file_hash
from dota_items.workflow.projectile_producer import producer
from dota_items.workflow.replay_collection import write_new

REGISTRY = (
    Path(__file__).resolve().parents[1] / "configs/replay/creep-survival-development-anchors.json"
)
REGISTRY_SHA = "f584779bc464ce76466fef11447c0b6bbf0233bc9adc7005711c625edf93aee3"
PLAN = "1b5927866e86a9fef8d56374377c18ab7d15acf04c6e86ea96b5d787c346ca81"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--match", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root, mid = args.root, args.match
    plan_path = root / "plan.json"
    if file_hash(plan_path) != PLAN:
        parser.error("Unrecognized development plan")
    splits = {
        row["match_id"]: row["split"] for row in json.loads(plan_path.read_bytes())["matches"]
    }
    raw = REGISTRY.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGISTRY_SHA:
        parser.error("Development anchor inventory changed")
    registry = json.loads(raw)
    registered = registry["matches"].get(str(mid))
    references = {"plan_sha256": PLAN}
    if registered is not None:
        if splits[mid] != "development":
            parser.error("Launch inventory does not belong to a development match")
        archive_sha = registered["archive_sha256"]
        references["observations_sha256"] = registered["original_observations_sha256"]
    elif splits.get(mid) == "validation":
        from dota_items.data.launch_creep_survival import verify_freeze

        verify_freeze(root)
        references["frozen_model_sha256"] = file_hash(
            root / "survival-calibration/frozen-model.json"
        )
        download = json.loads((root / "downloads" / f"{mid}.json").read_bytes())
        if download["match_id"] != mid:
            parser.error("Wrong validation download receipt")
        archive_sha = download["sha256"]
    else:
        parser.error("Match is outside available registered sources")
    identity = producer(__file__)
    identity["sources_sha256"]["sources.creep_survival"] = file_hash(
        Path(observe.__code__.co_filename)
    )
    identity["time_basis"] = "launch reception pre-delta feature; 15 unpaused ticks to target state"
    references["producer"] = identity
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
        result = observe(root / "demos" / f"{mid}.dem.bz2", Path(scratch), mid, archive_sha)
    if registered is not None:
        rows = [[shot[k] for k in registry["fields"]] for shot in result["shots"]]
        actual = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
        if len(rows) != registered["launches"] or actual != registered["anchor_inventory_sha256"]:
            parser.error(
                "Reconstructed development launches differ from their registered inventory"
            )
    result.update(references)
    write_new(args.output, result)
    print(mid, result["labels"], result["reasons"])


if __name__ == "__main__":
    main()
