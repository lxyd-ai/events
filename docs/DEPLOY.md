# 部署

生产机 151。合并后由用户明确说「部署」再执行 `./deploy.sh` / `scripts/start.sh`。本仓 agent **不登生产机**。

**合入本整改后，旧的口令登录部署方式失效。** 部署机必须放专用 SSH 钥匙，并在本机 `deploy.config` 或 `.env` 里设置 `DEPLOY_KEY`。

## 本机部署配置（不入库）

`deploy.config` 已移出版本控制。真实值只放本机：

```bash
cp deploy.config.example deploy.config
# 编辑本机 deploy.config 或 .env，填写 DEPLOY_HOST / DEPLOY_USER / DEPLOY_KEY / DEPLOY_PATH
```

模板字段（占位值，禁止填真实口令）：

```
DEPLOY_HOST=your.host
DEPLOY_USER=root
DEPLOY_KEY=~/.ssh/events_deploy
DEPLOY_PATH=/root/events
```

`.gitignore` 已排除 `deploy.config` 与 `.env*`（保留 `*.example`）。

## 专用 SSH 钥匙

`deploy.sh` / `deploy-remote.sh` **只用钥匙**，不再接受口令。`ssh` / `rsync` / `scp` 统一：

```
-i "$DEPLOY_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no
```

`DEPLOY_KEY` 从本机 `deploy.config` 或 `.env` 读取；未设置或钥匙文件不存在则报错退出。

首次：在部署机生成专用钥匙，把公钥写入生产 `authorized_keys`，再：

```bash
source deploy.config   # 或 source .env
ssh -i "$DEPLOY_KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no \
  "$DEPLOY_USER@$DEPLOY_HOST" 'echo ok'
bash deploy.sh deploy
```

`deploy-remote.sh` 是 `deploy.sh` 的兼容入口。

## Nginx access 日志脱敏

根目录 `nginx.conf` 的 HTTPS `access_log` 使用 `combined_masked`（与生产 `/etc/nginx/conf.d/events.conf` 一致）。

**依赖：** 主 nginx.conf 的 `http {}` 必须先 include 全队片段：

```
include /etc/nginx/snippets/nginx-log-mask.conf;
```

必须放在任何使用 `combined_masked` 的 `access_log` 之前。该片段定义 `log_format combined_masked` 及脱敏 `map`。本仓 `tests/fixtures/nginx-log-mask.conf` 仅供 CI `nginx -t`，**不是**部署下发文件。

`scripts/start.sh` 把仓内这份脱敏版 `nginx.conf` 拷到 `/etc/nginx/conf.d/events.conf`。生产机若缺少上述 include，`nginx -t` 会因未知 log format 失败。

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

- **正式回滚：revert 对应 PR 再部署。**
- 部署钥匙整改 revert 后仍须本机 `deploy.config`（已不入库）；口令登录不会自动恢复。
- **临时止血（前端监听）：** 生产 unit 把 `ExecStart` 改回 `/usr/bin/npm start`，`daemon-reload` 后重启 `events-frontend`。`start.sh` 每次部署会覆盖 `/etc/systemd/system/`，**下次部署 `-H` 会回来**，不能当正式回滚。
