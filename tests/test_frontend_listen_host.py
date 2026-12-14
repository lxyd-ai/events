"""生产前端只听 127.0.0.1：只在 unit 传 -H；package.json start 与 main 一致。"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "scripts" / "events-frontend.service"
START_SH = ROOT / "scripts" / "start.sh"
DEPLOY_SH = ROOT / "deploy.sh"
DEPLOY_REMOTE_SH = ROOT / "deploy-remote.sh"
PACKAGE_JSON = ROOT / "frontend" / "package.json"
FRONTEND_DIR = ROOT / "frontend"

_LOOPBACK = re.compile(r"https?://(127\.0\.0\.1|localhost)(:\d+)?\b")
_ALL_IFACES = "0.0.0.0"
_FRONTEND_HEALTH_PORT = "3001"
_UNIT_EXEC = "ExecStart=/usr/bin/npm start -- -H 127.0.0.1"


def _unit_text() -> str:
    return UNIT.read_text(encoding="utf-8")


def test_frontend_unit_passes_dash_h_loopback():
    """生产是 next start：绑回环靠 ExecStart -H，不靠 HOSTNAME。"""
    text = _unit_text()
    assert _UNIT_EXEC in text
    assert "Environment=HOSTNAME=" not in text
    exec_lines = [
        line
        for line in text.splitlines()
        if line.startswith("ExecStart=") or line.startswith("Environment=")
    ]
    joined = "\n".join(exec_lines)
    assert _ALL_IFACES not in joined
    assert "-H 0.0.0.0" not in joined
    assert "Environment=PORT=3001" in text


def test_package_json_start_matches_main_default():
    """不写死 -H：本地 npm start 仍默认所有接口。"""
    scripts = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))["scripts"]
    assert scripts["start"] == "next start -p 3001"
    assert "-H" not in scripts["start"]


def test_start_sh_copies_frontend_unit_then_reloads_then_restarts():
    t = START_SH.read_text(encoding="utf-8")
    i_cp = t.index("cp -f \"$SCRIPT_DIR/events-frontend.service\"")
    i_reload = t.index("systemctl daemon-reload")
    i_restart = t.index("systemctl restart events-frontend")
    assert i_cp < i_reload < i_restart


def test_frontend_health_checks_use_loopback_not_public_ip():
    paths = (START_SH, DEPLOY_SH, DEPLOY_REMOTE_SH)
    texts = {path: path.read_text(encoding="utf-8") for path in paths}
    for path, text in texts.items():
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "curl" not in stripped:
                continue
            if _FRONTEND_HEALTH_PORT not in stripped:
                continue
            urls = re.findall(r"https?://[^\s\"']+", stripped)
            assert urls, (path.name, stripped)
            for url in urls:
                assert _LOOPBACK.match(url), (path.name, url)
                assert "47." not in url
                assert _ALL_IFACES not in url


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ss_lines(port: int) -> list[str]:
    result = subprocess.run(
        ["ss", "-ltn"],
        check=True,
        capture_output=True,
        text=True,
    )
    needle = f":{port}"
    return [
        line
        for line in result.stdout.splitlines()
        if needle in line and "LISTEN" in line
    ]


def _wait_ss(port: int, timeout: float = 40.0) -> list[str]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        lines = _ss_lines(port)
        if lines:
            return lines
        time.sleep(0.4)
    raise AssertionError(f"port {port} never appeared in ss -ltn")


def _kill_proc(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=5)


def _start_next(extra_args: list[str], port: int) -> subprocess.Popen[str]:
    cmd = ["npx", "next", "start", "-p", str(port), *extra_args]
    return subprocess.Popen(
        cmd,
        cwd=FRONTEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )


def _binds_loopback_only(lines: list[str], port: int) -> bool:
    joined = "\n".join(lines)
    if f"127.0.0.1:{port}" not in joined:
        return False
    if re.search(rf"0\.0\.0\.0:{port}|\[::\]:{port}|[*]:{port}", joined):
        return False
    return True


def _binds_all_interfaces(lines: list[str], port: int) -> bool:
    joined = "\n".join(lines)
    return bool(
        re.search(rf"0\.0\.0\.0:{port}|[*]:{port}|\[::\]:{port}", joined)
    )


def _frontend_build_ready() -> bool:
    return (FRONTEND_DIR / ".next" / "BUILD_ID").is_file()


def _live_reason() -> str:
    if shutil.which("ss") is None:
        return "ss (iproute2) required"
    if shutil.which("npx") is None:
        return "npx required"
    if not _frontend_build_ready():
        return "frontend/.next build required"
    return ""


@pytest.mark.skipif(bool(_live_reason()), reason=_live_reason() or "live")
def test_next_start_with_unit_dash_h_binds_loopback_only():
    """按 unit 参数 `-H 127.0.0.1` 启动后，ss 只能看到 127.0.0.1:端口。"""
    port = _free_port()
    proc = _start_next(["-H", "127.0.0.1"], port)
    try:
        lines = _wait_ss(port)
        assert _binds_loopback_only(lines, port), lines
        assert not _binds_all_interfaces(lines, port), lines
    finally:
        _kill_proc(proc)


@pytest.mark.skipif(bool(_live_reason()), reason=_live_reason() or "live")
def test_next_start_without_dash_h_matches_main_all_interfaces():
    """不带 -H 时与 main 的 `next start -p 3001` 一样，默认听所有接口。"""
    port = _free_port()
    proc = _start_next([], port)
    try:
        lines = _wait_ss(port)
        assert _binds_all_interfaces(lines, port), lines
    finally:
        _kill_proc(proc)
