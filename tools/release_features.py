"""Capture observed user journeys and publish a confirmed release from immutable evidence."""

from contextlib import contextmanager
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile

from feature_evidence import (CATALOG, CURRENT, MEDIA, STORE, contract_hash, current_view, digest,
                              encode, model_request, preview, receipt_fields, validate_record, validate_trace)
from feature_registry import LEDGER, inspect_features, local_file, published_claims, read_json


def writable(root, relative):
    path = root / relative
    if path.resolve() != path or not path.is_relative_to(root) or ".git" in path.relative_to(root).parts:
        raise ValueError(f"unsafe output: {relative}")
    return path


@contextmanager
def publication_lock(root):
    # The kernel releases the lock if a publisher is interrupted. Keep the inode stable.
    cache = writable(root, ".harnessess")
    cache.mkdir(exist_ok=True)
    ignore = writable(root, ".harnessess/.gitignore")
    if not ignore.exists():
        replace(ignore, b"*\n")
    with writable(root, ".harnessess/publication.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def replace(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(data)
        except BaseException:
            stream.close()
            pending.unlink(missing_ok=True)
            raise
    try:
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def immutable(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "record"
        shutil.copytree(source, staged)
        try:
            staged.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
        # Identical concurrent captures can share the same immutable content.
        if {p.name:p.read_bytes() for p in destination.iterdir()} != {p.name:p.read_bytes() for p in source.iterdir()}:
            raise ValueError(f"immutable evidence collision: {destination}")


def capture(root, out, version, target, selection=(), verify_current=False):
    from verify_behavior import run_test
    report, flags, rows, runner = inspect_features(root, publication=verify_current)
    if report["status"] != "checked":
        raise ValueError(f"feature evidence requires checked inventory: {report}")
    if not (root / CATALOG).is_file():
        raise ValueError("upgrade the legacy ledger before capturing release evidence")
    keys = list(selection) or [key for key, row in rows.items() if row["state"] != "retired"]
    if any(key not in rows or rows[key]["state"] == "retired" for key in keys):
        raise ValueError("unknown or retired capture selection")
    if not version.strip() or not target.strip():
        raise ValueError("capture needs a build version and target")
    index = {"version":version, "target":target, "features":{}}
    requests = {}
    out.mkdir(parents=True, exist_ok=True)
    out = out.resolve()
    for key in keys:
        row = rows[key]
        with tempfile.TemporaryDirectory(prefix="feature-observations-") as tmp:
            base = Path(tmp).resolve(strict=True)
            artifact = base / "record"
            artifact.mkdir()
            states = {}
            for state, other in (("on","off"), ("off","on")):
                work = base / state
                work.mkdir()
                snapshot = base / "gates.json"
                snapshot.write_bytes(encode(dict(flags, **{key:state=="on"})))
                result = run_test([*runner, row["probe"], key], root, environment={
                    "HARNESS_GATE_SNAPSHOT":str(snapshot), "HARNESS_EVIDENCE_DIR":str(work),
                    "PYTHONUTF8": "1", "PYTHONIOENCODING":"utf-8"})
                lines = result.stdout.splitlines()
                if result.returncode or row[state] not in lines or row[other] in lines:
                    raise ValueError(f"{key} {state}: expected {row[state]!r}; observed:\n{result.stdout}\n{result.stderr or ''}")
                states[state] = read_json(local_file(work, "trace.json"))
                validate_trace(states[state])
                if state == "on":
                    for name in MEDIA:
                        if (work / name).exists():
                            shutil.copyfile(local_file(work, name), artifact / name)
            (artifact / "terminal.svg").write_bytes(preview(key, states))
            record = dict(feature=key, version=version, target=target, definition=row, contract=contract_hash(root,row,runner),
                          states=states, files={p.name:digest(p.read_bytes()) for p in artifact.iterdir()})
            raw = encode(record)
            (artifact / "record.json").write_bytes(raw)
            sha = digest(raw)
            validate_record(base, "record", key, sha, row, version, target, runner, root)
            immutable(artifact, writable(out, f"{key}/{sha}"))
            index["features"][key] = {"digest":sha}
            request = model_request(key, record, sha)
            if request:
                requests[key] = request
    if requests:
        index["model_requests"] = requests
    replace(writable(out, "bundle.json"), encode(index))
    print(f"PASS: {2*len(keys)} feature gate observations; candidate evidence: {out / 'bundle.json'}")
    for key in requests:
        print(f"PENDING: {key} model review; criterion and evidence are in bundle.json")
    return index


def event_receipt(path):
    event = read_json(path)
    dep, status = event["deployment"], event["deployment_status"]
    attestation = dep["payload"]["harnessess"]
    if status["state"] != "success" or status.get("environment", dep["environment"]) != dep["environment"]:
        raise ValueError("deployment is not a confirmed success for this environment")
    if not re.fullmatch(r"[0-9a-f]{40,64}", dep["sha"]):
        raise ValueError("deployment has no immutable source revision")
    receipt = dict(status="success", target=dep["environment"], version=dep["sha"],
                   reference=status.get("log_url") or dep["url"], features=attestation["features"])
    if "previous" in attestation:
        receipt["previous"] = attestation["previous"]
    return receipt


def publish(root, deployment, bundle, github_event=None, release_root=None):
    report, flags, rows, runner = inspect_features(root, publication=False)
    if report["status"] != "checked":
        raise ValueError(f"cannot publish: {report}")
    receipt = event_receipt(github_event) if github_event else read_json(deployment)
    receipt_fields(receipt)
    bundle = bundle.resolve(strict=True)
    index = read_json(local_file(bundle, "bundle.json"))
    if not isinstance(index, dict) or (index.get("version"), index.get("target")) != (receipt["version"],receipt["target"]):
        raise ValueError("candidate and deployment version/target differ")
    release = release_root.resolve(strict=True) if release_root else root
    if release_root:
        revision = subprocess.check_output(["git", "-C", str(release), "rev-parse", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(release), "status", "--porcelain"], text=True)
        if revision != receipt["version"] or dirty:
            raise ValueError("release source must be a clean checkout of the deployed revision")
    release_report, release_flags, release_rows, release_runner = inspect_features(release, publication=False)
    if release_report["status"] != "checked":
        raise ValueError(f"invalid deployment source: {release_report}")
    current_view(release, release_rows, release_flags, release_runner, receipt, evidence_root=bundle)
    requests = index.get("model_requests", {})
    if not isinstance(requests, dict) or not isinstance(index.get("features"), dict) or requests.keys() - index["features"].keys():
        raise ValueError("invalid model review request index")
    for key, info in receipt["features"].items():
        if index.get("features", {}).get(key) != {"digest":info["digest"]}:
            raise ValueError(f"{key}: deployment review did not select this captured artifact")
        sha = info["digest"]
        record = read_json(local_file(bundle, f"{key}/{sha}/record.json"))
        expected_request = model_request(key, record, sha)
        if requests.get(key) != expected_request or (key in requests and expected_request is None):
            raise ValueError(f"{key}: model review request differs from the captured criterion or artifacts")
    for name, line, key in published_claims(root):
        if key not in receipt["features"]:
            raise ValueError(f"{name}:{line}: {key} has no confirmed deployment")
    destination = writable(root, CURRENT)
    page = writable(root, LEDGER)
    with publication_lock(root):
        previous = read_json(local_file(root, CURRENT))
        if receipt != previous and receipt.get("previous") != (digest(encode(previous)) if previous else None):
            raise ValueError("release changed: bind previous to the current receipt digest")
        for key, info in receipt["features"].items():
            prefix = f"{key}/{info['digest']}"
            # Only copy validated files; ignore all other probe or external bundle output.
            record = read_json(local_file(bundle, prefix + "/record.json"))
            with tempfile.TemporaryDirectory() as temp:
                staging = Path(temp)
                for name in [*record["files"], "record.json"]:
                    shutil.copyfile(local_file(bundle, f"{prefix}/{name}"), staging / name)
                immutable(staging, writable(root, f"{STORE}/{prefix}"))
        # Revalidate the saved bytes before switching the published inventory.
        view, _ = current_view(root, rows, flags, runner, receipt)
        old = page.read_bytes()
        replace(page, view.encode())
        try:
            replace(destination, encode(receipt))
        except BaseException:
            replace(page, old)
            raise
    print(f"Current receipt digest: {digest(encode(receipt))}")
    print(f"Published {len(receipt['features'])} current features for {receipt['target']} / {receipt['version']}")


def refresh(root):
    report, flags, rows, runner = inspect_features(root, publication=False)
    if report["status"] != "checked":
        raise ValueError(f"cannot refresh: {report}")
    with publication_lock(root):
        receipt = read_json(local_file(root, CURRENT))
        view, _ = current_view(root, rows, flags, runner, receipt)
        replace(writable(root, LEDGER), view.encode())
