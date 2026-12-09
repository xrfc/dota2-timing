"""Build-first decoding and exact provenance, without parsing real recordings."""

import copy
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.sources.review_study_decoder import (
    STRATEGY,
    SUPPORTED_BUILD,
    VERSION,
    build_first_parser,
    decoder_evidence,
    validate_decoder_evidence,
)


class ServerInfo:
    def __init__(self, directory="/game/dota_v6999/dota", suffix=""):
        self.game_dir = directory
        self.suffix = suffix
        self.deterministic_calls = []

    def SerializeToString(self, *, deterministic):
        self.deterministic_calls.append(deterministic)
        return (self.game_dir + self.suffix).encode()


class BaseParser:
    def __init__(self):
        self.game_build = 0
        self.entity_manager = None
        self._pending_server_info = None
        self.build_used_by_decoder = None
        self.server_replays = 0

    def _on_server_info(self, message):
        if self.entity_manager is None:
            self._pending_server_info = message
        else:
            self.game_build = int(re.findall(r"/dota_v([0-9]+)/", message.game_dir)[0])
            self.server_replays += 1

    def _on_send_tables(self, data):
        self.build_used_by_decoder = self.game_build
        self.entity_manager = object()
        self._on_server_info(self._pending_server_info)
        self._pending_server_info = None


def complete(base=BaseParser):
    parser = build_first_parser(base)()
    message = ServerInfo()
    parser._on_server_info(message)
    parser._on_send_tables(b"schema")
    return parser, message


def receipt():
    return dict(
        strategy=STRATEGY,
        schema_game_build=6999,
        send_tables_sha256="a" * 64,
        server_info_sha256="b" * 64,
    )


def test_local_composition_fixes_order_without_mutating_base():
    original_methods = (BaseParser._on_send_tables, BaseParser._on_server_info)
    parser, message = complete()
    assert VERSION == "review-study-decoder/1"
    assert parser.build_used_by_decoder == parser.schema_game_build == SUPPORTED_BUILD == 6999
    assert parser.server_replays == 1
    result = decoder_evidence(parser)
    assert result == dict(
        strategy=STRATEGY,
        schema_game_build=6999,
        send_tables_sha256=hashlib.sha256(b"schema").hexdigest(),
        server_info_sha256=hashlib.sha256(
            message.SerializeToString(deterministic=True)
        ).hexdigest(),
    )
    assert all(message.deterministic_calls)
    result["strategy"] = "tampered copy"
    assert decoder_evidence(parser)["strategy"] == STRATEGY
    original = BaseParser()
    original._on_server_info(message)
    original._on_send_tables(b"schema")
    assert original.build_used_by_decoder == 0 and original.game_build == 6999
    assert original_methods == (BaseParser._on_send_tables, BaseParser._on_server_info)


def test_pending_replay_and_later_same_build_do_not_replace_first_source():
    parser = build_first_parser(BaseParser)()
    first = ServerInfo()
    parser._on_server_info(first)
    parser._on_server_info(ServerInfo())
    parser._on_send_tables(b"schema")
    before = decoder_evidence(parser)
    later = ServerInfo(suffix="later unrelated server metadata")
    parser._on_server_info(later)
    assert parser.server_replays == 2
    assert decoder_evidence(parser) == before
    assert (
        before["server_info_sha256"]
        != hashlib.sha256(later.SerializeToString(deterministic=True)).hexdigest()
    )


@pytest.mark.parametrize("directory", [None, True, "", "/dota/", "/dota_v6999/x/dota_v6999/"])
def test_missing_or_ambiguous_build_refused(directory):
    with pytest.raises(ValueError, match="Missing or ambiguous"):
        build_first_parser(BaseParser)()._on_server_info(ServerInfo(directory))


@pytest.mark.parametrize("build", [0, 954, 955, 990, 6965, 6998, 7000])
def test_other_builds_never_guess_6999(build):
    with pytest.raises(ValueError, match="Unaudited"):
        build_first_parser(BaseParser)()._on_server_info(ServerInfo(f"/dota_v{build}/"))


@pytest.mark.parametrize("serialized", [None, True, b"", "text", bytearray(b"wire")])
def test_server_info_requires_nonempty_deterministic_protobuf_bytes(serialized):
    message = SimpleNamespace(
        game_dir="/dota_v6999/", SerializeToString=lambda **kwargs: serialized
    )
    with pytest.raises(ValueError, match="serialization"):
        build_first_parser(BaseParser)()._on_server_info(message)


def test_missing_protobuf_serializer_refused():
    with pytest.raises(ValueError, match="deterministic protobuf"):
        build_first_parser(BaseParser)()._on_server_info(SimpleNamespace(game_dir="/dota_v6999/"))


def test_incomplete_schema_and_schema_first_do_not_publish_receipt():
    parser = build_first_parser(BaseParser)()
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)
    parser._on_server_info(ServerInfo())
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)
    another = build_first_parser(BaseParser)()
    with pytest.raises(ValueError, match="pending ServerInfo"):
        another._on_send_tables(b"schema")
    with pytest.raises(ValueError, match="previously failed"):
        another._on_server_info(ServerInfo())


