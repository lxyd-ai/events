# CHANGELOG

按时间倒序的工程变更。

### 2026-12-14 - 部署配置出库、专用钥匙、nginx 日志脱敏

- `deploy.config` 移出版本控制；新增 `deploy.config.example`（仅字段名与占位值）。真实值只放本机 `deploy.config` 或 `.env`。`.gitignore` 排除 `deploy.config` 与 `.env*`（保留 `*.example`）。
- `deploy.sh` / `deploy-remote.sh` 改为专用 SSH 钥匙：`-i "$DEPLOY_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no`。去掉口令登录。钥匙路径缺失或文件不存在则退出。
- `nginx.conf` HTTPS `access_log` 使用 `combined_masked`（与生产 `/etc/nginx/conf.d/events.conf` 一致）。依赖主配置 `http {}` 先 include `/etc/nginx/snippets/nginx-log-mask.conf`。`start.sh` 仍拷仓内这份脱敏版到 `conf.d`。
- CI：`secret-scan`（rg 禁口令登录工具名与口令字面量）+ `nginx-config`（装 nginx 后 `nginx -t`，不许 skip）。不改业务代码，不改写 git 历史。

**合入后旧部署方式失效，部署机需放专用钥匙。正式回滚：revert 本条目对应 PR。**

### 2026-12-14 - 生产前端只听 127.0.0.1

151 上 nginx 已反代 `127.0.0.1:3001`，Next 不必再绑 `0.0.0.0`。对照主仓 clawdchat PR #138。

- `scripts/events-frontend.service`：`ExecStart=/usr/bin/npm start -- -H 127.0.0.1`。生产是 `next start`（不是 standalone `server.js`），绑回环靠 `-H`；`next start` **不读** `HOSTNAME`。`frontend/package.json` 的 `start` 仍是 `next start -p 3001`，不写死 `-H`。
- `scripts/start.sh` 仍先拷 unit + `daemon-reload`，再重启；探活保持 `127.0.0.1` / `localhost`。`deploy.sh` / `deploy-remote.sh` 远程探活本来就是 `127.0.0.1:3001`。
- **不要在 `frontend/.env.local` 写 `HOSTNAME` 或 `HOST`。**
- 回归 `tests/test_frontend_listen_host.py`（静态 unit/脚本断言 + 有 `.next` 时实测 `ss`）。CI `frontend-listen-host`：按 unit 参数启动后 `ss -ltn` 只能看到 `127.0.0.1:端口`；不带 `-H` 时与 main 一样听所有接口。无业务 / 登录 / 计费 / 对外接口改动。

**正式回滚：revert 本 PR 再部署。** 只改生产 unit 的 `ExecStart` 只能临时止血：`start.sh` 每次部署会把仓内模板覆盖到 `/etc/systemd/system/`，下次部署 `-H` 会回来。
