"""Verify a pinned, invented-only public delivery in an otherwise empty directory."""

import argparse
import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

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
        "decision-progression-20261220-007",
        "e5472a784bb78befa3f5323b9c6204550495e35346e88527111955d94e8e48ff",
        "ac10210c3c5bb698bcf0a5c6d0b1e18d082d7ca89f67a54eb8225fedf65663c5",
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
    if (
        type(body) is not dict
        or set(body) != metadata.union(groups)
        or body["schema"] != "public-exercise-manifest/1"
        or body["purpose"] != "invented_only"
        or any(type(body[key]) is not dict for key in groups)
        or set(body["commands"]) != {LABEL + c for c in COMMANDS}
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


def verify(edition, use_recorded, root=ROOT):
    path = "docs/acceptance/" + EDITIONS[edition][0] + "/manifest.json"
    body = manifest(local(root, path), edition)
    print(f"{sys.platform} python={sys.version.split()[0]} release={edition} code={body['code']}")

    def read(name):
        if use_recorded:
            return recorded(root, body["code"], name)
        return local(root, name)

    with TemporaryDirectory(prefix="public-review-") as folder:
        copy = Path(folder)
        prepare(body, copy, read)
        for args in COMMANDS:
            output = run(copy, "scripts/review_casebook.py", *args.split())
            compare(args, output, body["commands"][LABEL + args])
            print(f"matched {args} {digest(output)}", flush=True)
        print(run(copy, "tests/test_decision_public_delivery.py").decode().strip())
        print(f"verified {len(COMMANDS)} commands and all three loopback routes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", choices=sorted(EDITIONS), default=max(EDITIONS))
    parser.add_argument(
        "--recorded", action="store_true", help="Read public blobs at the pinned Git commit"
    )
    args = parser.parse_args()
    try:
        verify(args.release, args.recorded)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(f"verification failed on {sys.platform}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
