"""Exercise parser ordering, fail-closed clocks and private local reads without a replay."""

import json
import sys
from hashlib import sha256
from types import SimpleNamespace

import pytest

from dota_items.sources import carry_macro_replay as source
from dota_items.workflow import carry_macro as workflow


class _Parser:
    """One fake packet for each game second. Only time is meaningful."""

    instances = 0
    drift = False
    tick_interval = 1 / 30
    build = source.BUILD
    duration_s = 1500
    match_id = 42
    game_start_tick = 0
    post_game_tick = 1500
    parse_error = truncated_at_tick = None
    _net_tick_seen = True

    def __init__(self, payload):
        assert payload == b"synthetic"
        self.game_build = 0
        self.entity_manager = None
        self.callbacks = []
        self.number = _Parser.instances
        _Parser.instances += 1

    def _on_server_info(self, message):
        self._pending_server_info = message

    def _on_send_tables(self, _):
        assert self.game_build == source.BUILD
        state = dict(
            m_bGamePaused=False, m_nPauseStartTick=0, m_nTotalPausedTicks=0, m_flGameStartTime=1.0
        )
        self.entity_manager = SimpleNamespace(
            find_by_class_name=lambda _: SimpleNamespace(get=lambda k: state.get(k.split(".")[-1]))
        )

    def _on_packet_end(self, fn):
        self.end = fn

    def on_tick_start(self, fn):
        self.callbacks.append(fn)

    def on_combat_log_entry(self, fn):
        self.combat = fn

    def parse(self):
        self._on_server_info(
            SimpleNamespace(game_dir=f"/dota_v{self.build}/", tick_interval=self.tick_interval)
        )
        self._on_send_tables(b"tables")
        for t in range(1501):
            self.tick = t
            self.net_tick = (t + 1) * 30 + int(self.drift and self.number and t == 100)
            for fn in self.callbacks:
                fn(self.net_tick)
            if t in (599, 600, 1499, 1500):
                self.combat(SimpleNamespace(tick=t, log_type="GOLD", value=25, account="omitted"))
                self.combat(SimpleNamespace(tick=t, log_type="ITEM"))
            self.end(t)


@pytest.fixture
def parser(monkeypatch):
    monkeypatch.setattr(_Parser, "instances", 0)
    monkeypatch.setitem(sys.modules, "gem.parser", SimpleNamespace(ReplayParser=_Parser))
    monkeypatch.setattr(source, "_frame", lambda p, t: {"tick": p.tick})
    return _Parser


def test_preupdate_clock_filters_both_edges_and_all_other_payloads(parser):
    frames, events = source.capture(b"synthetic")
    assert parser.instances == 2
    assert list(frames) == list(range(600, 1500))
    assert [e["t"] for e in events] == [600, 1499]
    assert all("account" not in e and "match_id" not in e for e in events)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("build", 6999),
        ("drift", True),
        ("tick_interval", 1 / 60),
        ("duration_s", 1495),
        ("post_game_tick", 1499),
        ("parse_error", ValueError("unfinished")),
    ],
)
def test_incomplete_or_different_source_is_rejected(parser, monkeypatch, field, value):
    monkeypatch.setattr(parser, field, value)
    with pytest.raises(ValueError):
        source.capture(b"synthetic")


def test_no_decoder_fallback_before_the_observed_build(parser):
    p = source._parser_type(parser)(b"synthetic")
    with pytest.raises(ValueError):
        p._on_send_tables(b"tables")


def test_private_input_requires_exact_bytes_and_present_local_record(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    folder = tmp_path / workflow.LOCAL
    folder.mkdir(parents=True)
    sample = folder / "fixture.dem"
    payload = b"local-only"
    sample.write_bytes(payload)
    with pytest.raises(ValueError):
        workflow._fixture_bytes()
    meta = dict(
        source="whanyu1212/gem-dota",
        dem_size_bytes=len(payload),
        dem_sha256=sha256(payload).hexdigest(),
    )
    (folder / "fixture.json").write_text(json.dumps(meta))
    assert workflow._fixture_bytes() == payload
    for changed in (b"x" + payload[1:], payload[:-1], payload + b"!"):
        sample.write_bytes(changed)
        with pytest.raises(ValueError):
            workflow._fixture_bytes()


def test_private_reads_reject_directory_redirection(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "ROOT", tmp_path)
    path = tmp_path / workflow.LOCAL
    path.parent.mkdir(parents=True)
    path.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="symlinks"):
        workflow._fixture_bytes()
