from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from egg_common import (
    atomic_write_json,
    atomic_write_text,
    ensure_no_links,
    is_link_path,
    now_iso,
    read_json,
    sanitize_text,
    utc_stamp,
    write_json_if_changed,
)

FIXED_STEPS = (
    "workspace",
    "agents_md",
    "asu_skills",
    "browser_cli",
    "browser_skill",
    "browser_extension",
    "browser_smoke",
    "platform_login",
)

STEP_TODOS = {
    "workspace": "运行 init 创建工作区目录与配置",
    "agents_md": "确认项目 AGENTS.md 的 egg-work-skill 标记区块",
    "asu_skills": "安装 ASu-skills 九个技能并用 record 登记 asu_skills",
    "browser_cli": "安装 bsk CLI，运行 bsk doctor 并登记 browser_cli",
    "browser_skill": "把 browser-skill 安装到项目 .agents/skills/browser-skill/ 并登记 browser_skill",
    "browser_extension": "请用户安装并连接浏览器扩展，确认后登记 browser_extension",
    "browser_smoke": "完成 example.com 浏览器冒烟并登记 browser_smoke",
    "platform_login": "请用户登录招聘平台，并用 record --step platform_login 登记登录状态",
}

IGNORE_RULES = (
    "简历/",
    "投递/",
    "面试速通/",
    "学习资料/",
    ".egg-work/config.json",
    ".egg-work/profile.json",
    ".egg-work/upstream.json",
    ".egg-work/backups/",
    ".egg-work/logs/",
    ".egg-work/iterations/",
)

AGENTS_BLOCK = """<!-- egg-work-skill:begin -->
## 求职工作区

- 用户提出简历、投递、面试、学习资料整理或求职初始化请求时，先读取 `.agents/skills/egg-work-skill/SKILL.md` 并遵循。
- `.egg-work/config.json` 不存在或 `initialized` 不为 `true` 时，先完成初始化，不得直接开始求职任务。
- 密码、验证码、令牌、Cookie 不写入项目文件、日志或对话；投递遇到风控立即暂停，交给用户处理。
- 用户个人偏好写入 `.egg-work/profile.json` 或项目配置；只有跨场景成立的流程改进才修改通用技能；生成或修改项目技能前须得到用户确认。
<!-- egg-work-skill:end -->"""

DIRECTORIES = (
    ".agents/skills",
    ".egg-work/backups",
    ".egg-work/iterations",
    ".egg-work/logs",
    "学习资料",
    "简历",
    "投递/批次",
    "面试速通",
)


def default_profile() -> dict:
    return {
        "schema_version": 1,
        "name": "",
        "contact": {"phone": "", "email": ""},
        "preferences": {
            "direction": "",
            "regions": [],
            "employment_type": "",
            "salary": "",
            "platforms": [],
            "excludes": [],
            "preferred_template": "",
        },
    }


def default_config(skill_version: str) -> dict:
    return {
        "schema_version": 1,
        "skill_version": skill_version,
        "initialized": False,
        "steps": {step: {"status": "pending", "evidence": None, "at": None} for step in FIXED_STEPS},
        "platforms": {},
        "defaults": {"resume_version": None, "interval_seconds": {"min": 120, "max": 480}},
    }


