from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from egg_common import (
    atomic_write_json,
    atomic_write_text,
    ensure_no_links,
    local_date,
    now_iso,
    parse_local_date,
    read_json,
    sanitize_text,
    utc_stamp,
)

VERSION_DIR_RE = re.compile(r"^v(\d{3,})-(\d{4}-\d{2}-\d{2})$")


def version_entries(project: Path) -> list[dict]:
    root = project / "简历"
    if not root.is_dir():
        return []
    entries = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        match = VERSION_DIR_RE.match(entry.name)
        if not match:
            continue
        meta = {}
        meta_path = entry / "meta.json"
        if meta_path.is_file():
            try:
                loaded = read_json(meta_path)
                if isinstance(loaded, dict):
                    meta = loaded
            except ValueError:
                meta = {}
        entries.append(
            {
                "number": int(match.group(1)),
                "short": f"v{int(match.group(1)):03d}",
                "dir": entry,
                "meta": meta,
            }
        )
    entries.sort(key=lambda item: item["number"])
    return entries


def resolve_version(project: Path, value: str) -> dict | None:
    wanted = value.strip()
    if not wanted:
        return None
    entries = version_entries(project)
    for entry in entries:
        if entry["dir"].name == wanted:
            return entry
    for entry in entries:
        if entry["short"] == wanted or entry["meta"].get("version") == wanted:
            return entry
    for entry in entries:
        if entry["dir"].name.startswith(f"{wanted}-"):
            return entry
    return None


def latest_entry(project: Path) -> dict | None:
    entries = version_entries(project)
    if not entries:
        return None
    active = [entry for entry in entries if entry["meta"].get("status") == "active"]
    pool = active or entries
    return pool[-1]


def run_new(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    reason = sanitize_text(args.reason)
    if not reason:
        raise ValueError("--reason 不能为空")
    date = parse_local_date(args.date) if args.date else local_date()
    entries = version_entries(project)
    next_number = (entries[-1]["number"] + 1) if entries else 1
    short = f"v{next_number:03d}"
    dir_name = f"{short}-{date}"

    parent_entry = None
    if args.from_version:
        parent_entry = resolve_version(project, args.from_version)
        if parent_entry is None:
            raise ValueError(f"找不到来源简历版本：{args.from_version}")
    elif entries:
        parent_entry = latest_entry(project)

    root = project / "简历"
    root.mkdir(parents=True, exist_ok=True)
    target = root / dir_name
    if target.exists():
        raise ValueError(f"简历版本目录已存在：{target}")
    target.mkdir(parents=True)

    parent_meta = parent_entry["meta"] if parent_entry else {}
    export_suffixes = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
    if parent_entry:
        ensure_no_links(parent_entry["dir"], "简历版本目录")
        for item in parent_entry["dir"].iterdir():
            if item.name in ("meta.json", "变更记录.md"):
                continue
            if (
                item.is_file()
                and item.name.lower().startswith("resume")
                and item.suffix.lower() in export_suffixes
            ):
                continue
            destination = target / item.name
            if item.is_dir():
                shutil.copytree(item, destination, symlinks=True)
            else:
                shutil.copy2(item, destination)

    meta = {
        "version": short,
        "created_at": now_iso(),
        "parent": parent_entry["short"] if parent_entry else None,
        "reason": reason,
        "target_role": args.target_role if args.target_role is not None else parent_meta.get("target_role", ""),
        "template": args.template if args.template is not None else parent_meta.get("template"),
        "generated_at": None,
        "status": "active",
    }
    atomic_write_json(target / "meta.json", meta)
    change_log = (
        "# 变更记录\n\n"
        f"## {date}\n\n"
        f"- 新建版本 {short}（父版本：{parent_entry['short'] if parent_entry else '无'}）：{reason}\n"
    )
    atomic_write_text(target / "变更记录.md", change_log)

    for entry in entries:
        if entry["meta"].get("status") == "active":
            entry["meta"]["status"] = "archived"
            atomic_write_json(entry["dir"] / "meta.json", entry["meta"])

    print(
        json.dumps(
            {
                "version": short,
                "dir": str(target),
                "dir_name": dir_name,
                "parent": meta["parent"],
                "status": meta["status"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_latest(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    entry = latest_entry(project)
    if entry is None:
        raise ValueError("还没有简历版本，先运行 resume.py new")
    print(
        json.dumps(
            {
                "version": entry["meta"].get("version") or entry["short"],
                "dir": str(entry["dir"]),
                "dir_name": entry["dir"].name,
                "status": entry["meta"].get("status"),
                "meta": entry["meta"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_backup(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    summary = sanitize_text(args.summary)
    if not summary:
        raise ValueError("--summary 不能为空")
    entry = latest_entry(project)
    if entry is None:
        raise ValueError("还没有简历版本，先运行 resume.py new")
    ensure_no_links(entry["dir"], "简历版本目录")
    version_label = entry["short"]
    if not re.fullmatch(r"v\d{3,}", version_label):
        raise ValueError(f"简历版本目录名无效：{entry['dir'].name}")
    backups_root = project / ".egg-work" / "backups" / "resume" / version_label
    backups_root.mkdir(parents=True, exist_ok=True)
    stamp = utc_stamp()
    destination = backups_root / stamp
    index = 2
    while destination.exists():
        destination = backups_root / f"{stamp}_{index}"
        index += 1
    shutil.copytree(entry["dir"], destination, symlinks=True)

    change_log_path = entry["dir"] / "变更记录.md"
    date = local_date()
    existing = change_log_path.read_text(encoding="utf-8") if change_log_path.is_file() else "# 变更记录\n"
    updated = existing.rstrip("\n") + f"\n\n## {date}\n\n- 备份后小改动：{summary}\n"
    atomic_write_text(change_log_path, updated)
    print(
        json.dumps(
            {
                "version": version_label,
                "dir": str(entry["dir"]),
                "backup_dir": str(destination),
                "change_log": str(change_log_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="简历版本管理与备份")
    subparsers = parser.add_subparsers(dest="command", required=True)

    new_parser = subparsers.add_parser("new", help="创建新简历版本")
    new_parser.add_argument("--project", required=True)
    new_parser.add_argument("--reason", required=True)
    new_parser.add_argument("--from", dest="from_version")
    new_parser.add_argument("--date")
    new_parser.add_argument("--target-role")
    new_parser.add_argument("--template")
    new_parser.set_defaults(handler=run_new)

    latest_parser = subparsers.add_parser("latest", help="返回当前 active 最大版本")
    latest_parser.add_argument("--project", required=True)
    latest_parser.set_defaults(handler=run_latest)

    backup_parser = subparsers.add_parser("backup", help="备份当前版本并追加变更记录")
    backup_parser.add_argument("--project", required=True)
    backup_parser.add_argument("--summary", required=True)
    backup_parser.set_defaults(handler=run_backup)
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
