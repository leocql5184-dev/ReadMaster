"""Read the release ledger and its shipping configuration without executing project code."""

import json
from pathlib import Path
import re


POLICY = "tools/feature-audit.json"
LEDGER = "docs/FEATURES.md"
HEADER = "| ID | 功能 | 状态 | 验收脚本 | 开启时的结果 | 关闭时的结果 |"
KEY = re.compile(r"[a-z][a-z0-9._-]*")


def local_file(root, name):
    if not isinstance(name, str) or not name or "\\" in name or ":" in name:
        raise ValueError(f"invalid repository file: {name!r}")
    relative = Path(name)
    path = root / relative
    if (relative.is_absolute() or ".." in relative.parts or any(part.casefold() == ".git" for part in relative.parts)
            or not path.is_relative_to(root) or path.resolve() != path or not path.is_file()):
        raise ValueError(f"missing or unsafe repository file: {name}")
    return path


def read_json(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"{path.name}: duplicate key {key}")
            obj[key] = value
        return obj
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def gate_values(path):
    flags = read_json(path)
    if not isinstance(flags, dict):
        raise ValueError(f"{path.name}: expected an object of boolean gates")
    for key, value in flags.items():
        if not KEY.fullmatch(key) or type(value) is not bool:
            raise ValueError(f"{path.name}: {key} requires a valid ID and a JSON boolean")
    return flags


def require_capability(key, source=None):
    source = source or Path(__file__).with_name("workflow-gates.json")
    if gate_values(source).get(key) is not True:
        raise ValueError(f"feature disabled: {key}")


def ledger_rows(body):
    begin, end = "<!-- harness-features -->", "<!-- /harness-features -->"
    lines = [s.strip() for s in body.splitlines()]
    if lines.count(begin) != 1 or lines.count(end) != 1:
        raise ValueError(f"{LEDGER}: expected one marked feature table")
    table = lines[lines.index(begin) + 1:lines.index(end)]
    if len(table) < 2 or table[0] != HEADER or not re.fullmatch(r"\|(?:\s*-{3,}\s*\|){6}", table[1]):
        raise ValueError(f"{LEDGER}: invalid feature table header")
    rows = {}
    for line in table[2:]:
        cells = [s.strip() for s in line.split("|")]
        if len(cells) != 8 or cells[0] or cells[-1] or not all(cells[1:-1]):
            raise ValueError(f"{LEDGER}: expected six non-empty columns: {line}")
        key, name, state, probe, on, off = cells[1:-1]
        if not KEY.fullmatch(key) or key in rows or state not in {"released", "development", "retired"} or on == off:
            raise ValueError(f"{LEDGER}: invalid or duplicate feature, state or observations: {key}")
        rows[key] = dict(name=name, state=state, probe=probe, on=on, off=off)
    return rows


def published_claims(root):
    """Only explicit, current release claims count. Ignore Markdown examples."""
    docs = root / "docs"
    pages = sorted(p for p in docs.rglob("*") if p.suffix.lower() == ".md" and not p.is_dir())
    if (root / "README.md").is_file():
        pages.append(root / "README.md")
    for path in pages:
        name = path.relative_to(root).as_posix()
        target = path.resolve(strict=True)
        boundary = root if name == "README.md" else docs
        if not target.is_relative_to(boundary) or not target.is_file() or ".git" in target.relative_to(root).parts:
            raise ValueError(f"unsafe document reference: {name}")
        raw = target.read_bytes()
        if b"<!-- released-feature:" not in raw:
            continue
        data = raw.decode("utf-8-sig")
        fence = ""
        for number, line in enumerate(data.splitlines(), start=1):
            marker = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
            if marker:
                if not fence:
                    fence = marker[1]
                elif marker[1].startswith(fence) and not marker[2].strip():
                    fence = ""
            elif not fence and line.strip().startswith("<!-- released-feature:"):
                match = re.fullmatch(r"<!-- released-feature:\s*([a-z][a-z0-9._-]*)\s*-->", line.strip())
                if not match:
                    raise ValueError(f"{name}:{number}: invalid released-feature declaration")
                yield name, number, match[1]