def read_skill_version(skill_root: Path) -> str:
    skill_md = skill_root / "SKILL.md"
    if not skill_md.is_file():
        return "0.1.0"
    match = re.search(
        r"^metadata:\s*\n(?:[ \t]+.*\n)*?[ \t]+version:[ \t]*[\"']?([0-9]+\.[0-9]+\.[0-9]+)",
        skill_md.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return match.group(1) if match else "0.1.0"


def compute_initialized(config: dict) -> bool:
    steps = config.get("steps", {})
    for step in FIXED_STEPS:
        if step == "platform_login":
            continue
        if (steps.get(step) or {}).get("status") != "passed":
            return False
    platforms = config.get("platforms", {})
    return any(isinstance(info, dict) and info.get("logged_in") is True for info in platforms.values())


def pending_todos(config: dict) -> list[str]:
    todos = []
    steps = config.get("steps", {})
    for step in FIXED_STEPS:
        if step == "platform_login":
            continue
        if (steps.get(step) or {}).get("status") != "passed":
            todos.append(STEP_TODOS[step])
    platforms = config.get("platforms", {})
    if not any(isinstance(info, dict) and info.get("logged_in") is True for info in platforms.values()):
        todos.append(STEP_TODOS["platform_login"])
    return todos


def update_agents_block(existing: str | None, block: str) -> str:
    if existing is None:
        return block + "\n"
    begin = "<!-- egg-work-skill:begin -->"
    end = "<!-- egg-work-skill:end -->"
    start = existing.find(begin)
    finish = existing.find(end)
    if start != -1 and finish != -1 and finish > start:
        prefix = existing[:start].replace(begin, "").replace(end, "")
        suffix = existing[finish + len(end):].replace(begin, "").replace(end, "")
        return prefix + block + suffix
    stripped = existing.replace(begin, "").replace(end, "").rstrip("\n")
    if not stripped.strip():
        return block + "\n"
    return stripped + "\n\n" + block + "\n"


def backup_file(path: Path, backups_root: Path) -> Path:
    backups_root.mkdir(parents=True, exist_ok=True)
    base = f"{path.name}.{utc_stamp()}"
    target = backups_root / base
    index = 2
    while target.exists():
        target = backups_root / f"{base}_{index}"
        index += 1
    shutil.copy2(path, target)
    return target


def copy_skill_files(skill_root: Path, target: Path) -> list[str]:
    if skill_root.resolve() == target.resolve():
        raise ValueError("源技能目录与目标目录相同，无法复制更新；请从上游仓库副本运行")
    ensure_no_links(skill_root, "源技能目录")
    if is_link_path(target):
        raise ValueError(f"项目技能副本为符号链接或目录联接，拒绝覆盖：{target}")
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix=".egg-work-skill.", dir=str(parent)))
    copied: list[str] = []
    try:
        for name in ("SKILL.md", "README.md"):
            source = skill_root / name
            if source.is_file():
                shutil.copy2(source, temp_dir / name)
                copied.append(name)
        for name in ("scripts", "references"):
            source = skill_root / name
            if not source.is_dir():
                continue
            shutil.copytree(
                source,
                temp_dir / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            copied.append(name)
        if target.exists():
            old_dir = parent / f".{target.name}.old-{utc_stamp()}"
            index = 2
            while old_dir.exists():
                old_dir = parent / f".{target.name}.old-{utc_stamp()}_{index}"
                index += 1
            target.rename(old_dir)
            try:
                temp_dir.rename(target)
            except BaseException:
                if not target.exists() and old_dir.exists():
                    old_dir.rename(target)
                raise
            shutil.rmtree(old_dir, ignore_errors=True)
        else:
            temp_dir.rename(target)
    except BaseException:
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return copied


def run_init(args: argparse.Namespace) -> int:
    root = Path(args.project).expanduser().resolve()
    skill_root = Path(__file__).resolve().parent.parent
    skill_version = read_skill_version(skill_root)
    target_skill = root / ".agents" / "skills" / "egg-work-skill"
    backups_root = root / ".egg-work" / "backups"
    same_skill = target_skill.exists() and skill_root.resolve() == target_skill.resolve()
    if args.update_skill and same_skill:
        raise ValueError("当前运行的 Skill 来自项目内副本，无法用自身覆盖更新；请从上游仓库副本运行 --update-skill")

    copying_new_skill = not target_skill.exists()
    updating_existing_skill = target_skill.exists() and args.update_skill and not same_skill

    planned: list[str] = []
    planned.append(f"确保目录存在：{', '.join(DIRECTORIES)}")
    planned.append("写入或合并 .gitignore 默认规则")
    planned.append("写入或更新 AGENTS.md 的 egg-work-skill 标记区块")
    planned.append("创建或补齐 .egg-work/config.json、profile.json、skills.json")
    if target_skill.exists():
        if args.update_skill:
            planned.append(f"更新项目技能副本并备份到 .egg-work/backups/skill/：{target_skill}")
        else:
            planned.append(f"项目技能副本已存在，跳过：{target_skill}（使用 --update-skill 才更新）")
    else:
        planned.append(f"复制本 Skill 到项目：{target_skill}")

    if args.dry_run:
        print(json.dumps({"project": str(root), "dry_run": True, "planned": planned}, ensure_ascii=False, indent=2))
        return 0

    actions: list[str] = []
    root.mkdir(parents=True, exist_ok=True)
    for relative in DIRECTORIES:
        directory = root / relative
        if not directory.exists():
            directory.mkdir(parents=True, exist_ok=True)
            actions.append(f"创建目录：{relative}")
    (root / ".egg-work").mkdir(parents=True, exist_ok=True)
    study_index = root / "学习资料" / "index.md"
    if not study_index.is_file():
        atomic_write_text(study_index, "# 学习资料索引\n")
        actions.append("创建 学习资料/index.md")

    gitignore_path = root / ".gitignore"
    existing_ignore = gitignore_path.read_text(encoding="utf-8") if gitignore_path.is_file() else ""
    ignore_lines = existing_ignore.splitlines()
    missing_rules = [rule for rule in IGNORE_RULES if rule not in ignore_lines]
    if missing_rules:
        parts = []
        if existing_ignore.strip():
            parts.append(existing_ignore.rstrip("\n"))
        else:
            parts.append("# 个人求职数据默认不纳入版本控制")
        parts.extend(missing_rules)
        atomic_write_text(gitignore_path, "\n".join(parts) + "\n")
        actions.append("更新 .gitignore")

    agents_path = root / "AGENTS.md"
    existing_agents = agents_path.read_text(encoding="utf-8") if agents_path.is_file() else None
    updated_agents = update_agents_block(existing_agents, AGENTS_BLOCK)
    if existing_agents is None:
        atomic_write_text(agents_path, updated_agents)
        actions.append("创建 AGENTS.md")
    elif updated_agents != existing_agents:
        backup_path = backup_file(agents_path, backups_root)
        atomic_write_text(agents_path, updated_agents)
        actions.append(f"更新 AGENTS.md（原文件已备份到 {backup_path.relative_to(root).as_posix()}）")

    config_path = root / ".egg-work" / "config.json"
    if config_path.is_file():
        config = read_json(config_path)
        if not isinstance(config, dict):
            raise ValueError(f"config.json 格式无效：{config_path}")
    else:
        config = default_config(skill_version)
    config.setdefault("schema_version", 1)
    if copying_new_skill or updating_existing_skill or not config.get("skill_version"):
        config["skill_version"] = skill_version
    steps = config.setdefault("steps", {})
    for step in FIXED_STEPS:
        steps.setdefault(step, {"status": "pending", "evidence": None, "at": None})
    config.setdefault("platforms", {})
    config.setdefault(
        "defaults",
        {"resume_version": None, "interval_seconds": {"min": 120, "max": 480}},
    )
    stamp = now_iso()
    steps["workspace"] = {
        "status": "passed",
        "evidence": "init_project.py init 已创建或核对工作区目录与配置",
        "at": stamp,
    }
    steps["agents_md"] = {
        "status": "passed",
        "evidence": "AGENTS.md 已包含 egg-work-skill 标记区块",
        "at": stamp,
    }
    config["initialized"] = compute_initialized(config)

    profile_path = root / ".egg-work" / "profile.json"
    if not profile_path.is_file():
        atomic_write_json(profile_path, default_profile())
        actions.append("创建 .egg-work/profile.json")

    skills_path = root / ".egg-work" / "skills.json"
    if not skills_path.is_file():
        atomic_write_json(skills_path, [])
        actions.append("创建 .egg-work/skills.json")

    if target_skill.exists() and args.update_skill:
        stamp_dir = backups_root / "skill" / utc_stamp()
        index = 2
        while stamp_dir.exists():
            stamp_dir = backups_root / "skill" / f"{utc_stamp()}_{index}"
            index += 1
        ensure_no_links(target_skill, "项目技能副本")
        shutil.copytree(target_skill, stamp_dir / "egg-work-skill", symlinks=True)
        copied = copy_skill_files(skill_root, target_skill)
        actions.append(f"已备份并更新项目技能副本：{', '.join(copied)}")
    elif copying_new_skill:
        copied = copy_skill_files(skill_root, target_skill)
        actions.append(f"已复制项目技能副本：{', '.join(copied)}")
    else:
        actions.append("项目技能副本已存在，保持原样")

    if write_json_if_changed(config_path, config):
        actions.append("写入 .egg-work/config.json")

    print(
        json.dumps(
            {
                "project": str(root),
                "dry_run": False,
                "initialized": config["initialized"],
                "actions": actions,
                "config": str(config_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise argparse.ArgumentTypeError("--logged-in 必须是 true 或 false")


def run_record(args: argparse.Namespace) -> int:
    root = Path(args.project).expanduser().resolve()
    config_path = root / ".egg-work" / "config.json"
    if not config_path.is_file():
        raise ValueError(f"缺少 {config_path}，先运行 init")
    config = read_json(config_path)
    if not isinstance(config, dict):
        raise ValueError(f"config.json 格式无效：{config_path}")
    step = args.step
    if step not in FIXED_STEPS:
        raise ValueError(f"未知步骤：{step}，可选：{', '.join(FIXED_STEPS)}")
    evidence = sanitize_text(args.evidence)
    if not evidence:
        raise ValueError("--evidence 不能为空")
    stamp = now_iso()
    if step == "platform_login":
        if not args.platform or not args.platform.strip():
            raise ValueError("record --step platform_login 必须提供 --platform")
        if args.logged_in is None:
            raise ValueError("record --step platform_login 必须提供 --logged-in true|false")
        platforms = config.setdefault("platforms", {})
        platforms[args.platform.strip()] = {
            "logged_in": bool(args.logged_in),
            "evidence": evidence,
            "at": stamp,
        }
    steps = config.setdefault("steps", {})
    steps[step] = {"status": args.status, "evidence": evidence, "at": stamp}
    config["initialized"] = compute_initialized(config)
    atomic_write_json(config_path, config)
    print(
        json.dumps(
            {
                "initialized": config["initialized"],
                "step": step,
                "status": args.status,
                "platforms": config.get("platforms", {}),
                "next_steps": pending_todos(config),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_status(args: argparse.Namespace) -> int:
    root = Path(args.project).expanduser().resolve()
    config_path = root / ".egg-work" / "config.json"
    if not config_path.is_file():
        payload = {
            "project": str(root),
            "config_found": False,
            "initialized": False,
            "steps": {},
            "platforms": {},
            "next_steps": [STEP_TODOS["workspace"]],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    config = read_json(config_path)
    if not isinstance(config, dict):
        raise ValueError(f"config.json 格式无效：{config_path}")
    initialized = compute_initialized(config)
    payload = {
        "project": str(root),
        "config_found": True,
        "skill_version": config.get("skill_version"),
        "initialized": initialized,
        "steps": config.get("steps", {}),
        "platforms": config.get("platforms", {}),
        "defaults": config.get("defaults", {}),
        "next_steps": [] if initialized else pending_todos(config),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="egg-work-skill 项目初始化与状态登记")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="初始化求职工作区")
    init_parser.add_argument("--project", required=True)
    init_parser.add_argument("--dry-run", action="store_true")
    init_parser.add_argument("--update-skill", action="store_true")
    init_parser.set_defaults(handler=run_init)

    record_parser = subparsers.add_parser("record", help="登记初始化步骤证据")
    record_parser.add_argument("--project", required=True)
    record_parser.add_argument("--step", required=True)
    record_parser.add_argument("--status", required=True, choices=("passed", "failed"))
    record_parser.add_argument("--evidence", required=True)
    record_parser.add_argument("--platform")
    record_parser.add_argument("--logged-in", dest="logged_in", type=parse_bool)
    record_parser.set_defaults(handler=run_record)

    status_parser = subparsers.add_parser("status", help="输出初始化状态与待办")
    status_parser.add_argument("--project", required=True)
    status_parser.set_defaults(handler=run_status)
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
