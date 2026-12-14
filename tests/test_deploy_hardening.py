"""部署安全整改：专用钥匙、无口令字面量、nginx combined_masked。"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY_SH = ROOT / "deploy.sh"
DEPLOY_REMOTE_SH = ROOT / "deploy-remote.sh"
NGINX_CONF = ROOT / "nginx.conf"
START_SH = ROOT / "scripts" / "start.sh"
GITIGNORE = ROOT / ".gitignore"
EXAMPLE = ROOT / "deploy.config.example"
FIXTURE = ROOT / "tests" / "fixtures" / "nginx-log-mask.conf"
SCAN_SH = ROOT / "tests" / "ci_secret_scan.sh"
NGINX_T_SH = ROOT / "tests" / "ci_nginx_t.sh"

SSH_FLAGS = (
    'IdentitiesOnly=yes',
    "BatchMode=yes",
    "PasswordAuthentication=no",
)


def _helper_needle() -> str:
    return "ssh" + "pass"


def _tracked_text_files() -> list[Path]:
    skip_dirs = {
        ".git",
        "node_modules",
        ".next",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        "htmlcov",
    }
    out: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        out.append(path)
    return out


def test_gitignore_excludes_deploy_config_and_env():
    text = GITIGNORE.read_text(encoding="utf-8")
    assert re.search(r"^deploy\.config$", text, re.M)
    assert ".env*" in text
    assert "!*.example" in text


def test_deploy_config_example_has_placeholders_only():
    text = EXAMPLE.read_text(encoding="utf-8")
    assert "DEPLOY_HOST=" in text
    assert "your.host" in text
    assert "DEPLOY_USER=" in text
    assert "DEPLOY_KEY=" in text
    assert "events_deploy" in text
    assert "DEPLOY_PATH=" in text
    assert (_helper_needle()) not in text
    assert ("DEPLOY" + "_PASS") not in text
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)


def test_deploy_scripts_use_dedicated_key_flags():
    body = DEPLOY_SH.read_text(encoding="utf-8")
    assert 'DEPLOY_KEY' in body
    assert '-i "$DEPLOY_KEY"' in body
    for flag in SSH_FLAGS:
        assert f"-o {flag}" in body
    assert body.count("-o IdentitiesOnly=yes") >= 2
    assert body.count("-o BatchMode=yes") >= 2
    assert body.count("-o PasswordAuthentication=no") >= 2
    assert "rsync" in body
    assert (_helper_needle()) not in body
    assert ("DEPLOY" + "_PASS") not in body

    wrapper = DEPLOY_REMOTE_SH.read_text(encoding="utf-8")
    assert "deploy.sh" in wrapper
    assert (_helper_needle()) not in wrapper
    assert ("DEPLOY" + "_PASS") not in wrapper


def test_deploy_sh_exits_when_key_missing():
    env = {k: v for k, v in os.environ.items() if k not in {"DEPLOY_KEY", "DEPLOY_HOST", "DEPLOY_USER", "DEPLOY_PATH"}}
    result = subprocess.run(
        ["bash", str(DEPLOY_SH), "status"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "DEPLOY_KEY" in (result.stderr + result.stdout)


def test_deploy_sh_exits_when_key_file_absent(tmp_path: Path):
    missing = tmp_path / "no-such-key"
    env = {
        **os.environ,
        "DEPLOY_KEY": str(missing),
        "DEPLOY_HOST": "your.host",
        "DEPLOY_USER": "root",
        "DEPLOY_PATH": "/root/events",
    }
    result = subprocess.run(
        ["bash", str(DEPLOY_SH), "status"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "不存在" in (result.stderr + result.stdout)


def test_nginx_access_log_uses_combined_masked():
    lines = NGINX_CONF.read_text(encoding="utf-8").splitlines()
    assert lines[38] == "    access_log /var/log/nginx/events-access.log combined_masked;"


def test_start_sh_copies_repo_nginx_conf():
    text = START_SH.read_text(encoding="utf-8")
    assert 'cp -f "$PROJECT_DIR/nginx.conf" /etc/nginx/conf.d/events.conf' in text
    assert "combined_masked" in text


def test_mask_fixture_defines_combined_masked():
    text = FIXTURE.read_text(encoding="utf-8")
    assert "log_format combined_masked" in text


def test_repo_has_no_password_login_helper():
    needle = _helper_needle()
    hits = []
    for path in _tracked_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if needle in text:
            hits.append(str(path.relative_to(ROOT)))
    assert hits == [], hits


def test_repo_has_no_password_assignment_literals():
    keys = ["PASSWORD", "DEPLOY" + "_PASS", "PASS"]
    assign = re.compile(
        r"\b(?:" + "|".join(re.escape(k) for k in keys) + r")="
        + r"[\"']?([^\"'\s#]+)"
    )
    placeholder = re.compile(
        r"(?i)^(your([._].*)?|changeme|change-me.*|xxx+|placeholder|example.*|"
        r"todo|replace.?me|<[^>]*>|\*+|dummy|redacted|none|null|-)$"
    )
    hits = []
    for path in _tracked_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in assign.finditer(line):
                if placeholder.match(m.group(1)):
                    continue
                hits.append(f"{path.relative_to(ROOT)}:{lineno}:{line}")
    assert hits == [], hits


def test_ci_helper_scripts_exist():
    assert SCAN_SH.is_file()
    scan = SCAN_SH.read_text(encoding="utf-8")
    assert "printf" in scan
    assert "rg -n" in scan
    assert NGINX_T_SH.is_file()
    nginx_t = NGINX_T_SH.read_text(encoding="utf-8")
    assert "nginx -t" in nginx_t
    assert "不许 skip" in nginx_t
    assert "combined_masked" in nginx_t