def test_second_schema_invalidates_receipt_even_if_error_is_caught():
    parser, _ = complete()
    with pytest.raises(ValueError, match="one initial schema"):
        parser._on_send_tables(b"different schema")
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)


@pytest.mark.parametrize("mutation", ["replaced", "mutated", "unobserved"])
def test_pending_source_cannot_change_or_be_injected_before_schema(mutation):
    parser = build_first_parser(BaseParser)()
    message = ServerInfo()
    if mutation != "unobserved":
        parser._on_server_info(message)
    if mutation == "mutated":
        message.suffix = "changed"
    else:
        parser._pending_server_info = ServerInfo(suffix="replacement")
        parser.game_build = 6999
    with pytest.raises(ValueError, match="unchanged ServerInfo"):
        parser._on_send_tables(b"schema")
    assert parser.review_study_decoder_evidence is None


def test_conflicting_pre_schema_server_source_refused():
    parser = build_first_parser(BaseParser)()
    parser._on_server_info(ServerInfo())
    with pytest.raises(ValueError, match="source changed"):
        parser._on_server_info(ServerInfo(suffix="different initial source"))


@pytest.mark.parametrize("data", [None, True, "wire", b"", bytearray(b"wire")])
def test_invalid_send_tables_payload_refused(data):
    parser = build_first_parser(BaseParser)()
    parser._on_server_info(ServerInfo())
    with pytest.raises(ValueError, match="SendTables payload"):
        parser._on_send_tables(data)


@pytest.mark.parametrize("stage", ["before_info", "before_schema", "after_schema"])
@pytest.mark.parametrize("build", [0, True, 6999.0, 7000])
def test_parser_build_drift_never_silently_repaired(stage, build):
    parser = build_first_parser(BaseParser)()
    if stage != "before_info":
        parser._on_server_info(ServerInfo())
    if stage == "after_schema":
        parser._on_send_tables(b"schema")
    parser.game_build = build
    if stage == "before_info" and build == 0 and type(build) is int:
        parser._on_server_info(ServerInfo())
        return
    with pytest.raises(ValueError):
        if stage == "before_schema":
            parser._on_send_tables(b"schema")
        else:
            parser._on_server_info(ServerInfo())


def test_later_server_build_drift_invalidates_existing_receipt():
    parser, _ = complete()
    with pytest.raises(ValueError, match="Unaudited"):
        parser._on_server_info(ServerInfo("/dota_v7000/"))
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)


@pytest.mark.parametrize("failure", ["raise", "interrupt", "build", "missing_manager", "pending"])
def test_failed_base_schema_cannot_yield_evidence(failure):
    class BrokenBase(BaseParser):
        def _on_send_tables(self, data):
            super()._on_send_tables(data)
            if failure == "raise":
                raise ValueError("base failed")
            if failure == "interrupt":
                raise KeyboardInterrupt
            if failure == "build":
                self.game_build = 7000
            if failure == "missing_manager":
                self.entity_manager = None
            if failure == "pending":
                self._pending_server_info = ServerInfo()

    parser = build_first_parser(BrokenBase)()
    parser._on_server_info(ServerInfo())
    expected = KeyboardInterrupt if failure == "interrupt" else ValueError
    with pytest.raises(expected):
        parser._on_send_tables(b"schema")
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)


@pytest.mark.parametrize("field", ["game_build", "schema_game_build"])
@pytest.mark.parametrize("build", [None, True, 6999.0, 7000])
def test_terminal_build_must_remain_exact_integer(field, build):
    parser, _ = complete()
    setattr(parser, field, build)
    with pytest.raises(ValueError, match="incomplete"):
        decoder_evidence(parser)


def test_validation_is_pure_and_returns_copy():
    value = receipt()
    before = copy.deepcopy(value)
    result = validate_decoder_evidence(value)
    assert value == before == result and result is not value


@pytest.mark.parametrize("value", [None, True, [], (), "receipt"])
def test_evidence_requires_plain_object(value):
    with pytest.raises(ValueError, match="fields"):
        validate_decoder_evidence(value)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("extra", "unknown"),
        ("strategy", None),
        ("strategy", True),
        ("strategy", "legacy"),
        ("schema_game_build", True),
        ("schema_game_build", 6999.0),
        ("schema_game_build", "6999"),
        ("schema_game_build", 6965),
        ("send_tables_sha256", None),
        ("send_tables_sha256", True),
        ("send_tables_sha256", "A" * 64),
        ("server_info_sha256", "b" * 63),
        ("server_info_sha256", "b" * 64 + "\n"),
    ],
)
def test_evidence_rejects_unknown_fields_wrong_types_and_bad_hashes(key, value):
    changed = receipt()
    changed[key] = value
    with pytest.raises(ValueError):
        validate_decoder_evidence(changed)


@pytest.mark.parametrize("key", list(receipt()))
def test_evidence_rejects_missing_field(key):
    value = receipt()
    del value[key]
    with pytest.raises(ValueError, match="fields"):
        validate_decoder_evidence(value)


