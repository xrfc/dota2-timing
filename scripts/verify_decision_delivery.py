"""Verify a pinned, invented-only public delivery in an otherwise empty directory."""

import argparse
import json
import os
import subprocess
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
# Manifest bytes and the independently pinned set of paths and command labels.
EDITIONS = {
    "002": (
        "decision-progression-20261215-002",
        "5775fa75332d5b68190eeae1b9c3d71d5a65d2a5de0185aa9f916d008e5375e9",
        "51ba488c9ef6288d96678053e58e6a3a2e2e4266853265f60c09aa838d5cae44",
    ),
    "003": (
        "decision-progression-20261216-003",
        "3adf91f770ddf1cfee3598b2c8db186b31f3d673b0c873a8bc9d8e08b73dd1af",
        "4b4c4cade7d822d8b38a8cf6cc818ece610a737466b29b400a31cf5f68ae4d31",
    ),
    "004": (
        "decision-progression-20261216-004",
        "2c72d0d10e94da3291f76594180f65c1792a8e402baa14b3599b2172dc18cf56",
        "a153a534ebff0dc6785a1e49b6845a8c5f32ccc61b22f77b6ade2960a75b3286",
    ),
    "005": (
        "decision-progression-20261216-005",
        "92518fd5660e33d55380b072bc30827f7e87b69cf934ab5837ae5b8837a59411",
        "a153a534ebff0dc6785a1e49b6845a8c5f32ccc61b22f77b6ade2960a75b3286",
    ),
    "006": (
        "decision-progression-20261216-006",
        "23ea7822fe94c52646e1987542213d2846de037feb49c143320823b4a6a7d2cf",
        "a153a534ebff0dc6785a1e49b6845a8c5f32ccc61b22f77b6ade2960a75b3286",
    ),
    "007": (
        "decision-progression-20261216-007",
        "a9f3d833e62c56cfef5dfe191e68658ef76b7550b4518aa616747617d93620a1",
        "5daf4d9e0e845aa513dc44d8dde421f934ba00185590aeb550dbca207fb040ab",
    ),
}
FILES = ("sources", "inputs", "outputs")
LABEL = "PYTHONPATH=src .venv/bin/python -B -S scripts/review_casebook.py "
# Never execute a shell command or arguments obtained from a manifest.
COMMANDS = (
    "center-audit",
    "continuous-audit",
    "continuous-trace",
    "continuous-trace --details",
    "evidence-audit",
    "feasibility-empty",
    "feasibility-empty --details",
    "feasibility-synthetic",
    "feasibility-synthetic --details",
    "match-audit",
    "match-audit --details",
)
COACHING = ("coaching-audit", "coaching-audit --details")
# Some registered tests also document the full checkout and require its
# separate fixtures. Restrict discovery only inside the exported directory.
PUBLIC_PYTEST = (
    b"[pytest]\npythonpath = src\ntestpaths = tests\n"
    b"python_files = test_decision_match*.py test_decision_cdp.py "
    b"test_decision_public_delivery.py\n"
)


def commands_for(edition):
    return COMMANDS + COACHING if edition == "007" else COMMANDS


class Mismatch(ValueError):
    """A public artifact differs from the registered scope or contents."""


def digest(data):
    return sha256(data).hexdigest()


def compare(name, data, expected):
    actual = digest(data)
    if actual == expected:
        return
    if digest(data.replace(b"\r\n", b"\n")) == expected:
        raise Mismatch(f"platform line endings (CRLF, expected LF): {name}")
    raise Mismatch(f"changed bytes: {name} expected={expected} actual={actual}")


def manifest(data, edition):
    directory, checksum, scope = EDITIONS[edition]
    body = json.loads(data)
    groups = (*FILES, "commands")
    metadata = {"schema", "purpose", "base", "code", "preregistration"}
    if edition == "007":
        metadata.add("coaching_preregistration")
    if (
        type(body) is not dict
        or set(body) != metadata.union(groups)
        or body["schema"] != "public-exercise-manifest/1"
        or body["purpose"] != "invented_only"
        or any(type(body[key]) is not dict for key in groups)
        or set(body["commands"]) != {LABEL + c for c in commands_for(edition)}
    ):
        raise Mismatch("changed manifest scope, purpose or commands")
    names = json.dumps({k: sorted(body[k]) for k in groups}, sort_keys=True, separators=(",", ":"))
    if digest(names.encode()) != scope:
        raise Mismatch("changed manifest path scope")
    # Before following any path (including Git revision names), verify every byte.
    compare(directory + "/manifest.json", data, checksum)
    return body


