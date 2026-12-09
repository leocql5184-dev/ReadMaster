"""Check the repository knowledge base using Python 3.9+ and its standard library."""

import argparse
import hashlib
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


REVIEW_PAGES = (
    "ARCHITECTURE.md",
    "docs/DESIGN.md",
    "docs/FRONTEND.md",
    "docs/PRODUCT_SENSE.md",
    "docs/QUALITY_SCORE.md",
    "docs/RELIABILITY.md",
    "docs/SECURITY.md",
    "docs/generated/db-schema.md",
    "docs/product-specs/index.md",
    "docs/product-specs/new-user-onboarding.md",
    "docs/references/design-system-reference-llms.txt",
    "docs/references/nixpacks-llms.txt",
    "docs/references/uv-llms.txt",
)
REQUIRED = (
    "AGENTS.md",
    "docs/design-docs/core-beliefs.md",
    "docs/design-docs/index.md",
    "docs/PLANS.md",
    "docs/FEATURES.md",
    "docs/exec-plans/tech-debt-tracker.md",
    *REVIEW_PAGES,
)
PLAN_DIRS = ("docs/exec-plans/active", "docs/exec-plans/completed")
SECTIONS = ("Progress", "Surprises & Discoveries", "Decision Log", "Outcomes & Retrospective")
STATUS = re.compile(r"^<!-- harness-status: (pending|grounded|not-applicable) -->[ \t]*$", re.M)
SOURCE = re.compile(r"^<!-- harness-source: ([a-f0-9]{64}) (.+?) -->$")
PLACEHOLDER = re.compile(r"(?:todo|tbd|fixme|n/?a|none|null|待补充|待填写|待定|待确认|占位|暂无|无|[.。…-]+)[。.!！]?", re.I)
# Repository navigation uses inline Markdown links, with <...> for paths with spaces.
LINK = re.compile(r"\]\(\s*(?:<([^>\n]+)>|((?:[^()\s]|\([^()\s]*\))+))(?:\s+[\"'][^\n]*?[\"'])?\s*\)")


def prose(text):
    """Keep line positions while ignoring fenced examples."""
    fence = ""
    lines = []
    for line in text.splitlines():
        delimiter = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if fence:
            if delimiter and delimiter[1].startswith(fence) and not delimiter[2].strip():
                fence = ""
            lines.append("")
        elif delimiter:
            fence = delimiter[1]
            lines.append("")
        else:
            lines.append(line)
    return "\n".join(lines)


def local_path(root, parent, name):
    candidate = (parent / name).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("path leaves the repository")
    return candidate


