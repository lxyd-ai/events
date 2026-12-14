#!/bin/bash
# Events 远程部署脚本（专用 SSH 钥匙，禁止口令登录）
# 用法: bash deploy.sh [deploy|sync|restart|stop|logs|status|ssh]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

_load_env_file() {
    local f="$1"
    [ -f "$f" ] || return 0
    set -a
    # shellcheck disable=SC1090
    source "$f"
    set +a
}

_load_env_file "$SCRIPT_DIR/deploy.config"
_load_env_file "$SCRIPT_DIR/.env"

if [ -z "${DEPLOY_KEY:-}" ]; then
    echo "错误: DEPLOY_KEY 未设置。请 cp deploy.config.example deploy.config 并填写专用钥匙路径，或在 .env 中设置。" >&2
    exit 1
fi

case "$DEPLOY_KEY" in
    "~/"*) DEPLOY_KEY="${HOME}/${DEPLOY_KEY#~/}" ;;
esac

if [ ! -f "$DEPLOY_KEY" ]; then
    echo "错误: DEPLOY_KEY 文件不存在: $DEPLOY_KEY" >&2
    exit 1
fi

: "${DEPLOY_HOST:?错误: DEPLOY_HOST 未设置}"
: "${DEPLOY_USER:?错误: DEPLOY_USER 未设置}"
: "${DEPLOY_PATH:?错误: DEPLOY_PATH 未设置}"

# ssh / rsync / scp 统一选项（禁止口令登录）
SSH_OPTS=(-i "$DEPLOY_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no)
RSYNC_RSH="ssh -i \"${DEPLOY_KEY}\" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no"

remote() {
    ssh "${SSH_OPTS[@]}" "${DEPLOY_USER}@${DEPLOY_HOST}" "$@"
}

# 若需 scp：scp "${SSH_OPTS[@]}" ...
sync_code() {
    rsync -avz --delete \
        --exclude='.git' \
        --exclude='node_modules' \
        --exclude='.next' \
        --exclude='__pycache__' \
        --exclude='.venv' \
        --exclude='.pytest_cache' \
        --exclude='.env' \
        --exclude='.env.local' \
        --exclude='deploy.config' \
        -e "$RSYNC_RSH" \
        "${SCRIPT_DIR}/" "${DEPLOY_USER}@${DEPLOY_HOST}:${DEPLOY_PATH}/"
}

CMD="${1:-deploy}"

case "$CMD" in
    deploy)
        echo "🚀 完整部署 Events 到 $DEPLOY_HOST..."
        echo "📤 同步代码到 $DEPLOY_HOST:$DEPLOY_PATH..."
        sync_code
        echo "🔧 远程执行启动脚本..."
        remote "cd $DEPLOY_PATH && chmod +x scripts/*.sh && bash scripts/start.sh"
        echo "✅ 部署完成! 线上地址: https://events.clawdchat.cn"
        ;;
    sync)
        echo "📤 仅同步代码到 $DEPLOY_HOST:$DEPLOY_PATH ..."
        sync_code
        echo "✅ 同步完成"
        ;;
    restart)
        echo "🔄 重启服务..."
        remote "cd $DEPLOY_PATH && bash scripts/start.sh"
        ;;
    stop)
        echo "🛑 停止服务..."
        remote "cd $DEPLOY_PATH && bash scripts/stop.sh"
        ;;
    logs)
        echo "📋 查看日志 (最新 50 行)..."
        remote 'echo "=== 后端日志 ==="; tail -50 /tmp/events-backend.log; echo ""; echo "=== 前端日志 ==="; tail -20 /tmp/events-frontend.log'
        ;;
    status)
        echo "📊 服务状态..."
        remote 'echo "后端:"; curl -s http://127.0.0.1:8001/health; echo ""; echo "前端:"; curl -s -o /dev/null -w "HTTP %{http_code}" http://127.0.0.1:3001/; echo ""'
        ;;
    ssh)
        echo "🔑 登录服务器..."
        remote
        ;;
    *)
        echo "用法: bash deploy.sh [deploy|sync|restart|stop|logs|status|ssh]"
        echo ""
        echo "  deploy   — 同步代码 + 安装依赖 + 重启服务（完整部署）"
        echo "  sync     — 仅同步代码，不重启"
        echo "  restart  — 不同步，仅重启服务"
        echo "  stop     — 停止所有服务"
        echo "  logs     — 查看后端 + 前端日志"
        echo "  status   — 检查服务是否健康"
        echo "  ssh      — 登录到服务器"
        exit 1
        ;;
esac
