# Will 校园内网发行版部署说明 (`deploy/will/`)

本目录保存 `PORTAL_EDITION=will`（中大校园内网版）的参考配置与一键增量发布方式。个人云 Donut 部署走 `scripts/publish_cloud.ps1`，**两条发布管线物理独立、互不触碰**。

## 1. 日常一键增量发版（Windows 本机）

```powershell
powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\scripts\publish_will_campus.ps1
```

该脚本自动执行：
1. 在 WSL2 独立缓存目录 `~/will-portal-fe-build` 中以 `VITE_EDITION=will` 编译前端（物理树摇剔除 `I-land`、`ReimbursementTab`、`CronView` 等 Donut 独占代码）；
2. 打包不含测试、不含个人数据的纯净包并上传至校内主机；
3. 自动备份 `/opt/will/backend/app.prev` 与 `/opt/will/frontend/dist.prev`，更新后端、前端与共享技能（跳过 `reimbursement-manager`），**绝不覆盖 `/opt/will/data` 与 `/opt/will/backend/.env`**；
4. 重启 `will-backend.service` 并校验 `https://ameii-will.top:18760/portal-api/health`。

## 2. 校内主机 `.env` 关键配置（`/opt/will/backend/.env`，`chmod 600`）

```ini
PORTAL_EDITION=will
PORTAL_AUTH_MODE=invite
PORTAL_VAULT_MODE=workspace
PORTAL_DATA_DIR=/opt/will/data
PORTAL_COOKIE_SECURE=1

WILL_SECRET_KEY=<32位以上随机密钥>
WILL_INVITE_CODE=<内测邀请码>
WILL_DAILY_TURNS_LIMIT=120
WILL_DAILY_TOKENS_LIMIT=300000

OPENCLAW_GATEWAY_URL=http://127.0.0.1:18789
OPENCLAW_GATEWAY_TOKEN=<OpenClaw Gateway Token>
OPENCLAW_HOME=/home/openclaw

# 可选：内测申请自动邮件通知（提交申请问候邮件 + 审核通过邀请码邮件）
# 以 QQ 邮箱为例（需在 QQ 邮箱设置 -> 账户 -> 开启 POP3/SMTP 并生成 16 位授权码）：
WILL_SMTP_HOST=smtp.qq.com
WILL_SMTP_PORT=465
WILL_SMTP_TLS=ssl
WILL_SMTP_USER=your_qq@qq.com
WILL_SMTP_PASS=<16位SMTP授权码>
WILL_SMTP_FROM_NAME=Will 团队
WILL_SMTP_FROM_EMAIL=your_qq@qq.com
WILL_PUBLIC_WEB_URL=https://ameii-will.top:18760
WILL_OFFICIAL_SITE_URL=https://ameii-will.top:18760/official/
```

如需在试点后期按需开启或关闭特定模块，无需改代码，直接在 `.env` 追加：
- `PORTAL_EXTRA_MODULES=cron`（临时放开定时任务）
- `PORTAL_DISABLED_MODULES=ledger`（临时隐藏随手记账）
