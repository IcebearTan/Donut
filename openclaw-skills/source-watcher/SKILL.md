---
name: source-watcher
description: Donut 底层信源采集与去重服务配置与调度技能。当用户说「帮我关注/追踪某领域论文或博客」「订阅 arXiv / RSS」「配置一个论文日报/行业速递」「查一下某方向最新文献」「监控某博客更新」或管理已订阅信源时使用。
---

# 底层信源采集与去重服务（Source Fetcher）

Donut 内置的输入侧基础设施，每个用户的信源注册表（`vault/sources/sources.json`，上限 32 个）与去重水位库（`vault/sources/seen.db`）严格双人隔离，支持 **arXiv 官方 API** 与 **RSS 2.0 / Atom 1.0** 订阅，具备 SSRF 防护与两阶段提交语义（先抓取不落水位，成功总结/推送后再 `mark-seen`，杜绝漏推或重复推送）。

## 一、推荐标准工作流（一句话替用户配好并自动验收）

当用户提出「帮我追踪某个研究方向 / 博客，并每天（或每周）发简报」时，**不要让用户手动填表**，按以下 4 步直接帮用户配好：

1. **自动拆解信源参数**：
   - 学术方向 → 选择 `arxiv` 适配器，根据领域挑选 1–3 个精准分类 + 英文核心关键词（常用分类：`cs.AI` 人工智能、`cs.CL` NLP/大模型、`cs.LG` 机器学习、`cs.CV` 计算机视觉、`cs.RO` 机器人、`cs.SE` 软件工程、`cs.CR` 安全、`stat.ML` 统计学习、`q-bio` 生物信息）。
   - 博客 / 期刊 / Newsletter / GitHub Releases → 选择 `rss` 适配器，填入公开 `https://` RSS/Atom 链接。
2. **创建信源**：调用 `python3 tools/source_fetch.py upsert ...`。
3. **0 Token 试抓验收（必做！）**：立刻执行 `python3 tools/source_fetch.py fetch --ids <id> --all --limit 3` 确认能抓到真实条目（`--all` 且默认 `dry_run=true`，**不会消耗去重水位**）。若返回 0 条，自动放宽关键词重试，确保交付给用户的信源可用。
4. **按需挂载到「时光简报」**：调用 `tools/briefing_tool.py upsert-stream` 开启 `sources` 板块并传入 `--source-ids`（每份刊物最多挂载 6 个信源；建议纯信源刊物开启 `--skip-if-empty true`，无上新时 0 Token 静默跳过），同步完成底层定时任务创建，并向用户汇报已配好的信源名、试抓样例标题与出刊时间。

## 二、信源管理命令（`tools/source_fetch.py`）

```bash
# 1) 查看当前用户已订阅的所有信源与已读水位计数
python3 tools/source_fetch.py list

# 2) 订阅或修改 arXiv 论文信源（支持分类 + 英文关键词组合，或 --raw-query）
python3 tools/source_fetch.py upsert \
  --id arxiv-agent-mem \
  --name "arXiv · Agent Memory" \
  --adapter arxiv \
  --categories "cs.AI,cs.CL" \
  --keywords "agent memory,long-term memory" \
  --max-items 8

# 3) 订阅或修改 RSS / Atom 信源（仅支持公开 http/https 链接，内网地址会被 SSRF 拦截）
python3 tools/source_fetch.py upsert \
  --id rss-simonw \
  --name "Simon Willison Blog" \
  --adapter rss \
  --url "https://simonwillison.net/atom/everything/" \
  --max-items 6

# 4) 删除不再关注的信源（自动清理其去重水位）
python3 tools/source_fetch.py delete --id rss-simonw
```

## 三、0 Token 拉取与两阶段去重

```bash
# A) 仅拉取未读新条目（默认 dry_run=true，不推进水位；无新内容时 new_count=0）
python3 tools/source_fetch.py fetch --ids arxiv-agent-mem

# B) 试抓 / 主对话临时检索最新条目（忽略已读水位，不写 seen.db）
python3 tools/source_fetch.py fetch --ids arxiv-agent-mem --all --limit 5

# C) 确认内容已成功汇报或发布后，推进去重水位
python3 tools/source_fetch.py mark-seen \
  --source arxiv-agent-mem \
  --fingerprints "arxiv:2611.01234,arxiv:2611.05678"
```

## 四、联动「时光简报」与定时差量巡检

1. **挂载到「时光简报」（推荐用于论文日报/行业周报）**：
   ```bash
   python3 tools/briefing_tool.py upsert-stream \
     --id paper-daily \
     --name "AI 论文日报" \
     --cadence daily \
     --time "09:00" \
     --sections "sources" \
     --source-ids "arxiv-agent-mem,rss-simonw" \
     --skip-if-empty true \
     --capsules "sources:论文上新,ai:今日主线:提炼今日研究热点方向"
   ```
   > 挂载进简报后，定时出刊时 `briefing_tool.py collect` 会自动抓取未读条目，`publish` 成功后会自动推进 `seen.db` 水位，无需手动调用 `mark-seen`。
2. **独立定时差量巡检**：若用户只想「有更新就弹窗提醒我」，定时任务执行 `source_fetch.py fetch` 后若 `"new_count": 0` 直接回复 `NO_REPLY`；有新条目时精炼汇报，随后 `mark-seen`。
3. **零幻觉硬约束**：向用户总结文献或动态时，标题、作者、摘要与原文/PDF 链接**必须严格来自** `source_fetch.py` 返回的真实字段，严禁编造论文编号或 URL。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
