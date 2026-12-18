from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from egg_common import atomic_write_json, now_iso, read_json, require_dict, utc_stamp

ASU_SKILLS = (
    "contributor",
    "evidence-recap",
    "project-guide",
    "great-resume",
    "make-resume",
    "job-match",
    "job-apply",
    "interview",
    "offer",
)
COMPONENTS = ("asu_skills", "browser_skill", "bsk_cli")
DEFAULT_SOURCES = {
    "asu_skills": "https://github.com/Hisn00w/ASu-skills",
    "browser_skill": "https://github.com/Tencent/BrowserSkill",
    "bsk_cli": "https://github.com/Tencent/BrowserSkill",
}
REQUIREMENTS = {"python": ">=3.10", "node": "^22.19.0 || >=24.0.0"}
SKILLS_DIR = ".agents/skills"
BROWSER_SKILL_DIR = ".agents/skills/browser-skill"
ASU_ROOT_DIR = ".agents"
ASU_SHARED_DIRS = ("assets", "references", "scripts")
ASU_INSTALL_MANIFEST = ".agents/.asu-skills-install.json"
BSK_BASENAMES = {"bsk", "bsk.exe", "bsk.cmd", "bsk.bat"}
VERSION_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")
SKIP_NAMES = {"__pycache__"}


def manifest_path(project: Path) -> Path:
    return project / ".egg-work" / "upstream.json"


def empty_manifest() -> dict:
    return {
        "schema_version": 1,
        "updated_at": None,
        "requirements": dict(REQUIREMENTS),
        "environment": {},
        "components": {},
    }


def load_manifest(project: Path) -> dict:
    path = manifest_path(project)
    if not path.is_file():
        return empty_manifest()
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"upstream.json 格式无效：{path}")
    data.setdefault("schema_version", 1)
    data.setdefault("requirements", dict(REQUIREMENTS))
    data.setdefault("environment", {})
    data.setdefault("components", {})
    return data


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    if not text:
        return None
    match = VERSION_RE.search(text)
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def format_version(version: tuple[int, int, int]) -> str:
    return f"{version[0]}.{version[1]}.{version[2]}"


def python_version() -> str:
    return platform.python_version()


def python_satisfies(raw: str) -> bool:
    parsed = parse_version(raw)
    return parsed is not None and (parsed[0], parsed[1]) >= (3, 10)


def node_satisfies(raw: str) -> bool:
    parsed = parse_version(raw)
    if parsed is None:
        return False
    major, minor, _patch = parsed
    if major == 22:
        return minor >= 19
    return major >= 24


def run_version_command(command: list[str]) -> str | None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    if result.returncode != 0:
        return None
    output = result.stdout or ""
    match = re.search(r"v?(\d+\.\d+(?:\.\d+)?)", output)
    return match.group(1) if match else None


def detect_node() -> dict:
    executable = shutil.which("node")
    if not executable:
        return {"path": None, "version": None, "satisfies": False}
    raw = run_version_command([executable, "--version"])
    return {
        "path": executable,
        "version": raw,
        "satisfies": bool(raw and node_satisfies(raw)),
    }


def acceptable_recorded_bsk(path: object, project: Path | None) -> str | None:
    if not isinstance(path, str) or not path.strip():
        return None
    candidate = Path(path).expanduser()
    if not candidate.is_file():
        return None
    if candidate.name.lower() not in BSK_BASENAMES:
        return None
    resolved = candidate.resolve()
    if project is not None:
        try:
            if resolved.is_relative_to(project.resolve()):
                return None
        except OSError:
            return None
    return str(resolved)


def detect_bsk(recorded: dict | None, project: Path | None = None) -> dict:
    recorded = recorded or {}
    executable = acceptable_recorded_bsk(recorded.get("path"), project)
    if executable is None:
        executable = shutil.which("bsk")
    if not executable:
        return {"path": None, "version": None}
    raw = run_version_command([executable, "--version"])
    return {"path": executable, "version": raw}


