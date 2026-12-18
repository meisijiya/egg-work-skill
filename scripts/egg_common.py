from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

INVALID_NAME_RE = re.compile(r'[\\/:*?"<>|\s]+')
CREDENTIAL_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|api[_-]?key|cookie|authorization|session[_-]?id)\b"
    r"(\s*[:=：]\s*)(\S+)"
)
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
CN_CREDENTIAL_RE = re.compile(r"(密码|验证码|令牌|会话标识)(\s*[:：=]?\s*)([^\s，。;；]+)")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
MAX_TEXT_LENGTH = 500


def sanitize_text(value: str, limit: int = MAX_TEXT_LENGTH) -> str:
    text = (value or "").strip()
    text = CREDENTIAL_RE.sub(r"\1\2[REDACTED]", text)
    text = BEARER_RE.sub("Bearer [REDACTED]", text)
    text = CN_CREDENTIAL_RE.sub(r"\1\2[REDACTED]", text)
    text = PHONE_RE.sub("[PHONE]", text)
    text = EMAIL_RE.sub("[EMAIL]", text)
    if len(text) > limit:
        text = text[: max(0, limit - 1)] + "…"
    return text


def is_link_path(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    attrs = getattr(info, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse_flag)


def ensure_no_links(root: Path, label: str = "目录") -> None:
    if is_link_path(root):
        raise ValueError(f"{label}包含符号链接或目录联接：{root}")
    if root.is_dir():
        for path in root.rglob("*"):
            if is_link_path(path):
                raise ValueError(f"{label}包含符号链接或目录联接：{path}")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def local_date() -> str:
    return date.today().isoformat()


def parse_local_date(value: str) -> str:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"日期格式必须是 YYYY-MM-DD：{value}") from exc
    return parsed.isoformat()


def sanitize_name(value: str | None, fallback: str, max_len: int | None = None) -> str:
    text = (value or "").strip()
    text = INVALID_NAME_RE.sub("-", text)
    if max_len is not None:
        text = text[:max_len]
    text = text.rstrip(" .")
    if not text:
        return fallback
    return text


def unique_dir(parent: Path, base: str) -> str:
    candidate = base
    index = 2
    while (parent / candidate).exists():
        candidate = f"{base}_{index}"
        index += 1
    return candidate


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            handle.write(text)
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "wb",
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, data: object) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def write_json_if_changed(path: Path, data: object) -> bool:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    atomic_write_text(path, text)
    return True


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"文件不存在：{path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 无效：{path}:{exc.lineno}:{exc.colno}") from exc


def require_dict(value: object, label: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{label} 必须是 JSON 对象")
    return value


def normalize_url(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    parts = urlsplit(text)
    if parts.scheme or parts.netloc:
        return urlunsplit(
            (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, "")
        )
    return text.rstrip("/")


def resolve_batch_dir(project: Path, value: str) -> Path:
    raw = Path(value).expanduser()
    root = (project / "投递" / "批次").resolve()
    candidates = []
    if raw.is_absolute():
        candidates.append(raw)
    candidates.append(project / raw)
    candidates.append(root / value)
    for candidate in candidates:
        if candidate.is_dir():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root) or resolved == root:
                raise ValueError(f"批次目录必须位于项目 投递/批次 内：{value}")
            return resolved
    raise ValueError(f"找不到批次目录：{value}")


def job_records(project: Path) -> list[tuple[Path, dict]]:
    root = project / "投递"
    if not root.is_dir():
        return []
    records = []
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if entry.name == "批次" or not entry.is_dir():
            continue
        meta_path = entry / "meta.json"
        if not meta_path.is_file():
            continue
        try:
            meta = read_json(meta_path)
        except ValueError:
            continue
        if isinstance(meta, dict):
            records.append((entry, meta))
    return records


def identity_key(platform: object, company: object, title: object) -> tuple[str, str, str]:
    return (
        str(platform or "").strip().lower(),
        str(company or "").strip().lower(),
        str(title or "").strip().lower(),
    )
