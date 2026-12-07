---
name: ledger-bookkeeping
description: 随手记账官方技能。当用户要「记一笔支出或收入」「查本月收支/结余」「消费分析/拿铁因子」「修改或删除账目」「设置月度预算」时使用。通过 `/portal-api/agent/ledger/*` 操作当前用户隔离账本。
---

# 随手记账操作规范（Official Ledger Plugin）

所有操作严格通过以下两个标准 CLI 完成，**严禁直接手写 SQL 或跨用户访问数据库**。

## 1. 记账（支出 / 收入）/ 查明细 / 改删 / 设预算（`tools/ledger_entry.py`）

- 收支类型（`--type`）：`expense`（支出，默认）、`income`（收入）
- 支出分类（12 类）：`餐饮`、`饮品零食`、`交通`、`购物`、`日用`、`娱乐`、`学习`、`订阅`、`医疗`、`居住`、`人情`、`其他`
- 收入分类（9 类）：`工资`、`奖金`、`兼职`、`报销`、`红包转账`、`退款返现`、`理财收益`、`二手闲置`、`其他收入`
- 合法支付/收款方式：`微信`、`支付宝`、`银行卡`、`现金`、`其他`

```bash
# 记一笔支出（--date 默认今天 YYYY-MM-DD；可选 --project-id 关联项目或 --budget-tag 标记专项如“恋爱专项/相机基金”）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py add \
  --type expense --amount 32.5 --category 餐饮 --merchant "牛肉面" --method 微信 --date 2026-11-27 --note "午饭"

# 记一笔收入（如发工资 / 报销 / 红包 / 二手回血）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py add \
  --type income --amount 12000 --category 工资 --merchant "公司发薪" --method 银行卡 --note "11月薪资"

# 查看近期账目（支持 --month 与 --type expense|income 过滤）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py list --month 2026-11 --limit 30

# 修改或删除某笔账目（先 list 拿到 id）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py update --id le_xxxx --amount 35 --category 餐饮
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py delete --id le_xxxx

# 设置月度支出预算（设 0 表示取消；收入不占用支出预算）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_entry.py set-budget --amount 3000
```

## 2. 月度收支汇总与消费洞察（`tools/ledger_summary.py`）

```bash
# 只读汇总（返回总支出、总收入、净结余、日均支出、预算剩余、收支分类占比、拿铁因子、Top 支出/收入）
/home/donut/.openclaw/tools-venv/bin/python tools/ledger_summary.py --month 2026-11 --top 5
```

## 3. 执行原则
- 用户说一句自然语言（如“刚买东方树叶 5.5”“今天发工资 12000 银行卡”“报销到账 195”）直接落账并复述核对（收支类型、日期、金额、分类、商户/来源、备注），不要反问多余字段。
- 涉及大额账单导入（微信/支付宝 CSV/XLSX，已同时支持收支）或收付款截图，优先提醒用户可在工作台「随手记账」里走 0-Token 本地导入/离线 OCR。

<!-- USER-RULES-START -->
<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->
<!-- USER-RULES-END -->