def environment_snapshot(recorded_bsk: dict | None = None, project: Path | None = None) -> dict:
    node = detect_node()
    bsk = detect_bsk(recorded_bsk, project)
    return {
        "python": python_version(),
        "python_ok": python_satisfies(python_version()),
        "node": node.get("version"),
        "node_path": node.get("path"),
        "node_satisfies": node.get("satisfies"),
        "bsk": bsk.get("version"),
        "bsk_path": bsk.get("path"),
    }


def iter_files(root: Path):
    if root.is_file():
        yield root, root.name
        return
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part in SKIP_NAMES for part in relative.parts):
            continue
        yield path, relative.as_posix()


def digest_roots(roots: list[tuple[str, Path]]) -> str:
    checksum = hashlib.sha256()
    for prefix, root in roots:
        for path, relative in iter_files(root):
            key = f"{prefix}/{relative}".encode("utf-8")
            content = path.read_bytes()
            checksum.update(len(key).to_bytes(4, "big"))
            checksum.update(key)
            checksum.update(len(content).to_bytes(8, "big"))
            checksum.update(content)
    return checksum.hexdigest()


def asu_roots(project: Path) -> list[tuple[str, Path]]:
    skills_base = project / SKILLS_DIR
    root_base = project / ASU_ROOT_DIR
    roots: list[tuple[str, Path]] = [(name, skills_base / name) for name in ASU_SKILLS]
    roots.extend((name, root_base / name) for name in ASU_SHARED_DIRS)
    roots.append(("install-manifest", project / ASU_INSTALL_MANIFEST))
    return roots


def browser_skill_root(project: Path) -> Path:
    return project / BROWSER_SKILL_DIR


def missing_asu(project: Path) -> list[str]:
    base = project / SKILLS_DIR
    missing = []
    for name in ASU_SKILLS:
        directory = base / name
        if not directory.is_dir() or not (directory / "SKILL.md").is_file():
            missing.append(name)
    root_base = project / ASU_ROOT_DIR
    for name in ASU_SHARED_DIRS:
        if not (root_base / name).is_dir():
            missing.append(f".agents/{name}")
    return missing


def browser_skill_problem(project: Path) -> str | None:
    directory = browser_skill_root(project)
    if not directory.is_dir():
        return f"缺少目录 {BROWSER_SKILL_DIR}"
    if not (directory / "SKILL.md").is_file():
        return f"缺少 {BROWSER_SKILL_DIR}/SKILL.md"
    if not (directory / "references").is_dir():
        return f"缺少 {BROWSER_SKILL_DIR}/references/"
    return None


def asu_digest(project: Path) -> str:
    return digest_roots(asu_roots(project))


def browser_digest(project: Path) -> str:
    return digest_roots([("browser-skill", browser_skill_root(project))])


def unique_backup_dir(base: Path) -> Path:
    stamp = utc_stamp()
    destination = base / stamp
    index = 2
    while destination.exists():
        destination = base / f"{stamp}_{index}"
        index += 1
    return destination