def fingerprint(path):
    """Keep text schema fingerprints stable across Git checkout line endings."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def substantive(line):
    value = line.strip(" \t\x60*[]")
    return bool(value and not PLACEHOLDER.fullmatch(value))


def check_status(body, original, optional):
    status = STATUS.findall(body)
    allowed = [["grounded"], ["not-applicable"]] if optional else [["grounded"]]
    if status not in allowed:
        return ["resolve harness-status and record its basis"]
    evidence = re.findall(r"^依据[：:][ \t]*([^\n]*)$", body, re.M)
    if not any(substantive(line) for line in evidence):
        return ["add a concrete source or rationale on an 依据： line"]
    if status == ["grounded"]:
        statements = (s.strip() for s in original.splitlines())
        if not any(not s.startswith(("#", "<!--", "依据：", "依据:", "\x60\x60\x60", "~~~"))
                   and substantive(s) for s in statements):
            return ["add the project facts supported by the cited evidence"]
    return []


def check_generated(root, body, ready):
    errors = []
    stamps = [line for line in body.splitlines() if line.startswith("<!-- harness-source:")]
    if ready and STATUS.findall(body) == ["grounded"] and not stamps:
        errors.append("a generated page needs source fingerprints")
    for stamp in stamps:
        entry = SOURCE.fullmatch(stamp)
        if not entry:
            errors.append("malformed source fingerprint")
            continue
        source = local_path(root, root, entry[2])
        if not source.is_file() or fingerprint(source) != entry[1]:
            errors.append(f"regenerate from {entry[2]}")
    return errors


def check_plan(body, archived):
    errors = []
    sections = dict(re.findall(r"^## ([^\n]+)\n(.*?)(?=^## |\Z)", body, re.M | re.S))
    for title in SECTIONS:
        if not sections.get(title, "").strip():
            errors.append(f"missing or empty plan section {title}")
    progress = sections.get("Progress", "")
    if not re.search(r"^\s*[-*] \[[ xX]\] \S", progress, re.M):
        errors.append("add progress checkboxes")
    if archived and re.search(r"^\s*[-*] \[ \]", progress, re.M):
        errors.append("archived plan still has unfinished progress")
    return errors


PUBLIC_REQUIRED = ("AGENTS.md", "README.md", "ARCHITECTURE.md", "docs/README.md",
                   "docs/FEATURES.md", "docs/RELEASES.md", "docs/ACCEPTANCE.md",
                   "docs/verification.md", "docs/product-specs/new-user-onboarding.md")


def check(root, ready, public=False):
    required = PUBLIC_REQUIRED if public else REQUIRED
    errors = []
    links = {}
    pages = {}
    docs = root / "docs"
    for directory in (() if public else PLAN_DIRS):
        if not local_path(root, root, directory).is_dir():
            errors.append(f"{directory}: missing directory")
    names = set(required)
    names.update(path.relative_to(root).as_posix() for path in docs.rglob("*.md"))
    for name in sorted(names):
        try:
            path = local_path(root, root, name)
            if not path.is_file():
                errors.append(f"{name}: missing file")
                continue
            original = path.read_text(encoding="utf-8-sig")
            body = prose(original).strip()
            if not body:
                errors.append(f"{name}: empty document")
            pages[name] = body
            targets = set()
            link_text = re.sub(r"(\x60+)([^\n]+?)\1", "", body)
            for match in LINK.finditer(link_text):
                url = urlsplit(match[1] or match[2])
                if url.scheme or url.netloc or not url.path:
                    continue
                rel = unquote(url.path)
                parent = root if rel.startswith("/") else path.parent
                target = local_path(root, parent, rel.lstrip("/"))
                targets.add(target.relative_to(root).as_posix())
                if not target.exists():
                    errors.append(f"{name}: broken link to {rel}")
            links[name] = targets

            issues = []
            indexed_page = name.startswith(("docs/design-docs/", "docs/product-specs/")) and name not in REQUIRED
            if ready and (name in REVIEW_PAGES or indexed_page or name.startswith("docs/generated/")):
                optional = name not in ("ARCHITECTURE.md", "docs/QUALITY_SCORE.md", "docs/product-specs/index.md")
                issues.extend(check_status(body, original, optional))
            if name.startswith("docs/generated/"):
                issues.extend(check_generated(root, body, ready))
            if name != "docs/exec-plans/active/README.md" and any(name.startswith(directory + "/") for directory in PLAN_DIRS):
                issues.extend(check_plan(body, name.startswith(PLAN_DIRS[1] + "/")))
            errors.extend(f"{name}: {issue}" for issue in issues)
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append(f"{name}: {exc}")

    for section in (() if public else ("docs/design-docs", "docs/product-specs")):
        index = section + "/index.md"
        for name in sorted(pages):
            if name.startswith(section + "/") and name != index and name not in links.get(index, set()):
                errors.append(f"{index}: add an inline link to {name}")
    if "docs/FEATURES.md" not in links.get("AGENTS.md", set()):
        errors.append("AGENTS.md: add a direct navigation link to docs/FEATURES.md")
    # Follow file links. A directory link exposes its direct children for navigation.
    seen = set()
    todo = ["AGENTS.md"]
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        for target in links.get(current, ()):
            if target in pages:
                todo.append(target)
            elif (root / target).is_dir():
                todo.extend(k for k in pages if Path(k).parent.as_posix() == target)
    errors.extend(f"{name}: unreachable from AGENTS.md" for name in sorted(set(required) - seen))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--ready", action="store_true", help="also require documented applicability and evidence")
    parser.add_argument("--fingerprint", metavar="SOURCE", help="print a marker for a repository-relative schema source")
    parser.add_argument("--public", action="store_true", help="validate the exported source and its public navigation")
    args = parser.parse_args()
    try:
        from feature_registry import require_capability
        require_capability("knowledge-check")
        root = args.root.resolve()
        if args.fingerprint:
            path = local_path(root, root, args.fingerprint)
            print(f"<!-- harness-source: {fingerprint(path)} {path.relative_to(root).as_posix()} -->")
            return 0
        errors = check(root, args.ready, args.public)
    except (OSError, RuntimeError, ValueError) as exc:
        errors = [str(exc)]
    for error in errors:
        print(error, file=sys.stderr)
    mode = "readiness" if args.ready else "structure"
    print(f"Harness {mode}: {len(errors)} issue(s)")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
