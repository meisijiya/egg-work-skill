from __future__ import annotations

import argparse
import hashlib
import json
import math
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from egg_common import (
    atomic_write_json,
    atomic_write_text,
    identity_key,
    job_records,
    local_date,
    normalize_url,
    now_iso,
    read_json,
    require_dict,
    resolve_batch_dir,
    sanitize_name,
    sanitize_text,
    unique_dir,
    write_json_if_changed,
)

ALLOWED_TRANSITIONS = {
    "pending": {"archived", "needs_confirmation", "risk_paused", "skipped"},
    "archived": {"filling", "needs_confirmation", "skipped"},
    "filling": {"ready", "risk_paused", "needs_confirmation", "failed"},
    "ready": {"submitting", "risk_paused", "needs_confirmation"},
    "submitting": {"submitted", "submitted_unverified"},
    "risk_paused": {"archived", "filling", "needs_confirmation", "skipped"},
    "needs_confirmation": {"archived", "filling", "skipped"},
    "submitted_unverified": {"submitted", "failed"},
    "submitted": set(),
    "failed": set(),
    "skipped": set(),
}

ACTIVE_STATUSES = (
    "archived",
    "filling",
    "ready",
    "submitting",
    "risk_paused",
    "needs_confirmation",
    "submitted_unverified",
)

JOB_REQUIRED_FIELDS = (
    "id",
    "source_url",
    "platform",
    "company",
    "title",
    "location",
    "salary",
    "employment_type",
    "jd_summary",
)
JOB_OPTIONAL_FIELDS = ("action", "greeting")
JOB_FIELDS = JOB_REQUIRED_FIELDS + JOB_OPTIONAL_FIELDS
JOB_ACTIONS = ("form", "greeting_and_resume", "resume_only", "greeting_only")
GREETING_ACTIONS = ("greeting_and_resume", "greeting_only")
BOSS_PLATFORM_MARKERS = ("boss", "直聘")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
UPLOADABLE_RESUME_SUFFIXES = IMAGE_SUFFIXES | {".pdf"}


def is_boss_platform(platform: object, source_url: object = None) -> bool:
    text = str(platform or "").strip().lower()
    if any(marker in text for marker in BOSS_PLATFORM_MARKERS):
        return True
    if isinstance(source_url, str) and source_url.strip():
        host = (urlsplit(source_url.strip()).hostname or "").lower()
        if host == "zhipin.com" or host.endswith(".zhipin.com"):
            return True
    return False


def find_resume_version_dirs(project: Path, version: str) -> list[Path]:
    root = project / "简历"
    if not root.is_dir():
        return []
    value = version.strip()
    if not value:
        return []
    matches = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        if entry.name == value or entry.name.startswith(f"{value}-"):
            matches.append(entry)
    return matches


def resume_version_exists(project: Path, version: str) -> bool:
    return bool(find_resume_version_dirs(project, version))


def version_has_uploadable_resume(directory: Path, require_image: bool = False) -> bool:
    suffixes = IMAGE_SUFFIXES if require_image else UPLOADABLE_RESUME_SUFFIXES
    for item in directory.iterdir():
        if not item.is_file():
            continue
        name = item.name.lower()
        if name.startswith("resume") and item.suffix.lower() in suffixes:
            return True
    return False


def resume_export_stale_errors(directories: list[Path], version: str) -> list[str]:
    html_mtimes: list[float] = []
    exports: list[tuple[Path, float]] = []
    for directory in directories:
        for item in directory.iterdir():
            if not item.is_file():
                continue
            name = item.name.lower()
            if name == "resume.html":
                html_mtimes.append(item.stat().st_mtime)
            elif name.startswith("resume") and item.suffix.lower() in UPLOADABLE_RESUME_SUFFIXES:
                exports.append((item, item.stat().st_mtime))
    if not html_mtimes:
        return []
    html_time = max(html_mtimes)
    stale = [item.name for item, mtime in exports if mtime < html_time]
    if stale:
        return [
            f"简历版本 {version} 的导出文件早于 resume.html：{', '.join(sorted(stale))}，需从当前 HTML 重新导出"
        ]
    return []


SNAPSHOT_IGNORED = {"meta.json", "变更记录.md"}


