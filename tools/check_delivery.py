"""Verify the scope, confirmation and regression evidence of a single delivery."""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # Calling the standalone tool should not add files to the target project.
from verify_behavior import catalog, commit, compare, content, git, inside, run_scenario


DIRECTORY = "docs/exec-plans/changes"
RISKS = {"data-migration", "public-api", "permissions", "prior-promise"}


def strings(obj, key):
    values = obj.get(key, [])
    if not isinstance(values, list) or not all(content(s) for s in values) or len(set(values)) != len(values):
        raise ValueError(f"{key}: expected a list of distinct names")
    return values


def citation(root, item, receipt):
    if not isinstance(item, dict) or not content(item.get("quote")):
        raise ValueError("supply a source file and its exact quote")
    source = inside(root, item.get("file"))
    if source == receipt or not source.is_file() or item["quote"] not in source.read_text(encoding="utf-8-sig").splitlines():
        raise ValueError(f"source must contain the cited line: {source}")
    return {"file": source.relative_to(root).as_posix(), "quote": item["quote"]}


def check(root, path, mode, base=None, pr_base=None):
    receipt = inside(root, path)
    data = json.loads(receipt.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("type") not in ("bugfix", "change") or not content(data.get("work_item")):
        raise ValueError(f"{path}: supply work_item and type (bugfix or change)")
    fix = data["type"] == "bugfix"
    features = strings(data, "features")
    if features and mode == "verify":
        from feature_registry import inspect_features
        report, _, entries, _ = inspect_features(root)
        if report["status"] == "skipped":
            print("Feature audit: skipped")
        elif report["status"] != "checked":
            raise ValueError(f"{path}: feature audit {report['status']}: {report['errors']}")
        elif any(key not in entries or entries[key]["state"] == "retired" for key in features):
            raise ValueError(f"{path}: unknown or retired feature in delivery: {features}")
    if "working_baseline_file" in data:
        snapshot = data["working_baseline_file"]
        if (not isinstance(snapshot, dict) or set(snapshot) != {"commit", "path", "snapshot", "sha256"}
                or not all(content(value) for value in snapshot.values())
                or snapshot["commit"] != data.get("base")
                or not re.fullmatch(r"[0-9a-f]{64}", snapshot["sha256"])):
            raise ValueError("working_baseline_file needs the pinned base, paths and a SHA-256 fingerprint")
    risks = strings(data, "risks")
    if set(risks) - RISKS:
        raise ValueError(f"{path}: unknown risk, choose from {sorted(RISKS)}")
    changes, kept = strings(data, "change"), strings(data, "preserve")
    if (fix and not changes) or not (changes or kept) or set(changes) & set(kept):
        raise ValueError("link distinct change/preserve scenarios, including a change for a bugfix")
    records = catalog(root, check_files=mode == "verify")
    selected = {}
    for key in changes + kept:
        if key not in records:
            raise ValueError(f"unknown acceptance scenario: {key}")
        selected[key] = dict(records[key], kind="change" if key in changes else "preserve")
    failures = data.get("old_failure", {})
    if not isinstance(failures, dict) or any(k not in changes or "command" not in selected[k] or not content(v)
                                             for k, v in failures.items()):
        raise ValueError("old_failure must map automated change IDs to expected diagnostics")
    for key, message in failures.items():
        selected[key]["old_failure"] = message
    if risks:
        review_scope(root, receipt, data, risks, selected, mode)
    if mode == "verify":
        if "base" in data:
            pinned = data["base"]
            if not isinstance(pinned, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", pinned):
                raise ValueError("base must be a full Git commit ID")
            base = commit(root, pinned)
            git(root, "merge-base", "--is-ancestor", base, "HEAD")
            if pr_base and git(root, "merge-base", pr_base, base).strip() == base:
                # A bug already fixed on the PR target cannot be claimed again using older history.
                base = pr_base
        verify_cases(root, receipt, data, selected, base)
    labels = ({"bugfix"} if fix else set()) | ({"high-impact"} if risks else set())
    if features:
        labels.add("feature")
    return data["work_item"].casefold(), labels


def review_scope(root, receipt, data, risks, selected, mode):
    decisions = data.get("decisions")
    if not isinstance(decisions, list) or not decisions:
        raise ValueError("high-impact work needs source-backed decisions")
    # Bind the human's agreement to behavior and observation, not later implementation diagnostics.
    scenario_fields = ("kind", "basis", "expect", "command", "manual", "gap", "entry")
    scenarios = {key: {k: row[k] for k in scenario_fields if k in row} for key, row in selected.items()}
    scope = {"work_item": data["work_item"], "type": data["type"], "risks": sorted(risks), "decisions": [],
             "scenarios": scenarios}
    if data.get("features"):
        scope["features"] = sorted(data["features"])
    covered = set()
    for item in decisions:
        source = citation(root, item, receipt)
        covers = strings(item, "covers")
        if not content(item.get("decision")) or not covers or set(covers) - selected.keys():
            raise ValueError("each decision must describe the choice and link its scenario IDs")
        scope["decisions"].append(dict(source, decision=item["decision"], covers=sorted(covers)))
        covered.update(covers)
    if covered != selected.keys():
        raise ValueError("every selected scenario must have a decision source")
    if len({row["kind"] for row in selected.values()}) < 2:
        if not content(data.get("scope_note")):
            raise ValueError("scope_note: explain why only change or only preserve applies")
        scope["scope_note"] = data["scope_note"]
    serialized = json.dumps(scope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    stamp = hashlib.sha256(serialized.encode()).hexdigest()[:16]
    print(f"Work: {data['work_item']} | risks: {', '.join(sorted(risks))}")
    for item in scope["decisions"]:
        print(f"Decision: {item['decision']} <- {item['file']} | {item['quote']} -> {', '.join(item['covers'])}")
    for key, row in scenarios.items():
        method = row.get("command") or row["manual"]
        print(f"{row['kind']} {key}: {row['expect']} | basis: {row['basis']} | observe: {method}")
        if "entry" in row:
            entry = row["entry"]
            print(f"Entry: {entry['via']}")
            if "output_line" in entry:
                print(f"Run: {entry.get('command', method)} | expect output: {entry['output_line']}")
        if "gap" in row:
            print("Manual gap: " + row["gap"])
    if "scope_note" in scope:
        print("Scope: " + scope["scope_note"])
    print("Scope ID: " + stamp)
    if mode == "preview":
        return
    confirmation = data.get("confirmation")
    if not isinstance(confirmation, dict) or not all(content(confirmation.get(k)) for k in ("by", "reference")):
        raise ValueError("missing explicit human confirmation with author and original reference")
    proof = citation(root, confirmation, receipt)
    reply = proof["quote"]
    inline = reply in (f"确认 {stamp}", f"Approve {stamp}")
    # A short affirmative reply can also be archived directly below the scope shown in that exchange.
    plain = reply in ("确认", "同意按清单实施", "可以，按清单实施", "Approved")
    source = inside(root, proof["file"]).read_text(encoding="utf-8-sig").splitlines()
    paired = any(first == "Scope ID: " + stamp and second == reply for first, second in zip(source, source[1:]))
    if not inline and not (plain and paired):
        raise ValueError("confirmation does not approve the current scope")
    print(f"Confirmed: {confirmation['by']} | {confirmation['reference']}")


def verify_cases(root, receipt, data, selected, base):
    automated = {}
    for key, row in selected.items():
        if "manual" in row:
            evidence = data.get("manual_evidence", {})
            if not isinstance(evidence, dict):
                raise ValueError("manual_evidence must map scenario IDs to observations")
            proof = citation(root, evidence.get(key), receipt)
            print(f"MANUAL {key}: {row['manual']} | observed: {proof['file']}: {proof['quote']} | gap: {row['gap']}")
        else:
            automated[key] = row
    if not automated:
        print("MANUAL ONLY: no automated evidence for this delivery")
        return
    if base:
        compare(root, automated, base, list(automated), data.get("working_baseline_file"))
        return
    if not content(data.get("baseline_gap")):
        raise ValueError("provide --base for comparison, or baseline_gap when no historical baseline exists")
    print(f"CURRENT ONLY | baseline gap: {data['baseline_gap']}")
    for key, row in automated.items():
        result = run_scenario(row, root)
        if result.returncode:
            raise ValueError(f"{key}: current command failed\n{result.stdout}")


def changed_receipts(root, ref):
    args = ("diff", "--relative", "--name-only", "-z", "--diff-filter=AM", "--no-renames", ref) if ref else (
        "ls-files", "-z")
    names = git(root, *args, "--", DIRECTORY).split("\0")
    names += git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", DIRECTORY).split("\0")
    return sorted({name for name in names if name.endswith(".json")})


def metadata_labels(labels):
    names = {item["name"].lower() for item in labels}
    return (names & {"bugfix", "high-impact", "feature"}) | ({"feature"} if "enhancement" in names else set())


def ci(root, event, linked, required, base_override):
    pr = event.get("pull_request", {})
    requirements = set(required) | metadata_labels(pr.get("labels", []))
    raw_base = base_override or pr.get("base", {}).get("sha") or event.get("before")
    base = commit(root, raw_base) if raw_base and raw_base.strip("0") else None
    if not base and (pr or (required and not event.get("after"))):
        raise ValueError("CI needs a comparison base to find this delivery. Supply --base.")
    if not base and event.get("after") and event.get("commits") == [] and not requirements:
        print("New ref with no delivered commits.")
        return
    if not base and not pr and event.get("after") and event.get("commits"):
        # On a new branch GitHub sends an all-zero before. Compare to the first pushed commit's parent.
        first = commit(root, event["commits"][0]["id"])
        parents = git(root, "rev-list", "--parents", "-n", "1", first).split()[1:]
        base = parents[0] if parents else None
    if not base and not event.get("after") and not requirements and not linked:
        print("No delivery range supplied. Use verify to replay a specific record.")
        return
    paths = changed_receipts(root, base)
    deliveries = {path: check(root, path, "verify", base, pr_base=base if pr else None) for path in paths}
    candidates = deliveries.values()
    if pr and requirements:
        # A labeled PR must point to its own record, or close the issue named by the record.
        items = {key.casefold() for key in linked}
        items.add((event["repository"]["full_name"] + "#" + str(pr["number"])).casefold())
        body = (pr.get("body") or "").splitlines()
        candidates = [d for path, d in deliveries.items() if d[0] in items or f"Harness-Delivery: {path}" in body]
    if requirements and not any(requirements <= labels for _, labels in candidates):
        raise ValueError("marked work requires a matching delivery record in this change: " + ", ".join(sorted(requirements)))
    for issue, labels in linked.items():
        if labels and not any(item == issue.casefold() and labels <= found for item, found in deliveries.values()):
            raise ValueError(f"marked issue {issue} requires a matching delivery record")
    print(f"Verified {len(paths)} changed delivery record(s)")


def linked_requirements(path):
    """Read gh api graphql --paginate --slurp output, produced with read-only PR metadata."""
    result = {}
    for page in json.loads(path.read_text(encoding="utf-8-sig")):
        refs = page["data"]["repository"]["pullRequest"]["closingIssuesReferences"]
        for issue in refs["nodes"]:
            labels = issue["labels"]
            if len(labels["nodes"]) != labels["totalCount"]:
                raise ValueError(f"could not inspect all labels for issue #{issue['number']}")
            name = issue["repository"]["nameWithOwner"] + "#" + str(issue["number"])
            result[name] = metadata_labels(labels["nodes"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("preview", "plan", "verify"):
        group = modes.add_parser(name)
        group.add_argument("receipt", help="repository-relative delivery JSON")
        if name == "verify":
            group.add_argument("--base")
    pipeline = modes.add_parser("ci")
    pipeline.add_argument("--event-file", type=Path, default=os.environ.get("GITHUB_EVENT_PATH"))
    pipeline.add_argument("--linked-issues", type=Path)
    pipeline.add_argument("--require", choices=("bugfix", "high-impact", "feature"), action="append", default=[])
    pipeline.add_argument("--base")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        from feature_registry import require_capability
        require_capability("delivery-check")
        if args.mode == "ci":
            event = json.loads(args.event_file.read_text(encoding="utf-8-sig")) if args.event_file else {}
            linked = linked_requirements(args.linked_issues) if args.linked_issues else {}
            ci(root, event, linked, args.require, args.base)
        else:
            check(root, args.receipt, args.mode, getattr(args, "base", None))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        parser.exit(1, f"delivery: {exc}\n")


if __name__ == "__main__":
    main()
