from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

from egg_common import (
    atomic_write_bytes,
    atomic_write_json,
    identity_key,
    job_records,
    normalize_url,
    now_iso,
    parse_local_date,
    read_json,
    sanitize_name,
    unique_dir,
)

SUMMARY_FIELDS = (
    "job_id",
    "company",
    "title",
    "location",
    "salary",
    "employment_type",
    "platform",
    "source_url",
    "resume_version",
    "batch_id",
    "status",
    "applied_at",
    "result",
)


def find_duplicate(project: Path, url: str, platform: str, company: str, title: str):
    key = identity_key(platform, company, title)
    for job_dir, meta in job_records(project):
        if meta.get("status") in ("skipped", "failed"):
            continue
        if url and normalize_url(str(meta.get("source_url", ""))) == url:
            return job_dir, meta
        if identity_key(meta.get("platform"), meta.get("company"), meta.get("title")) == key:
            return job_dir, meta
    return None


def run_create(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    company = (args.company or "").strip()
    title = (args.title or "").strip()
    platform = (args.platform or "").strip()
    if not platform:
        raise ValueError("--platform 不能为空")
    date = parse_local_date(args.date)
    jd_file = Path(args.jd_file).expanduser()
    if not jd_file.is_file():
        raise ValueError(f"JD 文件不存在：{jd_file}")
    resume_version = (args.resume_version or "").strip()
    if not resume_version:
        raise ValueError("--resume-version 不能为空")
    url = normalize_url(args.url)
    if args.url and args.url.strip():
        scheme = urlsplit(args.url.strip()).scheme.lower()
        if scheme not in ("http", "https"):
            raise ValueError(f"--url 必须是 http(s) 地址：{args.url}")

    duplicate = find_duplicate(project, url, platform, company, title)
    if duplicate and not args.allow_duplicate:
        existing_dir, meta = duplicate
        print(
            json.dumps(
                {
                    "duplicate": True,
                    "job_id": existing_dir.name,
                    "job_dir": str(existing_dir),
                    "status": meta.get("status"),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print(f"错误：发现重复岗位记录，已有目录 {existing_dir}", file=sys.stderr)
        return 2

    jobs_root = project / "投递"
    jobs_root.mkdir(parents=True, exist_ok=True)
    company_part = sanitize_name(company, "未命名公司", max_len=40)
    title_part = sanitize_name(title, "未命名职位", max_len=40)
    dir_name = unique_dir(jobs_root, f"{date}_{company_part}_{title_part}")
    job_dir = jobs_root / dir_name
    (job_dir / "attachments").mkdir(parents=True, exist_ok=True)
    (job_dir / "面试").mkdir(parents=True, exist_ok=True)

    atomic_write_bytes(job_dir / "jd.md", jd_file.read_bytes())
    stamp = now_iso()
    meta = {
        "schema_version": 1,
        "job_id": dir_name,
        "company": company,
        "title": title,
        "location": (args.location or "").strip(),
        "salary": (args.salary or "").strip(),
        "employment_type": (args.employment_type or "").strip(),
        "platform": platform,
        "source_url": (args.url or "").strip(),
        "resume_version": resume_version,
        "batch_id": (args.batch_id or "").strip() or None,
        "status": "pending",
        "applied_at": None,
        "result": None,
        "created_at": stamp,
        "updated_at": stamp,
        "attachments": [],
    }
    atomic_write_json(job_dir / "meta.json", meta)
    print(json.dumps({"job_id": dir_name, "job_dir": str(job_dir), "meta": meta}, ensure_ascii=False, indent=2))
    return 0


def run_list(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    summaries = []
    for job_dir, meta in job_records(project):
        item = {field: meta.get(field) for field in SUMMARY_FIELDS}
        item["job_dir"] = str(job_dir)
        summaries.append(item)
    print(json.dumps({"count": len(summaries), "jobs": summaries}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="岗位 JD 归档与投递记录查询")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="归档一个岗位 JD 并写入 meta.json")
    create_parser.add_argument("--project", required=True)
    create_parser.add_argument("--company", required=True)
    create_parser.add_argument("--title", required=True)
    create_parser.add_argument("--url", default="")
    create_parser.add_argument("--platform", required=True)
    create_parser.add_argument("--date", required=True)
    create_parser.add_argument("--jd-file", required=True)
    create_parser.add_argument("--resume-version", required=True)
    create_parser.add_argument("--batch-id")
    create_parser.add_argument("--location")
    create_parser.add_argument("--salary")
    create_parser.add_argument("--employment-type")
    create_parser.add_argument("--allow-duplicate", action="store_true")
    create_parser.set_defaults(handler=run_create)

    list_parser = subparsers.add_parser("list", help="列出全部岗位记录摘要")
    list_parser.add_argument("--project", required=True)
    list_parser.set_defaults(handler=run_list)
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
