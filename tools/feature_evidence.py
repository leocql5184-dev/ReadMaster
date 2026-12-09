"""Validate immutable release evidence and render the current public inventory. Read-only."""

import hashlib
import html
import json
import re
import textwrap
from pathlib import Path
from urllib.parse import quote, urlsplit

from feature_registry import KEY, LEDGER, local_file, read_json

CATALOG = "tools/feature-catalog.json"
CURRENT = "tools/current-release.json"
STORE = "docs/evidence/features"
MEDIA = {"screenshot.png", "screenshot.jpg", "recording.gif", "recording.webm", "recording.mp4"}
HASH = re.compile(r"[a-f0-9]{64}")


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def meaningful(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().casefold() not in {
        "todo", "tbd", "pass", "passed", "ok", "success", "true", "false", "通过", "待补充"}


def model_requirement(key, row):
    if "model_check" not in row:
        return None
    rule = row["model_check"]
    if (not isinstance(rule, dict) or set(rule) != {"reason", "criterion"}
            or not all(meaningful(text) for text in rule.values())):
        raise ValueError(f"{key}: model_check needs the script limitation (reason) and a specific criterion")
    return rule


def model_request(key, record, sha):
    rule = model_requirement(key, record["definition"])
    if rule:
        return dict(rule, digest=sha, artifacts=sorted(record["files"]))
    return None


def accepted_model_review(key, rule, info, files):
    if not rule:
        if "model_review" in info:
            raise ValueError(f"{key}: unsolicited model review for a scripted acceptance")
        return None
    review = info.get("model_review")
    if (not isinstance(review, dict) or review.get("verdict") != "pass"
            or review.get("digest") != info["digest"] or review.get("criterion") != rule["criterion"]
            or not meaningful(review.get("model")) or not meaningful(review.get("observation"))
            or not isinstance(review.get("artifact"), str) or review["artifact"] not in files):
        raise ValueError(f"{key}: model review must pass the registered criterion, name the model, "
                         "cite a captured artifact, describe its observed result and match the evidence digest")
    return review


def catalog_rows(root):
    rows = read_json(local_file(root, CATALOG))
    if not isinstance(rows, dict):
        raise ValueError(f"{CATALOG}: expected an object keyed by feature ID")
    for key, row in rows.items():
        if not KEY.fullmatch(key) or not isinstance(row, dict):
            raise ValueError(f"invalid feature registration: {key}")
        if row.get("state") not in {"released", "development", "withdrawing", "retired"} or not meaningful(row.get("name")):
            raise ValueError(f"{key}: expected a name and lifecycle state")
        if row["state"] == "retired":
            continue
        for field in ("probe", "entry", "method", "on", "off"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{key}: missing {field}")
        if (not meaningful(row["method"]) or not meaningful(row["entry"]) or row["on"] == row["off"]
                or any(len(row[k].splitlines()) != 1 for k in ("on", "off"))
                or row.get("surface") not in {"ui", "ui-flow", "cli", "api", "job"}):
            raise ValueError(f"{key}: describe the real entry, method, surface and distinct outcomes")
        model_requirement(key, row)
        paths = row.get("inputs", [])
        if not isinstance(paths, list):
            raise ValueError(f"{key}: inputs must be repository files")
        for path in [row["probe"], *paths]:
            local_file(root, path)
    return rows


def contract_hash(root, row, runner):
    fields = {k: v for k, v in row.items() if k != "state"}
    files = {p: digest(local_file(root, p).read_bytes().replace(b"\r\n", b"\n"))
             for p in [row["probe"], *row.get("inputs", [])]}
    return digest(encode([fields, files, runner]))


def validate_trace(steps):
    if not isinstance(steps, list) or not steps or any(
        not isinstance(step, dict) or not meaningful(step.get("action")) or not meaningful(step.get("result"))
        for step in steps
    ):
        raise ValueError("trace.json needs real actions and observed results")


def preview(key, states):
    """GitHub-renderable terminal/contact sheet constructed from the probe's actual observations."""
    lines = [(key, "#ffffff")]
    for state in ("on", "off"):
        lines.append((f"GATE {state.upper()}", "#9edbb3" if state == "on" else "#f4c78c"))
        for step in states[state]:
            for content, color in [(step["action"], "#9ec9ff"), (step["result"], "#e5eaf1")]:
                for line in re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", content).splitlines():
                    lines.extend((part, color) for part in textwrap.wrap(line, 86) or [""])
    height = 34 + len(lines) * 23
    body = "".join(f'<text x="20" y="{28+i*23}" fill="{color}">{html.escape(line)}</text>\n'
                   for i, (line, color) in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="940" height="{height}" viewBox="0 0 940 {height}">'
            f'<rect width="100%" height="100%" fill="#172330"/><g font-family="monospace" font-size="15">'
            f'{body}</g></svg>\n').encode()


def decode_media(path):
    """Decode captured media at capture and promotion. Offline audits verify those exact bytes."""
    if path.suffix in {".png", ".jpg", ".gif"}:
        try:
            from PIL import Image
        except ImportError as exc:
            raise ValueError("install Pillow to validate image evidence") from exc
        formats = {".png":"PNG", ".jpg":"JPEG", ".gif":"GIF"}
        with Image.open(path, formats=[formats[path.suffix]]) as image:
            image.verify()
        with Image.open(path, formats=[formats[path.suffix]]) as image:
            if min(image.size) < 2:
                raise ValueError("image has no usable dimensions")
            frames = getattr(image, "n_frames", 1)
            first = None
            changed = False
            for index in range(frames):
                image.seek(index)
                image.load()
                if path.suffix == ".gif":
                    frame = digest(image.convert("RGB").tobytes())
                    if index == 0:
                        first = frame
                    changed |= frame != first
            if path.suffix == ".gif" and not changed:
                raise ValueError("a recording must contain distinct decoded frames")
        return
    import shutil
    import subprocess
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            ffmpeg = get_ffmpeg_exe()
        except ImportError as exc:
            raise ValueError("install FFmpeg or imageio-ffmpeg to validate video evidence") from exc
    container = "mov" if path.suffix == ".mp4" else "matroska"
    video = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                            "-f", container, "-i", str(path), "-map", "0:v:0", "-an", "-vf", "scale=160:-2",
                            "-threads", "1", "-f", "framemd5", "pipe:1"], capture_output=True, text=True)
    frames = {line.rsplit(",", 1)[-1].strip() for line in video.stdout.splitlines() if line.startswith("0,")}
    if video.returncode or len(frames) < 2:
        raise ValueError("a recording must contain distinct decodable video frames")


