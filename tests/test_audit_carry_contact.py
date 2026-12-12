"""Contact protocol auditing and immutable publication with synthetic descriptors."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from scripts import audit_carry_contact as audit

protobuf = pytest.importorskip("google.protobuf.descriptor_pb2")
FIELD = protobuf.FieldDescriptorProto
ENDPOINT = "lane.Envelope.Damage"
FILE = "game/lane.proto"


def descriptor(package="lane", filename=FILE):
    proto = protobuf.FileDescriptorProto(name=filename, package=package, syntax="proto2")
    envelope = proto.message_type.add(name="Envelope")
    damage = envelope.nested_type.add(name="Damage")
    damage.field.add(name="health", number=1, type=FIELD.TYPE_UINT32, label=FIELD.LABEL_OPTIONAL)
    envelope.field.add(
        name="events",
        number=1,
        type=FIELD.TYPE_MESSAGE,
        label=FIELD.LABEL_REPEATED,
        type_name=f".{package}.Envelope.Damage",
    )
    return proto


def inventory(*protos):
    return audit.descriptor_inventory({p.name: p.SerializeToString() for p in protos})


def expectation(inv):
    return {ENDPOINT: inv["messages"][ENDPOINT]["wire_sha256"]}


def test_nested_endpoint_fields_are_qualified_and_distinct_between_packages():
    lane = descriptor()
    other = descriptor("shop", "shop.proto")
    result = inventory(lane, other)
    assert result == inventory(other, lane)
    messages = result["messages"]
    assert set(messages) == {"lane.Envelope", ENDPOINT, "shop.Envelope", "shop.Envelope.Damage"}
    actual = messages[ENDPOINT]
    assert actual["file"] == FILE
    assert len(bytes.fromhex(actual["wire_sha256"])) == hashlib.sha256().digest_size
    [row] = actual["fields"]
    assert row["name"] == "health" and row["number"] == 1
    assert set(row) >= {"label", "type", "type_name"}
    parent_field = messages["lane.Envelope"]["fields"][0]
    assert parent_field["type_name"].lstrip(".") == ENDPOINT


@pytest.mark.parametrize(
    "change",
    [
        "add_unrecognized",
        "add_attack_record",
        "change_number",
        "change_wire_type",
        "change_label",
        "remove_endpoint",
    ],
)
def test_drift_in_registered_endpoint_blocks_absence_claim(change):
    old = descriptor()
    known = expectation(inventory(old))
    changed = descriptor()
    envelope = changed.message_type[0]
    damage = envelope.nested_type[0]
    if change in ("add_unrecognized", "add_attack_record"):
        name = "future_flag" if change == "add_unrecognized" else "attack_record_id"
        damage.field.add(name=name, number=8, type=FIELD.TYPE_UINT32, label=FIELD.LABEL_OPTIONAL)
    elif change == "change_number":
        damage.field[0].number = 8
    elif change == "change_wire_type":
        damage.field[0].type = FIELD.TYPE_BYTES
    elif change == "change_label":
        damage.field[0].label = FIELD.LABEL_REPEATED
    elif change == "remove_endpoint":
        del envelope.nested_type[:]
        del envelope.field[:]
    inspected = audit.inspect_inventory(inventory(changed), known, [ENDPOINT])
    assert inspected["status"] == "review_required"
    key = "missing_messages" if change == "remove_endpoint" else "changed_messages"
    assert ENDPOINT in inspected[key]
    if change == "add_attack_record":
        assert "attack_record_id" in inspected["endpoint_identity_fields"][ENDPOINT]


def test_registered_unchanged_endpoint_can_confirm_absence():
    inv = inventory(descriptor())
    summary = audit.inspect_inventory(inv, expectation(inv), [ENDPOINT])
    assert summary["status"] == "absence_verified"
    assert not summary["missing_messages"] and not summary["changed_messages"]
    assert summary["endpoint_identity_field_count"] == 0


def test_missing_check_is_read_only_and_existing_report_cannot_be_overwritten(tmp_path):
    output = tmp_path / "protocol-report.json"
    original = {"schema": "synthetic/1", "status": "absence_verified"}
    changed = {"schema": "synthetic/1", "status": "schema_changed"}
    with pytest.raises((ValueError, OSError)):
        audit.publish(original, output, verify=True)
    assert not list(tmp_path.iterdir())
    audit.publish(original, output)
    audit.publish(original, output, verify=True)
    before = {f.relative_to(tmp_path): f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    assert before
    with pytest.raises((ValueError, OSError)):
        audit.publish(changed, output, verify=True)
    with pytest.raises((ValueError, OSError)):
        audit.publish(changed, output)
    after = {f.relative_to(tmp_path): f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    assert after == before


def test_malformed_output_is_never_repaired_in_verify_mode(tmp_path):
    output = tmp_path / "output.json"
    output.write_bytes(b'{"partial":')
    with pytest.raises((ValueError, OSError)):
        audit.publish({"complete": True}, output, verify=True)
    assert output.read_bytes() == b'{"partial":'
    assert list(tmp_path.iterdir()) == [output]


def test_verify_with_missing_parent_leaves_directories_untouched(tmp_path):
    output = tmp_path / "missing" / "report.json"
    with pytest.raises((ValueError, FileNotFoundError)):
        audit.publish({"complete": True}, output, verify=True)
    assert not (tmp_path / "missing").exists()


def test_racing_different_reports_publish_one_complete_version(tmp_path):
    output = tmp_path / "report.json"
    reports = [
        {"source": "first", "messages": list(range(200))},
        {"source": "second", "messages": list(range(200, 400))},
    ]
    barrier = Barrier(2)

    def write(row):
        barrier.wait(timeout=10)
        try:
            audit.publish(row, output)
        except FileExistsError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        won = list(pool.map(write, reports))
    assert sum(won) == 1
    audit.publish(reports[won.index(True)], output, verify=True)
    assert list(tmp_path.iterdir()) == [output]
