from collections import defaultdict

from dota_items.sources.projectile_damage_proxy import associate


def observation(n, t):
    return dict(
        source_id="1-3", target_id="4-7", launch_tick=t, shot_id=n, predicted_elapsed_s=None
    )


def test_pair_uses_entity_health_and_plain_damage_instead_of_estimated_arrival():
    # The replay had a 843-tick pause before these packets. Combat timestamps exclude it.
    delays = {1: (0, 933, 90), 2: (0, 939, 96)}
    shots = [observation(0, 1)]
    alerts = [
        dict(
            tick=2,
            source_id="1-3",
            target_id="4-7",
            attacker_name="hero",
            target_name="creep",
            before=80,
            after=58,
            amount=22,
        )
    ]
    combat = defaultdict(list)
    combat["hero", "creep"].append(dict(wire_s=96 / 30, physical_base_attack=True, amount=22))
    rows, _ = associate(shots, alerts, combat, delays, 1 / 30)
    assert rows[0]["damage_proxy_elapsed_s"] == 0.2

    # A second in-flight shot at the same target makes both associations ambiguous.
    rows, counts = associate([*shots, observation(1, 1)], alerts, combat, delays, 1 / 30)
    assert all(r["damage_proxy_tick"] is None for r in rows)
    assert counts["multiple_launches"] == 1
    # A skill from the same player on the same target does not qualify as base damage.
    combat["hero", "creep"][0]["physical_base_attack"] = False
    rows, _ = associate(shots, alerts, combat, delays, 1 / 30)
    assert rows[0]["damage_proxy_tick"] is None
