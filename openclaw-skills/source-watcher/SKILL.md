---
name: source-watcher
description: Donut 底层信源采集与去重服务技能。当用户想订阅 arXiv 论文方向、RSS/Atom 博客或期刊、按需拉取最新文献/动态（零链接幻觉）、配置 0 Token 差量监控或将信源挂载到「时光简报」时使用。
---

# 底层信源采集与去重服务（Source Fetcher）

Donut 内置的输入侧基础设施，每个用户的信源注册表（`vault/sources/sources.json`）与去重水位库（`vault/sources/seen.db`）严格双人隔离，支持 **arXiv 官方 API** 与 **RSS 2.0 / Atom 1.0** 订阅，具备 SSRF 防护与两阶段提交语义（先抓取不落水位，成功总结/推送后再 `mark-seen`，杜绝漏推或重复推送）。

## 一、管理用户订阅信源

```bash
# 1) 查看当前用户已订阅的所有信源与已读水位计数
python3 tools/source_fetch.py list

# 2) 订阅一个 arXiv 方向（支持分类 + 关键词组合）
python3 tools/source_fetch.py upsert \
  --id arxiv-agent-mem \
  --name "arXiv · Agent Memory" \
  --adapter arxiv \
  --categories "cs.AI,cs.CL" \
  --keywords "agent memory,long-term memory" \
  --max-items 8

# 3) 订阅一个 RSS / Atom 博客或期刊源
python3 tools/source_fetch.py upsert \
  --id rss-simonw \
  --name "Simon Willison Blog" \
  --adapter rss \
  --url "https://simonwillison.net/atom/everything/" \
  --max-items 6

# 4) 删除不再关注的信源
python3 tools/source_fetch.py delete --id rss-simonw
```

## 二、0 Token 拉取未读新条目（两阶段去重）

```bash
# 仅拉取未读新条目（默认 dry_run=true，不推进水位）
python3 tools/source_fetch.py fetch --ids arxiv-agent-mem

# 拉取全部最新条目用于主对话临时检索（忽略已读水位、不写入 seen.db）
python3 tools/source_fetch.py fetch --ids arxiv-agent-mem --all --limit 5

# 确认已成功汇报或发布后，推进去重水位
python3 tools/source_fetch.py mark-seen \
  --source arxiv-agent-mem \
  --fingerprints "arxiv:2611.01234,arxiv:2611.05678"
```

## 三、常见联动方式

1. **挂载到「时光简报」（推荐用于论文日报/行业周报）**：
   先用 `source_fetch.py upsert` 建好信源，再调用 `briefing_tool.py upsert-stream` 开启 `sources` 板块并绑定 `--source-ids`（每份刊物最多挂载 6 个信源；若希望无新文献时静默不发，可加 `--skip-if-empty true`）：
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
2. **定时差量巡检**：若定时任务运行 `source_fetch.py fetch` 后返回 `"new_count": 0`，直接回复 `NO_REPLY`，实现零骚扰早退；有新条目时精炼汇报，随后 `mark-seen` 推进水位。
3. **零幻觉约束**：向用户总结或撰写简报时，标题、作者、摘要与原文/PDF 链接**必须严格来自** `source_fetch.py` 返回的真实字段，严禁编造论文编号或 URL。