def run_record(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    component = args.component
    if component not in COMPONENTS:
        raise ValueError(f"未知组件：{component}，可选：{', '.join(COMPONENTS)}")
    version = args.version.strip()
    if not version:
        raise ValueError("--version 不能为空")
    manifest = load_manifest(project)
    components = require_dict(manifest.get("components"), "upstream.components")
    stamp = now_iso()
    source = (args.source or DEFAULT_SOURCES[component]).strip()
    entry: dict = {
        "version": version,
        "source": source,
        "recorded_at": stamp,
        "note": (args.note or "").strip(),
    }

    if component == "asu_skills":
        missing = missing_asu(project)
        if missing:
            raise ValueError(f"ASu 技能不完整，缺少：{', '.join(missing)}")
        entry["installed_path"] = SKILLS_DIR
        entry["content_sha256"] = asu_digest(project)
    elif component == "browser_skill":
        problem = browser_skill_problem(project)
        if problem:
            raise ValueError(problem)
        entry["installed_path"] = BROWSER_SKILL_DIR
        entry["content_sha256"] = browser_digest(project)
    else:
        recorded = components.get("bsk_cli") if isinstance(components.get("bsk_cli"), dict) else None
        candidate = args.path.strip() if args.path else ""
        if candidate:
            resolved_candidate = Path(candidate).expanduser()
            if not resolved_candidate.is_file():
                raise ValueError("找不到 bsk CLI 可执行文件，先用官方安装脚本安装或提供 --path")
            resolved = resolved_candidate.resolve()
        else:
            recorded_executable = acceptable_recorded_bsk(
                recorded.get("path") if isinstance(recorded, dict) else None, project
            )
            executable = recorded_executable or shutil.which("bsk")
            if not executable:
                raise ValueError("找不到 bsk CLI 可执行文件，先用官方安装脚本安装或提供 --path")
            resolved = Path(executable).resolve()
        detected = run_version_command([str(resolved), "--version"])
        if detected is None:
            raise ValueError(f"无法执行 {resolved} --version")
        if (parse_version(detected) or (0, 0, 0)) != (parse_version(version) or (0, 0, 0)):
            raise ValueError(f"声明版本 {version} 与 bsk --version 输出 {detected} 不一致")
        entry["installed_path"] = str(resolved)
        entry["path"] = str(resolved)
        entry["detected_version"] = detected

    components[component] = entry
    manifest["components"] = components
    manifest["requirements"] = dict(REQUIREMENTS)
    manifest["environment"] = environment_snapshot(
        components.get("bsk_cli") if isinstance(components.get("bsk_cli"), dict) else None,
        project,
    )
    manifest["updated_at"] = stamp
    atomic_write_json(manifest_path(project), manifest)
    print(
        json.dumps(
            {"recorded": component, "version": version, "manifest": str(manifest_path(project))},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_backup(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    component = args.component
    if component not in COMPONENTS:
        raise ValueError(f"未知组件：{component}，可选：{', '.join(COMPONENTS)}")
    base = project / ".egg-work" / "backups" / "upstream" / component
    destination = unique_backup_dir(base)
    destination.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    if component == "asu_skills":
        base_skills = project / SKILLS_DIR
        for name in ASU_SKILLS:
            source = base_skills / name
            if source.is_dir():
                shutil.copytree(source, destination / name)
                copied.append(name)
        root_base = project / ASU_ROOT_DIR
        for name in ASU_SHARED_DIRS:
            source = root_base / name
            if source.is_dir():
                shutil.copytree(source, destination / name)
                copied.append(name)
        manifest_file = project / ASU_INSTALL_MANIFEST
        if manifest_file.is_file():
            shutil.copy2(manifest_file, destination / ".asu-skills-install.json")
            copied.append(".asu-skills-install.json")
        if not any(item in ASU_SKILLS for item in copied):
            shutil.rmtree(destination)
            raise ValueError("没有可备份的 ASu 技能目录")
    elif component == "browser_skill":
        source = browser_skill_root(project)
        if not source.is_dir():
            shutil.rmtree(destination)
            raise ValueError(f"缺少 {BROWSER_SKILL_DIR}")
        shutil.copytree(source, destination / "browser-skill")
        copied.append("browser-skill")
    else:
        manifest_file = manifest_path(project)
        if not manifest_file.is_file():
            shutil.rmtree(destination)
            raise ValueError("缺少 .egg-work/upstream.json，无需备份")
        shutil.copy2(manifest_file, destination / "upstream.json")
        copied.append("upstream.json")
    print(
        json.dumps(
            {"component": component, "backup_dir": str(destination), "items": copied},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_check(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    manifest = load_manifest(project)
    problems: list[str] = []
    components = manifest.get("components") if isinstance(manifest.get("components"), dict) else {}

    py = python_version()
    py_ok = python_satisfies(py)
    if not py_ok:
        problems.append(f"Python 版本 {py} 不满足 >=3.10")
    node = detect_node()
    if not node["path"]:
        problems.append("未找到 node，ASu-skills 要求 Node ^22.19.0 || >=24.0.0")
    elif not node.get("version"):
        problems.append("无法读取 node 版本")
    elif not node["satisfies"]:
        problems.append(f"Node 版本 {node['version']} 不满足 ^22.19.0 || >=24.0.0")

    bsk_recorded = components.get("bsk_cli") if isinstance(components.get("bsk_cli"), dict) else None
    bsk = detect_bsk(bsk_recorded, project)
    if not bsk.get("path"):
        problems.append("未找到 bsk CLI，先用官方安装脚本安装并登记 bsk_cli")

    report_components: dict = {}

    missing = missing_asu(project)
    asu_recorded = components.get("asu_skills") if isinstance(components.get("asu_skills"), dict) else None
    if missing:
        problems.append(f"ASu 技能缺失：{', '.join(missing)}")
        report_components["asu_skills"] = {"installed": False, "missing": missing}
    else:
        digest = asu_digest(project)
        entry = {"installed": True, "content_sha256": digest}
        if not asu_recorded:
            problems.append("未登记 asu_skills 版本，运行 upstream.py record --component asu_skills")
        else:
            entry["version"] = asu_recorded.get("version")
            entry["digest_matches"] = asu_recorded.get("content_sha256") == digest
            if not entry["digest_matches"]:
                problems.append("asu_skills 已安装内容与登记版本不一致，先备份并核实是否上游更新或本地修改")
        report_components["asu_skills"] = entry

    browser_problem = browser_skill_problem(project)
    browser_recorded = components.get("browser_skill") if isinstance(components.get("browser_skill"), dict) else None
    if browser_problem:
        problems.append(browser_problem)
        report_components["browser_skill"] = {"installed": False}
    else:
        digest = browser_digest(project)
        entry = {"installed": True, "content_sha256": digest}
        if not browser_recorded:
            problems.append("未登记 browser_skill 版本，运行 upstream.py record --component browser_skill")
        else:
            entry["version"] = browser_recorded.get("version")
            entry["digest_matches"] = browser_recorded.get("content_sha256") == digest
            if not entry["digest_matches"]:
                problems.append("browser_skill 已安装内容与登记版本不一致，先备份并核实是否上游更新或本地修改")
        report_components["browser_skill"] = entry

    if bsk.get("path"):
        entry = {"path": bsk.get("path"), "version": bsk.get("version")}
        if not bsk_recorded:
            problems.append("未登记 bsk_cli 版本，运行 upstream.py record --component bsk_cli")
        else:
            recorded_version = parse_version(str(bsk_recorded.get("version", "")))
            current_version = parse_version(str(bsk.get("version", "")))
            entry["recorded_version"] = bsk_recorded.get("version")
            entry["version_matches"] = recorded_version is not None and recorded_version == current_version
            if not entry["version_matches"]:
                problems.append(
                    f"bsk CLI 当前版本 {bsk.get('version')} 与登记版本 {bsk_recorded.get('version')} 不一致"
                )
        report_components["bsk_cli"] = entry
    else:
        report_components["bsk_cli"] = {"installed": False}

    payload = {
        "ok": not problems,
        "problems": problems,
        "requirements": manifest.get("requirements", REQUIREMENTS),
        "environment": {
            "python": py,
            "python_ok": py_ok,
            "node": node.get("version"),
            "node_satisfies": node.get("satisfies"),
            "bsk": bsk.get("version"),
            "bsk_path": bsk.get("path"),
        },
        "components": report_components,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="上游技能与依赖版本维护")
    subparsers = parser.add_subparsers(dest="command", required=True)

    record_parser = subparsers.add_parser("record", help="登记已安装的上游组件版本")
    record_parser.add_argument("--project", required=True)
    record_parser.add_argument("--component", required=True, choices=COMPONENTS)
    record_parser.add_argument("--version", required=True)
    record_parser.add_argument("--source")
    record_parser.add_argument("--path")
    record_parser.add_argument("--note")
    record_parser.set_defaults(handler=run_record)

    backup_parser = subparsers.add_parser("backup", help="升级前备份组件")
    backup_parser.add_argument("--project", required=True)
    backup_parser.add_argument("--component", required=True, choices=COMPONENTS)
    backup_parser.set_defaults(handler=run_backup)

    check_parser = subparsers.add_parser("check", help="检查依赖兼容性、安装完整性与版本一致性")
    check_parser.add_argument("--project", required=True)
    check_parser.set_defaults(handler=run_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (ValueError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