def validate_record(root, prefix, key, expected, row, version, target, runner, project, require_current=True):
    if not HASH.fullmatch(str(expected)):
        raise ValueError(f"{key}: invalid evidence digest")
    record = read_json(local_file(root, f"{prefix}/record.json"))
    if not isinstance(record, dict) or digest(encode(record)) != expected:
        raise ValueError(f"{key}: evidence record changed")
    if ((record.get("feature"), record.get("version"), record.get("target")) != (key, version, target)
            or not isinstance(record.get("definition"), dict)
            or require_current and record.get("contract") != contract_hash(project, row, runner)):
        raise ValueError(f"{key}: stale evidence for this version, target or test method")
    definition = record["definition"]
    if (require_current and definition != row or
            not all(meaningful(definition.get(k)) for k in ("name", "entry", "method", "probe")) or
            not all(isinstance(definition.get(k), str) and definition[k] for k in ("on", "off")) or
            definition.get("surface") not in {"ui", "ui-flow", "cli", "api", "job"}):
        raise ValueError(f"{key}: invalid or mismatched captured definition")
    row = definition
    states, files = record.get("states"), record.get("files")
    if not isinstance(states, dict) or not isinstance(files, dict) or "terminal.svg" not in files:
        raise ValueError(f"{key}: incomplete evidence")
    for state in ("on", "off"):
        validate_trace(states.get(state))
    if [s["result"] for s in states["on"]] == [s["result"] for s in states["off"]]:
        raise ValueError(f"{key}: identical visible results in both states")
    if set(files) - MEDIA - {"terminal.svg"}:
        raise ValueError(f"{key}: unknown attachment")
    for name, sha in files.items():
        artifact = local_file(root, f"{prefix}/{name}")
        if digest(artifact.read_bytes()) != sha:
            raise ValueError(f"{key}: invalid or changed artifact {name}")
        if require_current and name in MEDIA:
            try:
                decode_media(artifact)
            except (ValueError, OSError, SyntaxError, RuntimeError) as exc:
                raise ValueError(f"{key}: invalid or changed artifact {name}: {exc}") from exc
    if files["terminal.svg"] != digest(preview(key, states)):
        raise ValueError(f"{key}: visual report does not match its observations")
    if row["surface"].startswith("ui") and not (files.keys() & MEDIA):
        raise ValueError(f"{key}: UI evidence requires a screenshot or recording")
    if row["surface"] == "ui-flow" and (len(states["on"]) < 2 or not any(n.startswith("recording.") for n in files)):
        raise ValueError(f"{key}: multi-step UI evidence requires a recording")
    return record


def receipt_fields(receipt):
    if (not isinstance(receipt, dict) or receipt.get("status") != "success"
            or not all(meaningful(receipt.get(k)) for k in ("target", "version", "reference"))
            or not isinstance(receipt.get("features"), dict)):
        raise ValueError("a successful deployment receipt with target, version, reference and features is required")
    link = urlsplit(receipt["reference"])
    if link.scheme != "https" or not link.netloc or re.search(r"[\s<>()[\]]", receipt["reference"]):
        raise ValueError("use the HTTPS URL of the successful deployment or installation record")


