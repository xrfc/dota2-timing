"""Hash-bound research artifacts and bounded publication; no workflow imports."""

import ast
import hashlib
import importlib.util
from pathlib import Path

from dota_items.contracts.review_study import LIMITS
from dota_items.data.review_study_registry import atomic, canonical, load, storage_bytes
from dota_items.storage import file_hash

REPOSITORY = Path(__file__).resolve().parents[3]
ACCOUNTING_RESERVE = 2 * 1024**2


def source_closure(module_names):
    """Fingerprint all statically imported in-repository Python modules.

    Include package initializers and imports inside functions/TYPE_CHECKING too.
    External dependencies are pinned separately by the execution receipt.
    """
    pending, result, visited = list(module_names), {}, set()
    while pending:
        name = pending.pop()
        if name in visited or not name.startswith("dota_items"):
            continue
        visited.add(name)
        path = REPOSITORY / "src" / (name.replace(".", "/") + ".py")
        is_package = False
        if not path.is_file():
            path = path.with_suffix("") / "__init__.py"
            is_package = True
        if not path.is_file():
            continue
        result[path.relative_to(REPOSITORY).as_posix()] = file_hash(path)
        parts = name.split(".")
        pending.extend(".".join(parts[:index]) for index in range(1, len(parts)))
        package = name if is_package else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                pending.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    base = importlib.util.resolve_name("." * node.level + base, package)
                pending.append(base)
                pending.extend(base + "." + alias.name for alias in node.names)
    return dict(sorted(result.items()))


def verified_reference(reference, root=None):
    if type(reference) is not dict or not isinstance(reference.get("path"), str):
        raise ValueError("Research artifact reference is missing")
    path = Path(reference["path"])
    if root is not None:
        root = Path(root).resolve()
        if not path.is_absolute():
            path = root / path
        if not path.resolve().is_relative_to(root):
            raise ValueError("Research artifact escapes its registered root")
        current = path
        while current != root and current != current.parent:
            if current.is_symlink():
                raise ValueError("Research artifacts must not use symlinks")
            current = current.parent
    if not path.is_file() or file_hash(path) != reference.get("sha256"):
        raise ValueError("Research artifact SHA-256 mismatch")
    return path


def reference(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": file_hash(path)}


def require_pilot(root, registry):
    receipt = load(verified_reference(registry.get("pilot"), root))
    if (
        receipt.get("schema") != "review-study-pilot/1"
        or receipt.get("accepted") is not True
        or receipt.get("protocol_sha256") != registry["protocol_sha256"]
        or receipt.get("matches") != LIMITS["pilot_matches"]
        or len(receipt.get("prepared", {})) != LIMITS["pilot_matches"]
    ):
        raise ValueError("Full collection requires an accepted thirty-match pilot")
    for mid, ref in receipt["prepared"].items():
        item = registry["matches"].get(mid, {})
        if item.get("partition") != "development" or item.get("prepared") != ref:
            raise ValueError("Pilot preparation binding changed")
        verified_reference(ref, root)
    return receipt


def write_json_bounded(root, path, value, *, immutable=True):
    data = canonical(value)
    available = LIMITS["derived_bytes"] - storage_bytes(root)["derived_bytes"]
    if 2 * len(data) + ACCOUNTING_RESERVE > available:
        raise ValueError("Research derived storage exhausted before publication")
    atomic(path, value, immutable=immutable)
    return {"path": str(Path(path).resolve()), "sha256": hashlib.sha256(data).hexdigest()}


class BoundedSink:
    """A compressed writer's byte budget includes bytes written before failure."""

    def __init__(self, stream, limit):
        self.stream, self.limit, self.written = stream, limit, 0

    def write(self, data):
        if len(data) > self.limit - self.written:
            raise ValueError("Research derived storage exhausted while capturing")
        count = self.stream.write(data)
        self.written += count
        return count

    def flush(self):
        self.stream.flush()

    def tell(self):
        return self.written
