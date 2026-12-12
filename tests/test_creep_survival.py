from dota_items.sources.creep_survival import HORIZON_TICKS, update


def track():
    return {"row": {"label": "unknown", "reason": "incomplete_window"}, "previous": None}


def test_half_second_alive_requires_exact_horizon_and_native_life():
    item = track()
    for t in range(100, 115):
        assert not update(item, t, t, (20, 0, "alive"))
    # Pause-adjusted game time can remain at 114 over several reception packets.
    assert not update(item, 115, 114, (16, 0, "alive"))
    assert update(item, 116, 115, (15, 0, "alive"))
    assert item["row"]["label"] == "alive"
    assert item["row"]["evidence_clock_tick"] - item["row"]["anchor_clock_tick"] == HORIZON_TICKS


def test_death_requires_living_anchor_and_recorded_state_before_or_at_horizon():
    item = track()
    assert not update(item, 10, 10, (10, 0, "alive"))
    assert update(item, 11, 11, (0, 1, "dead"))
    assert item["row"]["label"] == "dead"
    assert item["row"]["evidence_tick"] == 11


def test_clock_skips_absence_and_reuse_do_not_create_deaths():
    for endpoint, state, reason in (
        (13, (0, 1, "dead"), "clock_gap"),
        (11, (None, None, "target_absent"), "target_absent"),
        (11, (None, None, "target_reused"), "target_reused"),
        (11, (0, 0, "ambiguous_life_fields"), "ambiguous_life_fields"),
    ):
        item = track()
        assert not update(item, 10, 10, (10, 0, "alive"))
        assert update(item, 11, endpoint, state)
        assert (item["row"]["label"], item["row"]["reason"]) == ("unknown", reason)


def test_snapshot_checks_serial_class_activity_and_both_life_fields():
    from types import SimpleNamespace

    from dota_items.sources.creep_survival import snapshot

    fields = {"m_iHealth": 80, "m_lifeState": 0}
    entity = SimpleNamespace(
        active=True,
        get_index=lambda: 15,
        get_serial=lambda: 17,
        get_class_name=lambda: "lane",
        get=fields.get,
    )
    parser = SimpleNamespace(entity_manager=SimpleNamespace(find=lambda index: entity))
    shot = {"target_id": "15-17", "target_class": "lane"}
    assert snapshot(parser, shot) == (80, 0, "alive")
    assert snapshot(parser, {**shot, "target_id": "15-16"})[-1] == "target_reused"
    assert snapshot(parser, {**shot, "target_class": "other"})[-1] == "target_reused"
    fields.update(m_iHealth=0, m_lifeState=0)
    assert snapshot(parser, shot)[-1] == "ambiguous_life_fields"
    fields["m_lifeState"] = 1
    assert snapshot(parser, shot)[-1] == "dead"
    entity.active = False
    assert snapshot(parser, shot)[-1] == "target_absent"


def test_normal_two_tick_sampling_brackets_half_second_without_interpolating_death():
    for state, expected in [((14, 0, "alive"), "alive"), ((0, 1, "dead"), "unknown")]:
        item = track()
        for t in range(100, 116, 2):
            assert not update(item, t, t, (15, 0, "alive"))
        assert update(item, 116, 116, state)
        assert item["row"]["label"] == expected
        assert item["row"]["previous_clock_tick"] == 114

    before = track()
    assert update(before, 150, 150, (0, 1, "dead"))
    assert before["row"]["label"] == "unknown"
    assert before["row"]["reason"] == "death_unordered_with_launch"