def resume_version_snapshot(directory: Path) -> list[dict]:
    files = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(directory).as_posix()
        if relative in SNAPSHOT_IGNORED:
            continue
        files.append(
            {
                "path": relative,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    return files


def resolve_resume_version_dir(project: Path, version: str) -> Path | None:
    directories = find_resume_version_dirs(project, version)
    if not directories:
        return None
    directories.sort(key=lambda item: item.name)
    return directories[0]


def resume_snapshot_errors(project: Path, plan: dict) -> list[str]:
    snapshot = plan.get("resume_snapshot")
    if not isinstance(snapshot, dict):
        return ["plan.resume_snapshot 缺失，无法确认固定简历版本内容"]
    expected = snapshot.get("files")
    directory_name = snapshot.get("directory")
    if not isinstance(expected, list) or not isinstance(directory_name, str) or not directory_name:
        return ["plan.resume_snapshot 结构无效"]
    root = (project / "简历").resolve()
    target = (root / directory_name).resolve()
    if target.parent != root or not target.is_dir():
        return [f"固定简历版本目录不存在：{directory_name}"]
    current = resume_version_snapshot(target)
    if current != expected:
        return [
            f"固定简历版本 {directory_name} 的内容与批次创建时不一致，请恢复该版本文件或新建批次与简历版本"
        ]
    return []


def resume_uploadable_errors(project: Path, version: str, require_image: bool = False) -> list[str]:
    directories = find_resume_version_dirs(project, version)
    if not directories:
        return [f"简历版本不存在：{version}"]
    if not any(version_has_uploadable_resume(directory, require_image) for directory in directories):
        if require_image:
            return [f"简历版本 {version} 缺少 Boss 直聘需要的简历图片（resume.png/.jpg/.jpeg/.webp）"]
        return [f"简历版本 {version} 缺少可上传的简历文件（resume.pdf 或 resume 图片）"]
    return resume_export_stale_errors(directories, version)


def resume_active_errors(project: Path, version: str) -> list[str]:
    from resume import latest_entry, resolve_version

    entry = resolve_version(project, version)
    if entry is None:
        return [f"简历版本不存在：{version}"]
    if entry["meta"].get("status") != "active":
        return [f"简历版本 {entry['dir'].name} 不是 active 状态，新批次必须使用最新 active 版本"]
    latest = latest_entry(project)
    if latest is not None and latest["dir"].name != entry["dir"].name:
        return [
            f"新批次必须使用最新 active 版本 {latest['dir'].name}，当前指定 {entry['dir'].name}"
        ]
    return []


def plan_requires_resume_image(jobs: list) -> bool:
    return any(
        isinstance(job, dict) and is_boss_platform(job.get("platform"), job.get("source_url"))
        for job in jobs
    )


def load_plan_state(batch_dir: Path) -> tuple[dict, dict]:
    plan = require_dict(read_json(batch_dir / "plan.json"), "plan.json")
    state = require_dict(read_json(batch_dir / "state.json"), "state.json")
    return plan, state


def plan_integrity_digest(plan: dict) -> str:
    clone = json.loads(json.dumps(plan, ensure_ascii=False))
    authorization = clone.get("authorization")
    if isinstance(authorization, dict):
        authorization.pop("integrity_sha256", None)
    text = json.dumps(clone, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved_plan_errors(plan: dict) -> list[str]:
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("approved") is not True:
        return []
    stored = authorization.get("integrity_sha256")
    if not isinstance(stored, str) or stored != plan_integrity_digest(plan):
        return ["plan.json 在批准后被修改或缺少批准完整性摘要，拒绝执行"]
    return []


def interval_errors(value: object, label: str = "plan.interval_seconds") -> list[str]:
    if not isinstance(value, dict):
        return [f"{label} 必须是对象"]
    low = value.get("min")
    high = value.get("max")
    if (
        not isinstance(low, int)
        or isinstance(low, bool)
        or not isinstance(high, int)
        or isinstance(high, bool)
    ):
        return [f"{label}.min 与 max 必须是整数"]
    if low < 30:
        return [f"{label}.min 不得小于 30 秒"]
    if high < low:
        return [f"{label}.max 不得小于 min"]
    return []


def normalize_criteria(raw: dict) -> dict:
    max_jobs = raw.get("max_jobs")
    if not isinstance(max_jobs, int) or isinstance(max_jobs, bool) or max_jobs < 1:
        raise ValueError("criteria.max_jobs 必须是正整数")
    regions = raw.get("regions", [])
    platforms = raw.get("platforms", [])
    excludes = raw.get("excludes", [])
    for label, value in (("regions", regions), ("platforms", platforms), ("excludes", excludes)):
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"criteria.{label} 必须是字符串数组")
    return {
        "direction": str(raw.get("direction", "")),
        "regions": regions,
        "employment_type": str(raw.get("employment_type", "")),
        "salary": str(raw.get("salary", "")),
        "platforms": platforms,
        "excludes": excludes,
        "max_jobs": max_jobs,
    }


def normalize_jobs(raw: object) -> list[dict]:
    if isinstance(raw, dict):
        raw = raw.get("jobs")
    if not isinstance(raw, list):
        raise ValueError("jobs 文件必须是数组或包含 jobs 数组的对象")
    jobs = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"jobs[{index}] 必须是对象")
        job = {}
        for field in JOB_REQUIRED_FIELDS:
            if field == "id":
                value = str(item.get("id") or f"job-{index}").strip() or f"job-{index}"
            else:
                value = str(item.get(field, "") or "")
            job[field] = value
        action = str(item.get("action") or "form").strip().lower()
        job["action"] = action
        job["greeting"] = str(item.get("greeting") or "").strip()
        jobs.append(job)
    return jobs


def validate_job_actions(jobs: list[dict]) -> list[str]:
    errors = []
    for index, job in enumerate(jobs, start=1):
        if not isinstance(job, dict):
            continue
        job_id = str(job.get("id") or f"job-{index}")
        action = str(job.get("action") or "form").strip().lower()
        if action not in JOB_ACTIONS:
            errors.append(f"岗位 {job_id} 的 action 无效：{action}，可选：{', '.join(JOB_ACTIONS)}")
            continue
        greeting = str(job.get("greeting") or "").strip()
        source_url = str(job.get("source_url") or "").strip()
        if source_url:
            scheme = urlsplit(source_url).scheme.lower()
            if scheme not in ("http", "https"):
                errors.append(f"岗位 {job_id} 的 source_url 必须是 http(s) 地址：{source_url}")
        is_boss = is_boss_platform(job.get("platform"), source_url)
        if is_boss and action != "greeting_and_resume":
            errors.append(f"岗位 {job_id} 属于 Boss 直聘，投递动作必须为 greeting_and_resume")
        if (action in GREETING_ACTIONS or is_boss) and not greeting:
            errors.append(f"岗位 {job_id} 需要投递前确认过的招呼语 greeting")
    return errors


def check_plan_duplicates(
    project: Path,
    jobs: list[dict],
    batch_id: str | None,
) -> list[str]:
    errors = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_keys: set[tuple[str, str, str]] = set()
    for job in jobs:
        if not isinstance(job, dict):
            continue
        job_id = str(job.get("id", "") or "")
        if job_id in seen_ids:
            errors.append(f"岗位 id 重复：{job_id}")
        seen_ids.add(job_id)
        url = normalize_url(str(job.get("source_url", "")))
        if url:
            if url in seen_urls:
                errors.append(f"岗位 URL 重复：{url}")
            seen_urls.add(url)
        key = identity_key(job.get("platform"), job.get("company"), job.get("title"))
        if key in seen_keys:
            errors.append(f"同平台同公司同职位重复：{key[0]}|{key[1]}|{key[2]}")
        seen_keys.add(key)

    existing = []
    for job_dir, meta in job_records(project):
        if meta.get("status") in ("skipped", "failed"):
            continue
        if batch_id and meta.get("batch_id") == batch_id:
            continue
        existing.append((job_dir, meta))

    for job in jobs:
        if not isinstance(job, dict):
            continue
        url = normalize_url(str(job.get("source_url", "")))
        key = identity_key(job.get("platform"), job.get("company"), job.get("title"))
        for job_dir, meta in existing:
            if url and normalize_url(str(meta.get("source_url", ""))) == url:
                errors.append(f"岗位 URL 与已有记录重复：{url}（{job_dir.name}）")
                break
            if identity_key(meta.get("platform"), meta.get("company"), meta.get("title")) == key:
                errors.append(
                    f"岗位与已有记录同平台同公司同职位重复：{key[0]}|{key[1]}|{key[2]}（{job_dir.name}）"
                )
                break
    return errors


def load_interval(project: Path) -> dict:
    config_path = project / ".egg-work" / "config.json"
    if config_path.is_file():
        try:
            config = read_json(config_path)
        except ValueError:
            config = None
        if isinstance(config, dict):
            defaults = config.get("defaults")
            if isinstance(defaults, dict):
                interval = defaults.get("interval_seconds")
                if isinstance(interval, dict):
                    low = interval.get("min")
                    high = interval.get("max")
                    if (
                        isinstance(low, int)
                        and isinstance(high, int)
                        and not isinstance(low, bool)
                        and not isinstance(high, bool)
                        and 30 <= low <= high
                    ):
                        return {"min": low, "max": high}
    return {"min": 120, "max": 480}


def run_create(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    criteria_path = Path(args.criteria).expanduser()
    jobs_path = Path(args.jobs).expanduser()
    criteria = normalize_criteria(require_dict(read_json(criteria_path), "criteria"))
    jobs = normalize_jobs(read_json(jobs_path))
    if not jobs:
        raise ValueError("jobs 不能为空")
    if len(jobs) > criteria["max_jobs"]:
        raise ValueError(f"岗位数量 {len(jobs)} 超过上限 max_jobs={criteria['max_jobs']}")
    action_errors = validate_job_actions(jobs)
    if action_errors:
        raise ValueError("；".join(action_errors))
    resume_version = (args.resume_version or "").strip()
    if not resume_version:
        raise ValueError("--resume-version 不能为空")
    active_errors = resume_active_errors(project, resume_version)
    if active_errors:
        raise ValueError("；".join(active_errors))
    resume_errors = resume_uploadable_errors(
        project, resume_version, require_image=plan_requires_resume_image(jobs)
    )
    if resume_errors:
        raise ValueError("；".join(resume_errors))
    resume_dir = resolve_resume_version_dir(project, resume_version)
    if resume_dir is None:
        raise ValueError(f"简历版本不存在：{resume_version}")
    resume_snapshot = {
        "directory": resume_dir.name,
        "files": resume_version_snapshot(resume_dir),
    }

    batch_name = sanitize_name(args.name, "未命名批次")
    batch_root = project / "投递" / "批次"
    batch_root.mkdir(parents=True, exist_ok=True)
    batch_id = unique_dir(batch_root, f"{local_date()}_{batch_name}")
    duplicate_errors = check_plan_duplicates(project, jobs, batch_id)
    if duplicate_errors:
        raise ValueError("；".join(duplicate_errors))

    batch_dir = batch_root / batch_id
    batch_dir.mkdir(parents=True)
    stamp = now_iso()
    plan = {
        "schema_version": 1,
        "batch_id": batch_id,
        "created_at": stamp,
        "criteria": criteria,
        "resume_version": resume_version,
        "resume_snapshot": resume_snapshot,
        "interval_seconds": load_interval(project),
        "authorization": {
            "mode": "batch",
            "approved": False,
            "approved_at": None,
            "statement": None,
        },
        "jobs": jobs,
    }
    state = {
        "schema_version": 1,
        "batch_id": batch_id,
        "current_job_id": None,
        "next_eligible_at": None,
        "risk_events": [],
        "stopped": False,
        "stop_reason": None,
        "jobs": {
            job["id"]: {
                "status": "pending",
                "job_dir": None,
                "attempts": 0,
                "updated_at": stamp,
                "note": "",
            }
            for job in jobs
        },
    }
    atomic_write_json(batch_dir / "plan.json", plan)
    atomic_write_json(batch_dir / "state.json", state)
    atomic_write_text(batch_dir / "核对记录.md", f"# 核对记录：{batch_id}\n\n")
    print(
        json.dumps(
            {
                "batch_id": batch_id,
                "batch_dir": str(batch_dir),
                "job_count": len(jobs),
                "resume_version": resume_version,
                "approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def validate_plan_errors(project: Path, plan: dict, state: dict) -> list[str]:
    errors: list[str] = []
    required = (
        "schema_version",
        "batch_id",
        "created_at",
        "criteria",
        "resume_version",
        "interval_seconds",
        "authorization",
        "jobs",
    )
    for key in required:
        if key not in plan:
            errors.append(f"plan.json 缺少字段：{key}")
    jobs = plan.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        errors.append("plan.jobs 必须是非空数组")
        jobs = []
    for index, job in enumerate(jobs, start=1):
        if not isinstance(job, dict):
            errors.append(f"plan.jobs[{index}] 必须是对象")
            continue
        missing = [field for field in JOB_REQUIRED_FIELDS if field not in job]
        if missing:
            errors.append(f"plan.jobs[{index}] 缺少字段：{', '.join(missing)}")
        for field in JOB_REQUIRED_FIELDS + JOB_OPTIONAL_FIELDS:
            if field in job and not isinstance(job[field], str):
                errors.append(f"plan.jobs[{index}].{field} 必须是字符串")
        if isinstance(job.get("id"), str) and not job["id"].strip():
            errors.append(f"plan.jobs[{index}].id 不能为空")
    if jobs:
        errors.extend(validate_job_actions(jobs))
    errors.extend(interval_errors(plan.get("interval_seconds")))

    criteria = plan.get("criteria")
    max_jobs = None
    if not isinstance(criteria, dict):
        errors.append("plan.criteria 必须是对象")
    else:
        for key in ("direction", "regions", "employment_type", "salary", "platforms", "excludes", "max_jobs"):
            if key not in criteria:
                errors.append(f"plan.criteria 缺少字段：{key}")
        max_jobs = criteria.get("max_jobs")
        if not isinstance(max_jobs, int) or isinstance(max_jobs, bool) or max_jobs < 1:
            errors.append("plan.criteria.max_jobs 必须是正整数")
            max_jobs = None

    if max_jobs is not None and jobs and len(jobs) > max_jobs:
        errors.append(f"岗位数量 {len(jobs)} 超过上限 max_jobs={max_jobs}")

    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("mode") != "batch":
        errors.append("plan.authorization.mode 必须是 batch")
    elif authorization.get("approved") is True:
        errors.extend(approved_plan_errors(plan))

    batch_id = plan.get("batch_id") if isinstance(plan.get("batch_id"), str) else None
    if jobs:
        errors.extend(check_plan_duplicates(project, jobs, batch_id))

    resume_version = plan.get("resume_version")
    if not isinstance(resume_version, str) or not resume_version.strip():
        errors.append("plan.resume_version 必须是非空字符串")
    else:
        errors.extend(
            resume_uploadable_errors(
                project, resume_version, require_image=plan_requires_resume_image(jobs)
            )
        )
        errors.extend(resume_snapshot_errors(project, plan))

    state_jobs = state.get("jobs")
    if not isinstance(state_jobs, dict):
        errors.append("state.jobs 必须是对象")
        state_jobs = {}
    plan_job_ids = {str(job.get("id")) for job in jobs if isinstance(job, dict)}
    for job_id in plan_job_ids:
        if job_id not in state_jobs:
            errors.append(f"state.jobs 缺少岗位：{job_id}")
    for job_id, entry in state_jobs.items():
        if job_id not in plan_job_ids:
            errors.append(f"state.jobs 包含计划外岗位：{job_id}")
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("status"), str)
            or entry.get("status") not in ALLOWED_TRANSITIONS
        ):
            errors.append(f"state.jobs[{job_id}].status 非法")
    return errors


def run_approve(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    batch_dir = resolve_batch_dir(project, args.batch)
    plan, state = load_plan_state(batch_dir)
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict):
        raise ValueError("plan.json 缺少 authorization")
    if authorization.get("approved") is True:
        raise ValueError("批次已经批准，plan.json 审批后只读")
    statement = args.statement.strip()
    if not statement:
        raise ValueError("--statement 不能为空")
    errors = validate_plan_errors(project, plan, state)
    if errors:
        raise ValueError("计划校验失败，拒绝批准：" + "；".join(errors))
    authorization["approved"] = True
    authorization["approved_at"] = now_iso()
    authorization["statement"] = statement
    authorization["integrity_sha256"] = plan_integrity_digest(plan)
    atomic_write_json(batch_dir / "plan.json", plan)
    print(
        json.dumps(
            {
                "batch_id": plan.get("batch_id"),
                "approved": True,
                "approved_at": authorization["approved_at"],
                "statement": statement,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_validate(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    batch_dir = resolve_batch_dir(project, args.batch)
    plan, state = load_plan_state(batch_dir)
    errors = validate_plan_errors(project, plan, state)
    payload = {"batch_id": plan.get("batch_id"), "valid": not errors, "errors": errors}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def parse_eligible(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def run_next(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    batch_dir = resolve_batch_dir(project, args.batch)
    plan, state = load_plan_state(batch_dir)
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("approved") is not True:
        raise ValueError("批次尚未批准，next 拒绝执行")
    integrity_errors = approved_plan_errors(plan)
    if integrity_errors:
        raise ValueError("；".join(integrity_errors))
    snapshot_errors = resume_snapshot_errors(project, plan)
    if snapshot_errors:
        raise ValueError("；".join(snapshot_errors))
    if state.get("stopped") is True:
        raise ValueError("同一批次已出现两次风控，批次已停止；需用户决定后运行 batch.py reopen 恢复")
    jobs = plan.get("jobs")
    state_jobs = state.get("jobs")
    if not isinstance(jobs, list) or not isinstance(state_jobs, dict):
        raise ValueError("plan.json 或 state.json 结构无效")

    def job_payload(job: dict) -> dict:
        return {field: job.get(field) for field in JOB_FIELDS}

    active_job = None
    for job in jobs:
        entry = state_jobs.get(job.get("id"))
        if isinstance(entry, dict) and entry.get("status") in ("submitting", "submitted_unverified"):
            active_job = (job, entry)
            break
    if active_job is None:
        current_id = state.get("current_job_id")
        current_entry = state_jobs.get(current_id) if isinstance(current_id, str) else None
        if isinstance(current_entry, dict) and current_entry.get("status") in ACTIVE_STATUSES:
            current_job = next(
                (job for job in jobs if isinstance(job, dict) and job.get("id") == current_id),
                None,
            )
            if current_job is not None:
                active_job = (current_job, current_entry)
    if active_job is None:
        for job in jobs:
            entry = state_jobs.get(job.get("id"))
            if isinstance(entry, dict) and entry.get("status") in ACTIVE_STATUSES:
                active_job = (job, entry)
                break
    if active_job is not None:
        job, entry = active_job
        state["current_job_id"] = job.get("id")
        changed = write_json_if_changed(batch_dir / "state.json", state)
        status = entry.get("status")
        payload = {
            "batch_id": plan.get("batch_id"),
            "action": "continue",
            "job": job_payload(job),
            "state": entry,
            "status": status,
            "needs_recovery": status in ("submitting", "submitted_unverified"),
            "wait_seconds": 0,
            "state_updated": changed,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    pending_job = None
    for job in jobs:
        entry = state_jobs.get(job.get("id"))
        if isinstance(entry, dict) and entry.get("status") == "pending":
            pending_job = (job, entry)
            break
    if pending_job is None:
        state["current_job_id"] = None
        changed = write_json_if_changed(batch_dir / "state.json", state)
        print(
            json.dumps(
                {
                    "batch_id": plan.get("batch_id"),
                    "action": "done",
                    "job": None,
                    "status": None,
                    "needs_recovery": False,
                    "wait_seconds": 0,
                    "state_updated": changed,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    eligible = parse_eligible(state.get("next_eligible_at"))
    now_dt = datetime.now(timezone.utc)
    if eligible is not None and now_dt < eligible:
        wait_seconds = max(1, math.ceil((eligible - now_dt).total_seconds()))
        state["current_job_id"] = None
        changed = write_json_if_changed(batch_dir / "state.json", state)
        print(
            json.dumps(
                {
                    "batch_id": plan.get("batch_id"),
                    "action": "wait",
                    "job": None,
                    "status": None,
                    "needs_recovery": False,
                    "wait_seconds": wait_seconds,
                    "next_eligible_at": state.get("next_eligible_at"),
                    "state_updated": changed,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    job, entry = pending_job
    state["current_job_id"] = job.get("id")
    changed = write_json_if_changed(batch_dir / "state.json", state)
    print(
        json.dumps(
            {
                "batch_id": plan.get("batch_id"),
                "action": "submit_next",
                "job": job_payload(job),
                "state": entry,
                "status": entry.get("status"),
                "needs_recovery": False,
                "wait_seconds": 0,
                "state_updated": changed,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def resolve_job_dir(project: Path, value: str) -> Path:
    raw = Path(value).expanduser()
    candidates = [raw] if raw.is_absolute() else [project / raw, project / "投递" / value]
    root = (project / "投递").resolve()
    for candidate in candidates:
        if candidate.is_dir():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root) or resolved == root:
                raise ValueError(f"岗位目录必须位于项目 投递/ 目录内：{value}")
            return resolved
    raise ValueError(f"找不到岗位目录：{value}")


def write_state_and_meta(batch_dir: Path, state: dict, meta_path: Path | None, meta: dict | None) -> None:
    pairs: list[tuple[Path, dict]] = [(batch_dir / "state.json", state)]
    if meta_path is not None and meta is not None:
        pairs.append((meta_path, meta))
    originals = {path: path.read_bytes() if path.is_file() else None for path, _ in pairs}
    written: list[Path] = []
    try:
        for path, data in pairs:
            atomic_write_json(path, data)
            written.append(path)
    except BaseException:
        from egg_common import atomic_write_bytes

        for path in reversed(written):
            old = originals.get(path)
            try:
                if old is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic_write_bytes(path, old)
            except OSError:
                pass
        raise


def resolve_transition_job_dir(
    project: Path,
    args: argparse.Namespace,
    entry: dict,
    plan: dict,
    state_jobs: dict,
    job: dict,
) -> tuple[Path | None, dict | None]:
    job_id = str(job.get("id"))
    job_dir: Path | None = None
    if args.job_dir:
        job_dir = resolve_job_dir(project, args.job_dir)
    elif entry.get("job_dir"):
        job_dir = resolve_job_dir(project, str(entry["job_dir"]))
    if job_dir is None:
        return None, None
    if args.job_dir and entry.get("job_dir"):
        recorded = resolve_job_dir(project, str(entry["job_dir"]))
        if recorded != job_dir:
            raise ValueError(f"岗位目录与已绑定目录不一致：{job_dir} != {recorded}")
    for other_id, other in state_jobs.items():
        if other_id == job_id or not isinstance(other, dict) or not other.get("job_dir"):
            continue
        try:
            other_dir = resolve_job_dir(project, str(other["job_dir"]))
        except ValueError:
            continue
        if other_dir == job_dir:
            raise ValueError(f"岗位目录已绑定到其他岗位：{other_id}")
    meta_path = job_dir / "meta.json"
    if not meta_path.is_file():
        raise ValueError(f"岗位目录缺少 meta.json：{job_dir}")
    meta = require_dict(read_json(meta_path), "meta.json")
    if str(meta.get("batch_id") or "") != str(plan.get("batch_id") or ""):
        raise ValueError(
            f"岗位目录 meta.json 的 batch_id 与批次不一致：{meta.get('batch_id')} != {plan.get('batch_id')}"
        )
    plan_url = normalize_url(str(job.get("source_url") or ""))
    meta_url = normalize_url(str(meta.get("source_url") or ""))
    if plan_url and meta_url and plan_url != meta_url:
        raise ValueError(f"岗位目录 source_url 与计划不一致：{meta.get('source_url')} != {job.get('source_url')}")
    if str(meta.get("company") or "") != str(job.get("company") or ""):
        raise ValueError(f"岗位目录 company 与计划不一致：{meta.get('company')} != {job.get('company')}")
    if str(meta.get("title") or "") != str(job.get("title") or ""):
        raise ValueError(f"岗位目录 title 与计划不一致：{meta.get('title')} != {job.get('title')}")
    return job_dir, meta


def run_transition(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    batch_dir = resolve_batch_dir(project, args.batch)
    plan, state = load_plan_state(batch_dir)
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("approved") is not True:
        raise ValueError("批次尚未批准，不能执行状态流转")
    integrity_errors = approved_plan_errors(plan)
    if integrity_errors:
        raise ValueError("；".join(integrity_errors))
    snapshot_errors = resume_snapshot_errors(project, plan)
    if snapshot_errors:
        raise ValueError("；".join(snapshot_errors))
    if state.get("stopped") is True:
        raise ValueError("同一批次已出现两次风控，批次已停止；需用户决定后运行 batch.py reopen 恢复")
    jobs = plan.get("jobs")
    state_jobs = state.get("jobs")
    if not isinstance(jobs, list) or not isinstance(state_jobs, dict):
        raise ValueError("plan.json 或 state.json 结构无效")
    job = next((item for item in jobs if isinstance(item, dict) and item.get("id") == args.job), None)
    if job is None:
        raise ValueError(f"计划中不存在岗位：{args.job}")
    entry = state_jobs.get(args.job)
    if not isinstance(entry, dict):
        raise ValueError(f"state.json 中不存在岗位状态：{args.job}")
    current = entry.get("status")
    target = args.to
    if target not in ALLOWED_TRANSITIONS:
        raise ValueError(f"未知状态：{target}")
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        allowed = "、".join(sorted(ALLOWED_TRANSITIONS.get(current, set()))) or "无"
        raise ValueError(f"非法状态流转：{current} → {target}（当前允许：{allowed}）")

    other_active = [
        job_id
        for job_id, other in state_jobs.items()
        if job_id != args.job
        and isinstance(other, dict)
        and other.get("status") in ACTIVE_STATUSES
    ]
    if other_active:
        raise ValueError(f"已有其他活动岗位：{', '.join(map(str, other_active))}，必须串行处理")

    if current == "pending" and target == "archived":
        eligible = parse_eligible(state.get("next_eligible_at"))
        now_dt = datetime.now(timezone.utc)
        if eligible is not None and now_dt < eligible:
            wait_seconds = max(1, math.ceil((eligible - now_dt).total_seconds()))
            raise ValueError(f"距上一岗位提交后的间隔尚未结束，还需等待 {wait_seconds} 秒")

    job_dir, meta = resolve_transition_job_dir(project, args, entry, plan, state_jobs, job)
    meta_path = job_dir / "meta.json" if job_dir is not None else None
    if target in ("archived", "filling", "ready", "submitting", "submitted", "submitted_unverified") and meta is None:
        raise ValueError(
            f"流转到 {target} 需要已绑定的岗位归档目录，请先运行 job.py create 并用 --job-dir 指定该目录"
        )

    stamp = now_iso()
    note = sanitize_text(args.note)
    new_entry = {
        "status": target,
        "job_dir": str(job_dir) if job_dir is not None else entry.get("job_dir"),
        "attempts": int(entry.get("attempts", 0)) + (1 if target == "submitting" else 0),
        "updated_at": stamp,
        "note": note,
    }
    state_jobs[args.job] = new_entry
    if target == "risk_paused":
        risk_events = state.get("risk_events")
        if not isinstance(risk_events, list):
            risk_events = []
        risk_events.append({"job_id": args.job, "at": stamp, "note": note})
        state["risk_events"] = risk_events
        if len(risk_events) >= 2:
            state["stopped"] = True
            state["stop_reason"] = "同一批次出现两次风控"
            state["stopped_at"] = stamp
    if target in ACTIVE_STATUSES:
        state["current_job_id"] = args.job
    elif state.get("current_job_id") == args.job:
        state["current_job_id"] = None

    next_eligible_at = state.get("next_eligible_at")
    if target == "submitted":
        interval = plan.get("interval_seconds")
        if not isinstance(interval, dict):
            interval = {"min": 120, "max": 480}
        low = int(interval.get("min", 120))
        high = int(interval.get("max", 480))
        if high < low:
            high = low
        delta = low + secrets.randbelow(high - low + 1)
        next_eligible_at = (
            datetime.now(timezone.utc) + timedelta(seconds=delta)
        ).isoformat(timespec="seconds")
        state["next_eligible_at"] = next_eligible_at

    if meta is not None:
        meta["status"] = target
        meta["updated_at"] = stamp
        if target == "submitting" and not meta.get("applied_at"):
            meta["applied_at"] = stamp
        if target in ("submitted", "submitted_unverified", "failed", "skipped"):
            meta["result"] = target

    write_state_and_meta(batch_dir, state, meta_path, meta)
    print(
        json.dumps(
            {
                "batch_id": plan.get("batch_id"),
                "job_id": args.job,
                "status": target,
                "state": new_entry,
                "current_job_id": state.get("current_job_id"),
                "next_eligible_at": next_eligible_at,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def run_reopen(args: argparse.Namespace) -> int:
    project = Path(args.project).expanduser().resolve()
    batch_dir = resolve_batch_dir(project, args.batch)
    plan, state = load_plan_state(batch_dir)
    authorization = plan.get("authorization")
    if not isinstance(authorization, dict) or authorization.get("approved") is not True:
        raise ValueError("批次尚未批准，不能执行 reopen")
    integrity_errors = approved_plan_errors(plan)
    if integrity_errors:
        raise ValueError("；".join(integrity_errors))
    if state.get("stopped") is not True:
        raise ValueError("批次未处于两次风控停止状态")
    statement = sanitize_text(args.statement)
    if not statement:
        raise ValueError("--statement 不能为空")
    stamp = now_iso()
    state["stopped"] = False
    state["reopened_at"] = stamp
    state["reopen_statement"] = statement
    state["risk_events"] = []
    write_json_if_changed(batch_dir / "state.json", state)
    print(
        json.dumps(
            {
                "batch_id": plan.get("batch_id"),
                "stopped": False,
                "reopened_at": stamp,
                "statement": statement,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="投递批次计划与状态机")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="创建未批准的批次计划")
    create_parser.add_argument("--project", required=True)
    create_parser.add_argument("--name", required=True)
    create_parser.add_argument("--criteria", required=True)
    create_parser.add_argument("--resume-version", required=True)
    create_parser.add_argument("--jobs", required=True)
    create_parser.set_defaults(handler=run_create)

    approve_parser = subparsers.add_parser("approve", help="写入用户批准声明")
    approve_parser.add_argument("--project", required=True)
    approve_parser.add_argument("--batch", required=True)
    approve_parser.add_argument("--statement", required=True)
    approve_parser.set_defaults(handler=run_approve)

    validate_parser = subparsers.add_parser("validate", help="重新校验计划与已有记录")
    validate_parser.add_argument("--project", required=True)
    validate_parser.add_argument("--batch", required=True)
    validate_parser.set_defaults(handler=run_validate)

    next_parser = subparsers.add_parser("next", help="返回下一个可执行岗位或等待时间")
    next_parser.add_argument("--project", required=True)
    next_parser.add_argument("--batch", required=True)
    next_parser.set_defaults(handler=run_next)

    transition_parser = subparsers.add_parser("transition", help="执行岗位状态流转")
    transition_parser.add_argument("--project", required=True)
    transition_parser.add_argument("--batch", required=True)
    transition_parser.add_argument("--job", required=True)
    transition_parser.add_argument("--to", required=True)
    transition_parser.add_argument("--note", required=True)
    transition_parser.add_argument("--job-dir")
    transition_parser.set_defaults(handler=run_transition)

    reopen_parser = subparsers.add_parser("reopen", help="用户决定后恢复因两次风控停止的批次")
    reopen_parser.add_argument("--project", required=True)
    reopen_parser.add_argument("--batch", required=True)
    reopen_parser.add_argument("--statement", required=True)
    reopen_parser.set_defaults(handler=run_reopen)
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
