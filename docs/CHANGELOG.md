# CHANGELOG

按时间倒序的工程变更。

### 2026-12-14 - 生产前端只听 127.0.0.1

151 上 nginx 已反代 `127.0.0.1:3001`，Next 不必再绑 `0.0.0.0`。对照主仓 clawdchat PR #138。

- `scripts/events-frontend.service`：`ExecStart=/usr/bin/npm start -- -H 127.0.0.1`。生产是 `next start`（不是 standalone `server.js`），绑回环靠 `-H`；`next start` **不读** `HOSTNAME`。`frontend/package.json` 的 `start` 仍是 `next start -p 3001`，不写死 `-H`。
- `scripts/start.sh` 仍先拷 unit + `daemon-reload`，再重启；探活保持 `127.0.0.1` / `localhost`。`deploy.sh` / `deploy-remote.sh` 远程探活本来就是 `127.0.0.1:3001`，未改 sshpass 历史写法。
- **不要在 `frontend/.env.local` 写 `HOSTNAME` 或 `HOST`。**
- 回归 `tests/test_frontend_listen_host.py`（静态 unit/脚本断言 + 有 `.next` 时实测 `ss`）。CI `frontend-listen-host`：按 unit 参数启动后 `ss -ltn` 只能看到 `127.0.0.1:端口`；不带 `-H` 时与 main 一样听所有接口。无业务 / 登录 / 计费 / 对外接口改动。

**正式回滚：revert 本 PR 再部署。** 只改生产 unit 的 `ExecStart` 只能临时止血：`start.sh` 每次部署会把仓内模板覆盖到 `/etc/systemd/system/`，下次部署 `-H` 会回来。
