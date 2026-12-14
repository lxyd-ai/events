# 部署

生产机 151。合并后由用户明确说「部署」再执行 `./deploy.sh` / `scripts/start.sh`。本仓 agent **不登生产机**。

## 生产前端监听

- nginx upstream 已是 `127.0.0.1:3001`（见根目录 `nginx.conf`）。
- systemd unit `scripts/events-frontend.service` 的 `ExecStart` 为 `/usr/bin/npm start -- -H 127.0.0.1`。生产走 `next start`（不是 standalone `server.js`），绑回环靠 `-H`；`next start` **不读** `HOSTNAME`。
- `frontend/package.json` 的 `start` 保持 `next start -p 3001`，不写死 `-H`。未传 `-H` 时与 main 一样默认所有接口。
- **不要在 `frontend/.env.local` 写 `HOSTNAME` 或 `HOST`。**

`start.sh` 每次部署：先 `cp` unit → `systemctl daemon-reload` → 再 `systemctl restart events-frontend`。探活用 `http://127.0.0.1:3001/`。

验收（151 本机，探活用回环）：

```bash
ss -ltn | grep ':3001'
# 期望：127.0.0.1:3001，没有 *:3001 / 0.0.0.0:3001
curl -sf -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3001/
```

## 回滚

- **正式回滚：revert 对应 PR 再部署。** revert 后 unit 不再传 `-H`，`package.json` 本就与 main 相同。
- **临时止血：** 生产 unit 把 `ExecStart` 改回 `/usr/bin/npm start`，`daemon-reload` 后重启 `events-frontend`。`start.sh` 每次部署会覆盖 `/etc/systemd/system/`，**下次部署 `-H` 会回来**，不能当正式回滚。