def cell(value):
    return html.escape(value).replace("|", "&#124;").replace("\n", " ").replace("[", "&#91;").replace("]", "&#93;")


def current_view(root, rows, flags, runner, receipt, evidence_root=None, *, show_acceptance=True):
    """Derive membership only from a successful deployment. Invalid rows stop publication."""
    lines = ["# 当前上线功能清单", "", "<!-- harness-current-release -->", ""]
    features = {}
    if receipt is not None:
        receipt_fields(receipt)
        features = receipt["features"]
        lines += [f"发布目标 **{cell(receipt['target'])}** · 版本 **{cell(receipt['version'])}** · "
                  f"[发布记录]({receipt['reference']})", ""]
    released = {key for key, row in rows.items() if row["state"] == "released"}
    serving = released | {key for key, row in rows.items() if row["state"] == "withdrawing"}
    if set(features) - serving or (evidence_root is not None and set(features) != released):
        raise ValueError(f"confirmed deployment and released registrations differ: {sorted(set(features) ^ released)}")
    lines += ["| 当前上线功能和用户入口 | 发布开关 | 验证测试和可视化交付 |", "| --- | --- | --- |"]
    reviews = []
    policy = read_json(local_file(root, "tools/feature-audit.json"))
    from feature_registry import gate_values
    sources = {name: gate_values(local_file(root, name)) for name in policy["sources"]}
    for key, info in sorted(features.items()):
        if not isinstance(info, dict) or not meaningful(info.get("by")) or not meaningful(info.get("observed")):
            raise ValueError(f"{key}: record who inspected the artifact and the actual observed outcome")
        if flags.get(key) is not True:
            raise ValueError(f"{key}: released gate is off")
        row = rows[key]
        sha = info.get("digest")
        prefix = f"{key}/{sha}"
        relative = f"{STORE}/{prefix}"
        record = validate_record(evidence_root or root, prefix if evidence_root else relative, key, sha,
                                 row, receipt["version"], receipt["target"], runner, root, require_current=evidence_root is not None)
        changed = record["contract"] != contract_hash(root, row, runner)
        row = record["definition"]
        destination = relative.removeprefix("docs/")
        attachments = [f"[{'终端实录' if n == 'terminal.svg' else '查看 '+n.split('.')[0]}]({destination}/{n})"
                       for n in sorted(record["files"])]
        links = " · ".join(f"[配置{idx}](../{quote(src)})" for idx, src in enumerate(
            (src for src, values in sources.items() if key in values), 1))
        rule = model_requirement(key, row)
        judgment = accepted_model_review(key, rule, info, record["files"])
        acceptance = ""
        if show_acceptance:
            command = f"python tools/verify_behavior.py capture --feature {key} --version local --target local --out .harnessess/check-{key}"
            acceptance = f"<br>脚本验收通过 · 本地复跑 `{command}`"
            if judgment:
                acceptance += (f"<br>模型补验通过 · {cell(judgment['model'])}。脚本局限：{cell(rule['reason'])}。"
                               f"判据：{cell(rule['criterion'])}。观察：{cell(judgment['observation'])} "
                               f"[所据实录]({destination}/{judgment['artifact']})")
        lines.append(f"| **{cell(row['name'])}** · {cell(row['entry'])} | `{key} = true` · {links} | "
                     f"{cell(row['method'])} 开启预期「{cell(row['on'])}」，关闭预期「{cell(row['off'])}」。[验收脚本](../{quote(row['probe'])}) · {' · '.join(attachments)}{acceptance} |")
        reviews.append(dict(feature=key, entry=row["entry"], method=row["method"], surface=row["surface"],
                            artifacts=[relative + "/" + n for n in record["files"]], observed=info["observed"], by=info["by"],
                            acceptance_mode="script-plus-model" if rule else "script",
                            model_check=rule, model_review=judgment, candidate_method_changed=changed))
    if not features:
        lines += ["", "当前尚无关联这套开关和验收证据的部署回执。Windows 安装包的版本见"
                  "[GitHub Releases](https://github.com/leocql5184-dev/ReadMaster/releases)。"]
    if released - set(features):
        lines += ["", "## 源码中已启用、等待部署回执的功能", ""]
        for key in sorted(released - set(features)):
            row = rows[key]
            lines.append(f"- **{cell(row['name'])}**（`{key}`） · {cell(row['entry'])}")
    lines += ["", "登记开发和退役功能、复跑开关两态的方法见[功能登记](../tools/feature-catalog.json)。", ""]
    lines += ["复跑单项时，在项目根执行以下命令，将 ID、版本、目标替换为本项目值。", "",
              "```shell", "python tools/verify_behavior.py capture --feature ID --version VERSION --target TARGET --out .harnessess/evidence", "```", ""]
    return "\n".join(lines), reviews
