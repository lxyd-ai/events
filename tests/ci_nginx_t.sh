#!/usr/bin/env bash
# CI：装 nginx 后组临时主配置，include 脱敏片段 + 本仓 nginx.conf，nginx -t 必须通过（不许 skip）。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIXTURE="$ROOT/tests/fixtures/nginx-log-mask.conf"
SRC_CONF="$ROOT/nginx.conf"

if ! command -v nginx >/dev/null 2>&1; then
    echo "错误: nginx 未安装，本检查不许 skip" >&2
    exit 1
fi
if ! command -v openssl >/dev/null 2>&1; then
    echo "错误: openssl 未安装，本检查不许 skip" >&2
    exit 1
fi
if [ ! -f "$FIXTURE" ]; then
    echo "错误: 缺少 $FIXTURE" >&2
    exit 1
fi

WORKDIR="${TMPDIR:-/tmp}/events-nginx-t-$$"
mkdir -p "$WORKDIR/certs" "$WORKDIR/snippets" "$WORKDIR/logs" \
    "$WORKDIR/tmp/client_body" "$WORKDIR/tmp/proxy" "$WORKDIR/tmp/fastcgi" \
    "$WORKDIR/tmp/uwsgi" "$WORKDIR/tmp/scgi"
cleanup() { rm -rf "$WORKDIR" 2>/dev/null || sudo rm -rf "$WORKDIR"; }
trap cleanup EXIT

openssl req -x509 -newkey rsa:2048 -nodes \
    -keyout "$WORKDIR/certs/privkey.pem" \
    -out "$WORKDIR/certs/fullchain.pem" \
    -days 1 -subj "/CN=localhost" >/dev/null 2>&1

cp "$FIXTURE" "$WORKDIR/snippets/nginx-log-mask.conf"

# 证书路径换成临时自签；其余 server 块保持仓内 nginx.conf
sed \
    -e "s|/etc/letsencrypt/live/events.clawdchat.cn/fullchain.pem|$WORKDIR/certs/fullchain.pem|g" \
    -e "s|/etc/letsencrypt/live/events.clawdchat.cn/privkey.pem|$WORKDIR/certs/privkey.pem|g" \
    -e "s|/var/log/nginx/events-access.log|$WORKDIR/logs/events-access.log|g" \
    -e "s|/var/log/nginx/events-error.log|$WORKDIR/logs/events-error.log|g" \
    "$SRC_CONF" > "$WORKDIR/events.conf"

if ! grep -q 'combined_masked' "$WORKDIR/events.conf"; then
    echo "错误: 临时 events.conf 未含 combined_masked" >&2
    exit 1
fi

MIME="/etc/nginx/mime.types"
MIME_LINE=""
if [ -f "$MIME" ]; then
    MIME_LINE="    include $MIME;"
fi

cat > "$WORKDIR/nginx.conf" <<EOF
worker_processes 1;
pid $WORKDIR/nginx.pid;
error_log $WORKDIR/logs/error.log;
events { worker_connections 64; }
http {
$MIME_LINE
    default_type application/octet-stream;
    access_log $WORKDIR/logs/http-access.log;
    client_body_temp_path $WORKDIR/tmp/client_body;
    proxy_temp_path $WORKDIR/tmp/proxy;
    fastcgi_temp_path $WORKDIR/tmp/fastcgi;
    uwsgi_temp_path $WORKDIR/tmp/uwsgi;
    scgi_temp_path $WORKDIR/tmp/scgi;
    include $WORKDIR/snippets/nginx-log-mask.conf;
    include $WORKDIR/events.conf;
}
EOF

echo "== nginx -t =="
# 80/443 需要特权；CI 与本机用 sudo，不许 skip
if [ "$(id -u)" -eq 0 ]; then
    nginx -t -c "$WORKDIR/nginx.conf"
else
    sudo nginx -t -c "$WORKDIR/nginx.conf"
fi
echo "ok: nginx -t passed"
