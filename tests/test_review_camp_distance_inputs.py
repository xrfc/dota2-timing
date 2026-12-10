from copy import deepcopy

import pytest

from dota_items.contracts.review_study import CaseKey, fold_for, partition_for
from dota_items.workflow.review_camp_distance_inputs import TASK, _development_root, _join


def source_example():
    mid = next(m for m in range(1, 30) if partition_for(m) == "development")
    sources, frozen, scores, distances = [], [], {}, {}
    for t, action, reason, target, missing in [
        (600, "move_to_jungle", "committed_departure", 97, None),
        (720, "unknown", "ambiguous_geometry", None, "truncated"),
    ]:
        key = dict(match=mid, hero="test_hero", t=t)
        item = dict(key=key, action=action, fold=fold_for(mid), sequence=[], static=[])
        sources.append(
            dict(
                **item,
                observed=dict(action=action, route_reason=reason),
                labels={TASK: target},
                missing_reasons={TASK: missing} if missing else {},
            )
        )
        frozen.append(dict(**deepcopy(item), target=target, missing_reason=missing))
        distances[mid, "test_hero", t] = None if missing else 300.25
        if target is not None:
            scores[CaseKey(**key)] = dict(
                action=action,
                fold=fold_for(mid),
                target=target,
                amount=85,
                predictions=dict(q17=15, tree=18),
            )
    return dict(cases=sources, match_id=mid), frozen, scores, distances


def test_same_fold_prediction_join_preserves_route_and_label_missingness():
    projection, frozen, scores, distances = source_example()
    rows = _join(projection, frozen, scores, distances)
    assert len(rows) == 2
    assert (rows[0]["amount"], rows[0]["old_product"], rows[0]["new_product"]) == (85, 15, 18)
    assert rows[1]["missing"] == "truncated"
    assert rows[1]["reason"] == "ambiguous_geometry"
    assert rows[1]["distance"] is rows[1]["amount"] is rows[1]["target"] is None


@pytest.mark.parametrize(
    "mutation", ["score", "fold", "target", "distance", "duplicate", "omitted"]
)
def test_projection_join_rejects_inconsistent_keys_and_values(mutation):
    projection, frozen, scores, distances = source_example()
    if mutation == "score":
        scores.clear()
    elif mutation == "fold":
        frozen[0]["fold"] += 1
    elif mutation == "target":
        next(iter(scores.values()))["target"] = 100
    elif mutation == "distance":
        distances.popitem()
    elif mutation == "duplicate":
        projection["cases"].append(projection["cases"][-1])
    else:
        projection["cases"].pop()
    with pytest.raises(ValueError):
        _join(projection, frozen, scores, distances)


def test_rejects_sealed_match_even_if_mislabelled_development(tmp_path):
    sealed = next(m for m in range(1, 30) if partition_for(m) != "development")
    with pytest.raises(ValueError, match="development partition"):
        _development_root(tmp_path, dict(match_id=sealed, partition="development", build=6999))
