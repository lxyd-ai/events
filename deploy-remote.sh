#!/bin/bash
# 兼容旧入口：与 deploy.sh 相同（专用 SSH 钥匙，禁止口令登录）
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/deploy.sh" "$@"
