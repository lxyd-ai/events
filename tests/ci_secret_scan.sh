#!/usr/bin/env bash
# CI：全仓不得出现口令登录工具名；也不得出现大写环境变量口令赋值（非空且非占位）。
# 针由运行时拼接，避免本脚本自身被 rg 命中。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! command -v rg >/dev/null 2>&1; then
    echo "错误: 需要 ripgrep (rg)" >&2
    exit 1
fi

needle_a="$(printf '%s%s' ssh pass)"
echo "== scan A: ${needle_a} =="
set +e
hits_a="$(rg -n --hidden -g '!.git/**' -- "$needle_a" .)"
rc_a=$?
set -e
if [ "$rc_a" -eq 0 ]; then
    echo "$hits_a"
    echo "FAIL: ${needle_a} 命中非 0"
    exit 1
fi
if [ "$rc_a" -ne 1 ]; then
    echo "FAIL: rg 异常退出码 $rc_a"
    exit 1
fi
echo "ok: 0 命中 ${needle_a}"

python3 - "$ROOT" <<'PY'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
keys = ["PASSWORD", "DEPLOY" + "_PASS", "PASS"]
assign = re.compile(
    r"\b(?:" + "|".join(re.escape(k) for k in keys) + r")="
    + r"[\"']?([^\"'\s#]+)"
)
placeholder = re.compile(
    r"(?i)^(your([._].*)?|changeme|change-me.*|xxx+|placeholder|example.*|"
    r"todo|replace.?me|<[^>]*>|\*+|dummy|redacted|none|null|-)$"
)
skip_dirs = {
    ".git",
    "node_modules",
    ".next",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "htmlcov",
}
hits = []
for path in root.rglob("*"):
    if not path.is_file():
        continue
    if any(part in skip_dirs for part in path.parts):
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in assign.finditer(line):
            if placeholder.match(m.group(1)):
                continue
            rel = path.relative_to(root)
            hits.append(f"{rel}:{lineno}:{line}")

print("== scan B: assignment literals ==")
if hits:
    print("\n".join(hits))
    print("FAIL: 口令字面量命中非 0")
    sys.exit(1)
print("ok: 0 口令字面量")
PY
