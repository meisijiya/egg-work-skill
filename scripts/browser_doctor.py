from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LINE_RE = re.compile(r"^(ok|FAIL|N/A|warn|warning)\s+(.+?)(?:\s{2,}(.*))?$", re.IGNORECASE)


def find_bsk(explicit: str | None) -> str | None:
    if explicit:
        candidate = Path(explicit).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        return None
    return shutil.which("bsk")


def parse_doctor(output: str) -> dict:
    fails: list[str] = []
    daemon_ok = False
    extension_connected = False
    protocol_ok = True
    rows: list[dict] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = LINE_RE.match(line)
        if not match:
            continue
        status = match.group(1).lower()
        label = match.group(2).strip().lower()
        detail = (match.group(3) or "").strip()
        rows.append({"status": status, "label": label, "detail": detail})
        if status == "fail":
            fails.append(line)
        if status == "ok" and label.startswith("daemon running"):
            daemon_ok = True
        if status == "ok" and label.startswith("extension connected"):
            extension_connected = True
        if (label.startswith("protocol compatible") or label.startswith("browser protocol compatible")) and status != "ok":
            protocol_ok = False
    return {
        "fails": fails,
        "daemon_ok": daemon_ok,
        "extension_connected": extension_connected,
        "protocol_ok": protocol_ok,
        "rows": rows,
    }


def next_steps(result: dict) -> list[str]:
    steps: list[str] = []
    if not result["daemon_ok"]:
        steps.append("启动 bsk daemon：在宿主后台任务运行 bsk daemon start --foreground，客户端调用设置 BSK_AUTO_START=0")
    if not result["extension_connected"]:
        steps.append("请用户在浏览器安装并启用 BrowserSkill 扩展，打开扩展面板确认连接开关已开启且端口与本地 daemon 一致（默认 52800），必要时保存配对链接")
    if not result.get("protocol_ok", True):
        steps.append("协议不兼容：升级 bsk CLI 与浏览器扩展到匹配版本后重新运行 browser_doctor.py check")
    if result["fails"]:
        steps.append("按 doctor 的 FAIL 行提示逐项修复后重新运行 browser_doctor.py check")
    return steps


def run_check(args: argparse.Namespace) -> int:
    bsk_path = find_bsk(args.bsk)
    if not bsk_path:
        payload = {
            "ok": False,
            "bsk": None,
            "daemon_ok": False,
            "extension_connected": False,
            "protocol_ok": False,
            "fails": ["找不到 bsk CLI"],
            "rows": [],
            "next_steps": ["按 references/initialization.md 安装 bsk CLI 后重试"],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    try:
        proc = subprocess.run(
            [bsk_path, "doctor"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=args.timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        payload = {
            "ok": False,
            "bsk": bsk_path,
            "daemon_ok": False,
            "extension_connected": False,
            "protocol_ok": False,
            "fails": [f"无法运行 bsk doctor：{exc}"],
            "rows": [],
            "next_steps": ["检查 bsk 可执行文件后重试"],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    parsed = parse_doctor(output)
    if proc.returncode != 0:
        parsed["fails"].append(f"bsk doctor 退出码非零：{proc.returncode}")
    ok = (
        not parsed["fails"]
        and parsed["daemon_ok"]
        and parsed["extension_connected"]
        and parsed["protocol_ok"]
    )
    payload = {
        "ok": ok,
        "bsk": bsk_path,
        "daemon_ok": parsed["daemon_ok"],
        "extension_connected": parsed["extension_connected"],
        "protocol_ok": parsed["protocol_ok"],
        "fails": parsed["fails"],
        "rows": parsed["rows"],
        "next_steps": [] if ok else next_steps(parsed),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="检查 bsk CLI 与浏览器扩展连接状态")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check", help="运行 bsk doctor 并输出连接检查结果")
    check_parser.add_argument("--bsk", help="bsk 可执行文件路径；省略时从 PATH 解析")
    check_parser.add_argument("--timeout", type=int, default=60)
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