def inspect_features(root, publication=True):
    """Return a serializable summary plus inputs for the trusted behavior runner."""
    report = {"status": "not-configured", "released": 0, "errors": []}
    flags, rows, runner = {}, {}, []
    if not any((root / name).exists() or (root / name).is_symlink() for name in (POLICY, "tools/harness-suite.json")):
        candidate = root / LEDGER
        if (not candidate.is_file() or candidate.resolve() != candidate
                or not any(marker in candidate.read_text(encoding="utf-8-sig") for marker in
                           ("<!-- harness-features -->", "<!-- harness-current-release -->"))):
            return report, flags, rows, runner
    try:
        config = read_json(local_file(root, POLICY))
        if not isinstance(config, dict) or type(config.get("enabled")) is not bool:
            raise ValueError(f"{POLICY}: enabled must be a JSON boolean")
        if not config["enabled"]:
            report["status"] = "skipped"
            return report, flags, rows, runner
        if config.get("inventory") != "reviewed":
            raise ValueError(f"{POLICY}: inventory pending; reconcile existing product entries before sign-off")
        sources = config.get("sources")
        if not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources) or len(set(sources)) != len(sources):
            raise ValueError(f"{POLICY}: sources must list distinct runtime gate files")
        runner = config.get("runner", ["python"])
        if not isinstance(runner, list) or not runner or not all(isinstance(s, str) and s for s in runner):
            raise ValueError(f"{POLICY}: invalid probe runner")
        shared = config.get("shared", {})
        if not isinstance(shared, dict) or any(not KEY.fullmatch(k) or not isinstance(v, list)
                or len(v) < 2 or any(not isinstance(s, str) or s not in sources for s in v)
                or len(set(v)) != len(v) for k, v in shared.items()):
            raise ValueError(f"{POLICY}: invalid shared gate sources")
        locations = {}
        for source in sources:
            for key, value in gate_values(local_file(root, source)).items():
                locations.setdefault(key, set()).add(source)
                if key in flags and flags[key] != value:
                    report["errors"].append(f"{key}: shipping configurations disagree ({source})")
                flags[key] = value
        for key in shared.keys() | locations.keys():
            actual = locations.get(key, set())
            if (key in shared or len(actual) > 1) and actual != set(shared.get(key, [])):
                report["errors"].append(f"{key}: missing or undeclared shared gate source")
        from feature_evidence import CATALOG, CURRENT, catalog_rows, current_view
        page = local_file(root, LEDGER).read_text(encoding="utf-8-sig")
        modern = (root / CATALOG).exists() or (root / CURRENT).exists() or "<!-- harness-current-release -->" in page
        rows = catalog_rows(root) if modern else ledger_rows(page)
        for key, row in rows.items():
            if row["state"] == "retired":
                if flags.get(key):
                    report["errors"].append(f"{key}: retired gate is on")
                continue
            local_file(root, row["probe"])
            if row["state"] == "released":
                report["released"] += 1
            if key not in flags:
                report["errors"].append(f"{key}: missing runtime gate")
            elif row["state"] in {"released", "withdrawing"} and not flags[key]:
                report["errors"].append(f"{key}: released gate is off")
            elif row["state"] == "development" and flags[key]:
                report["errors"].append(f"{key}: development gate is on in the shipping configuration")
        report["errors"].extend(f"{key}: missing ledger entry" for key in sorted(flags.keys() - rows.keys()))
        for name, number, key in published_claims(root):
            if rows.get(key, {}).get("state") not in {"released", "withdrawing"}:
                report["errors"].append(f"{name}:{number}: {key} is documented as released without a released ledger entry")
        if modern and publication and not report["errors"]:
            receipt = read_json(local_file(root, CURRENT))
            view, reviews = current_view(root, rows, flags, runner, receipt)
            confirmed = set(receipt["features"]) if receipt else set()
            report["released"] = len(confirmed)
            report["awaiting_deployment"] = sorted(key for key in rows if rows[key]["state"] == "released" and key not in confirmed)
            for name, number, key in published_claims(root):
                if key not in confirmed:
                    report["errors"].append(f"{name}:{number}: {key} has no confirmed deployment")
            report["evidence_reviews"] = reviews
            if page != view:
                report["errors"].append("current feature view differs from the confirmed deployment; refresh the view")
        elif not modern:
            report["delivery_evidence"] = "legacy inventory; upgrade to verify current release evidence"
    except (ValueError, OSError, RuntimeError) as exc:
        report["errors"].append(str(exc))
    report["status"] = "failed" if report["errors"] else "checked"
    return report, flags, rows, runner