def local(root, name):
    path = root / name
    if path.resolve() != path or not path.is_relative_to(root):
        raise Mismatch(f"indirect path: {name}")
    if not path.is_file():
        raise Mismatch(f"missing file: {name}")
    return path.read_bytes()


def recorded(root, revision, name):
    result = subprocess.run(
        ["git", "--no-replace-objects", "cat-file", "blob", f"{revision}:{name}"],
        cwd=root,
        capture_output=True,
        timeout=30,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        raise Mismatch(f"missing recorded blob or commit: {revision}:{name}")
    return result.stdout


def prepare(body, directory, read):
    errors = []
    for section in FILES:
        passed = 0
        for name, expected in body[section].items():
            try:
                content = read(name)
                compare(name, content, expected)
            except Mismatch as error:
                errors.append(str(error))
                continue
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(content)
            passed += 1
        print(f"{section} {passed}/{len(body[section])}", flush=True)
    if errors:
        raise Mismatch("\n".join(errors))


def run(directory, *args):
    # The copy contains no checkout metadata, local config, private files or installed packages.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "PATH") if k in os.environ}
    env.update(
        PYTHONPATH="src",
        PYTHONUTF8="1",
        NO_PROXY="*",
        no_proxy="*",
        HOME=str(directory),
        TMPDIR=str(directory),
        TEMP=str(directory),
        TMP=str(directory),
    )
    result = subprocess.run(
        [sys.executable, "-B", "-S", *args],
        cwd=directory,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=180,
    )
    if result.returncode:
        error = result.stderr.decode("utf-8", "replace").splitlines()
        raise Mismatch(f"execution failed ({result.returncode}) {' '.join(args)}: {error[-1:]}")
    return result.stdout


def _bundle(copy, manifest_path, data, body, target):
    """Export only registered bytes from the verified copy. Never walk the checkout."""
    files = {}
    for group in FILES:
        for name, expected in body[group].items():
            content = local(copy, name)
            compare(name, content, expected)
            files[name] = content
    verifier = "scripts/verify_decision_delivery.py"
    files[verifier] = local(ROOT, verifier)
    files[manifest_path] = data
    files["START.txt"] = files[manifest_path.removesuffix("manifest.json") + "START.txt"]
    files["pytest.ini"] = PUBLIC_PYTEST
    buffer = BytesIO()
    # Use stored entries and a fixed date, without host-dependent compression or mtimes.
    with ZipFile(buffer, "w") as archive:
        for name, content in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    raw = buffer.getvalue()
    with target.open("xb") as stream:
        stream.write(raw)
    print(f"bundle {target} files={len(files)} sha256={digest(raw)}")


def verify(edition, use_recorded, root=ROOT, *, bundle=None):
    if bundle is not None and (edition != "007" or bundle.suffix.lower() != ".zip"):
        raise Mismatch("--bundle requires release 007 and a new .zip path")
    path = "docs/acceptance/" + EDITIONS[edition][0] + "/manifest.json"
    data = local(root, path)
    body = manifest(data, edition)
    commands = commands_for(edition)
    print(f"{sys.platform} python={sys.version.split()[0]} release={edition} code={body['code']}")

    def read(name):
        if use_recorded:
            return recorded(root, body["code"], name)
        return local(root, name)

    with TemporaryDirectory(prefix="public-review-") as folder:
        copy = Path(folder).resolve()
        prepare(body, copy, read)
        for args in commands:
            output = run(copy, "scripts/review_casebook.py", *args.split())
            compare(args, output, body["commands"][LABEL + args])
            print(f"matched {args} {digest(output)}", flush=True)
        print(run(copy, "tests/test_decision_public_delivery.py").decode().strip())
        print(f"verified {len(commands)} commands and all three loopback routes")
        if bundle is not None:
            _bundle(copy, path, data, body, bundle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", choices=sorted(EDITIONS), default=max(EDITIONS))
    parser.add_argument(
        "--bundle",
        type=Path,
        metavar="NEW.zip",
        help="After verification, export a portable public copy of release 007 without overwriting",
    )
    parser.add_argument(
        "--recorded", action="store_true", help="Read public blobs at the pinned Git commit"
    )
    args = parser.parse_args()
    try:
        verify(args.release, args.recorded, bundle=args.bundle)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(f"verification failed on {sys.platform}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