@pytest.mark.parametrize("gem_source", ("installed", "recorded_compat", "rebuilt_compat"))
def test_real_pinned_gem_schema_and_quantizer_in_isolated_process(gem_source, tmp_path):
    # Synthetic protobuf and wire words only; never open a real recording.
    root = Path(__file__).resolve().parents[1]
    compat = root / "data/replay-pilot-2026-10-22/compat-v1"
    pythonpath = [str(root / "src")]
    if gem_source == "rebuilt_compat":
        compat = tmp_path / "compat-v1"
        subprocess.run(
            [sys.executable, str(root / "scripts/build_replay_compat.py"), "--output", str(compat)],
            check=True,
        )
    if gem_source != "installed":
        parser_path = compat / "gem/parser.py"
        if (
            gem_source == "recorded_compat"
            and not parser_path.exists()
            and not parser_path.is_symlink()
        ):
            pytest.skip("Local recorded compat-v1 is absent; installed Gem is tested separately")
        assert parser_path.is_file(), "Recorded compat-v1 parser is not a file"
        pythonpath.insert(0, str(compat))
    program = r"""
import hashlib
import sys
from importlib import metadata
from pathlib import Path
from google.protobuf.internal.encoder import _VarintBytes
from gem.binary.reader import BitReader
from gem.parser import ReplayParser
from gem.proto.demo_pb2 import CDemoSendTables
from gem.proto.netmessages_pb2 import CSVCMsg_FlattenedSerializer, CSVCMsg_ServerInfo
import gem.parser as parser_module
from dota_items.sources.review_study_decoder import build_first_parser, decoder_evidence

if sys.argv[1] == 'installed':
    distribution = metadata.distribution('gem-dota')
    assert distribution.version == '0.10.0'
    expected_parser = Path(distribution.locate_file('gem/parser.py')).resolve()
else:
    assert sys.argv[1] in ('recorded_compat', 'rebuilt_compat')
    expected_parser = Path(sys.argv[2]).resolve() / 'gem/parser.py'
assert Path(parser_module.__file__).resolve() == expected_parser
originals = (ReplayParser._on_send_tables, ReplayParser._on_server_info,
             parser_module.parse_send_tables, parser_module.EntityManager)
message = CSVCMsg_FlattenedSerializer()
message.symbols.extend(['CDOTA_BaseNPC', 'm_flMana', 'float32', 'm_flMaxMana'])
serializer = message.serializers.add(serializer_name_sym=0, serializer_version=0)
for index in (1, 3):
    serializer.fields_index.append(len(message.fields))
    message.fields.add(var_name_sym=index, var_type_sym=2, bit_count=20, high_value=65536)
inner = message.SerializeToString(deterministic=True)
send_tables = CDemoSendTables(data=_VarintBytes(len(inner)) + inner)
payload = send_tables.SerializeToString(deterministic=True)
server = CSVCMsg_ServerInfo(game_dir='/game/dota_v6999/dota', max_classes=512)
expected_server_sha = hashlib.sha256(server.SerializeToString(deterministic=True)).hexdigest()
unsupported = CSVCMsg_ServerInfo(game_dir='/game/dota_v7000/dota', max_classes=512)
try:
    build_first_parser(ReplayParser)(b'')._on_server_info(unsupported)
except ValueError as exc:
    assert 'Unaudited ServerInfo game build' in str(exc)
else:
    raise AssertionError("Accepted unaudited native build")
old, new = ReplayParser(b''), build_first_parser(ReplayParser)(b'')
for parser in (old, new):
    parser._on_server_info(server)
    parser._on_send_tables(payload)
    assert parser.game_build == 6999
assert new.schema_game_build == 6999
evidence = decoder_evidence(new)
assert evidence['server_info_sha256'] == expected_server_sha
assert evidence['send_tables_sha256'] == hashlib.sha256(payload).hexdigest()
for a, b in zip(old.entity_manager.serializers['CDOTA_BaseNPC'].fields,
                new.entity_manager.serializers['CDOTA_BaseNPC'].fields, strict=True):
    assert a.bit_count == b.bit_count == 20
    assert a.high_value == 8192 and b.high_value == 65536
    assert a.low_value is None and b.low_value is None
    for word in (0, 1, 9072, (1 << 20) - 1):
        wire = word.to_bytes(3, 'little')
        x, y = a.decoder(BitReader(wire)), b.decoder(BitReader(wire))
        assert abs(y - x * 8) < 1e-9
        assert abs(y - 65536 * word / ((1 << 20) - 1)) < 1e-9
# The base and its global decoder functions are untouched even after construction.
assert originals == (ReplayParser._on_send_tables, ReplayParser._on_server_info,
                     parser_module.parse_send_tables, parser_module.EntityManager)
fresh = ReplayParser(b'')
fresh._on_server_info(server)
fresh._on_send_tables(payload)
assert fresh.entity_manager.serializers['CDOTA_BaseNPC'].fields[0].high_value == 8192
assert decoder_evidence(new) == evidence
"""
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join(pythonpath),
        PYTHONDONTWRITEBYTECODE="1",
    )
    result = subprocess.run(
        [sys.executable, "-c", program, gem_source, str(compat)],
        cwd=tmp_path,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
