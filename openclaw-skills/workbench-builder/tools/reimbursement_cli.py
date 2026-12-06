#!/home/donut/.openclaw/tools-venv/bin/python
"""
Donut Workbench Official Reimbursement CLI (`报销台账`)
Default mode calls Donut Portal's loopback `/portal-api/agent/reimbursements/*` API
(MultiDB `reimbursements` Single Source of Truth + `project`/`related_tasks` Relations
+ `linked_context` response showing linked open tasks & focus items).

Pass `--vault-dir` only for offline CSV fallback / unit tests.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")
CST = timezone(timedelta(hours=8))
COLUMNS = ["消费日期", "项目", "平台", "金额", "发票", "订单", "支付记录", "材料状态", "报单状态", "备注", "附件路径"]
CLAIM_STATUSES = (
    "未整理", "待整理", "已整理-未报销", "已报销-未结款", "被打回", "已完成", "已结款", "取消报销",
)
MATERIAL_STATUSES = ("齐全", "缺材料", "待补", "核对中")
DOC_CHECKS = ("有", "无", "金额不符", "待开")


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = _workspace_root().name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    cfg = oc_home / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            tok = json.loads(cfg.read_text(encoding="utf-8")).get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _call_portal(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OPENCLAW_GATEWAY_TOKEN (and not found in ~/.openclaw/openclaw.json)")
    url = f"{DEFAULT_PORTAL_URL}{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "X-OpenClaw-Agent-Id": _infer_agent_id(),
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def _q(segment: str) -> str:
    return urllib.parse.quote(segment, safe="")


def _split_ids(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    return [x.strip() for x in re.split(r"[,;\s]+", raw) if x.strip()]


def emit(obj: dict[str, Any], pretty: bool = False) -> int:
    print(json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None, separators=None if pretty else (",", ":")))
    return 0


def _run_api_mode(args: argparse.Namespace) -> int:
    if args.cmd == "list":
        qs: dict[str, str] = {}
        if args.month:
            qs["month"] = args.month
        if args.status:
            qs["status"] = args.status
        suffix = f"?{urllib.parse.urlencode(qs)}" if qs else ""
        return emit(_call_portal("GET", f"/portal-api/agent/reimbursements{suffix}"), args.pretty)

    if args.cmd == "add":
        day = (args.date or datetime.now(CST).date().isoformat()).strip()
        body: dict[str, Any] = {
            "spend_date": day,
            "title": args.title.strip()[:160],
            "platform": args.platform.strip()[:64],
            "amount": round(float(args.amount), 2),
            "has_invoice": args.invoice,
            "has_order": args.order,
            "has_payment": args.payment,
            "material_status": args.material,
            "claim_status": args.status,
            "note": args.note.strip()[:500],
            "attachment_path": args.attachment.strip()[:400],
        }
        if args.project_id:
            body["project_id"] = args.project_id.strip()
        task_ids = _split_ids(args.task_ids)
        if task_ids:
            body["task_ids"] = task_ids
        return emit(_call_portal("POST", "/portal-api/agent/reimbursements", body), args.pretty)

    if args.cmd == "update":
        ref = (args.id or "").strip() or (str(args.row - 1) if args.row is not None else "")
        if not ref:
            raise SystemExit("Please specify --id <rec_xxx> or --row <1-based row_index>")
        patch: dict[str, Any] = {}
        mapping = [
            ("date", "spend_date"), ("title", "title"), ("platform", "platform"),
            ("invoice", "has_invoice"), ("order", "has_order"), ("payment", "has_payment"),
            ("material", "material_status"), ("status", "claim_status"),
            ("note", "note"), ("attachment", "attachment_path"),
        ]
        for attr, key in mapping:
            val = getattr(args, attr)
            if val is not None:
                patch[key] = str(val).strip()
        if args.amount is not None:
            patch["amount"] = round(float(args.amount), 2)
        if args.project_id is not None:
            patch["project_id"] = args.project_id.strip()
        if args.task_ids is not None:
            patch["task_ids"] = _split_ids(args.task_ids) or []
        return emit(_call_portal("PATCH", f"/portal-api/agent/reimbursements/{_q(ref)}", patch), args.pretty)

    if args.cmd == "delete":
        ref = (args.id or "").strip() or (str(args.row - 1) if args.row is not None else "")
        if not ref:
            raise SystemExit("Please specify --id <rec_xxx> or --row <1-based row_index>")
        return emit(_call_portal("DELETE", f"/portal-api/agent/reimbursements/{_q(ref)}"), args.pretty)

    return 1


def _run_offline_csv_mode(args: argparse.Namespace) -> int:
    base = Path(args.vault_dir).expanduser().resolve()
    path = base / "archive" / "报销" / "ledger.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        reader = csv.DictReader(path.read_text(encoding="utf-8-sig", errors="replace").splitlines())
        headers = list(reader.fieldnames or COLUMNS)
        for col in COLUMNS:
            if col not in headers:
                headers.append(col)
        rows = [{k: str(r.get(k) or "").strip() for k in headers} for r in reader if any(str(v or "").strip() for v in r.values())]
    else:
        headers, rows = list(COLUMNS), []

    def _save() -> None:
        tmp = path.with_suffix(".csv.tmp")
        with tmp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: str(r.get(k) or "") for k in headers})
        os.replace(str(tmp), str(path))

    if args.cmd == "list":
        out = [{"row_index": i + 1, **r} for i, r in enumerate(rows)]
        return emit({"ok": True, "path": str(path), "count": len(out), "items": out}, args.pretty)
    if args.cmd == "add":
        row = {col: "" for col in headers}
        row.update({
            "消费日期": (args.date or datetime.now(CST).date().isoformat()).strip(),
            "项目": args.title.strip()[:80], "平台": args.platform.strip()[:40],
            "金额": f"{round(float(args.amount), 2):.2f}",
            "发票": args.invoice, "订单": args.order, "支付记录": args.payment,
            "材料状态": args.material, "报单状态": args.status,
            "备注": args.note.strip()[:200], "附件路径": args.attachment.strip()[:240],
        })
        rows.append(row)
        _save()
        return emit({"ok": True, "row_index": len(rows), "item": row}, args.pretty)
    if args.cmd == "update":
        if not args.row or args.row < 1 or args.row > len(rows):
            raise SystemExit(f"Row out of range: {args.row}")
        cur = dict(rows[args.row - 1])
        for attr, col in (("date", "消费日期"), ("title", "项目"), ("platform", "平台"), ("invoice", "发票"), ("order", "订单"), ("payment", "支付记录"), ("material", "材料状态"), ("status", "报单状态"), ("note", "备注"), ("attachment", "附件路径")):
            val = getattr(args, attr)
            if val is not None:
                cur[col] = str(val).strip()
        if args.amount is not None:
            cur["金额"] = f"{round(float(args.amount), 2):.2f}"
        rows[args.row - 1] = cur
        _save()
        return emit({"ok": True, "row_index": args.row, "item": cur}, args.pretty)
    if args.cmd == "delete":
        if not args.row or args.row < 1 or args.row > len(rows):
            raise SystemExit(f"Row out of range: {args.row}")
        removed = rows.pop(args.row - 1)
        _save()
        return emit({"ok": True, "deleted_row": args.row, "item": removed}, args.pretty)
    return 1


def main() -> int:
    p = argparse.ArgumentParser(description="Donut Workbench Reimbursement CLI (MultiDB Single Source of Truth)")
    p.add_argument("--vault-dir", help="Offline test fallback: operate directly on CSV")
    p.add_argument("--pretty", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("list", help="List reimbursement records with summary")
    p_ls.add_argument("--month", default=None, help="Filter YYYY-MM")
    p_ls.add_argument("--status", default=None, choices=CLAIM_STATUSES)

    p_add = sub.add_parser("add", help="Create a reimbursement record in MultiDB")
    p_add.add_argument("--date", default=None, help="YYYY-MM-DD (default today)")
    p_add.add_argument("--title", required=True, help="报销项目名称")
    p_add.add_argument("--platform", default="", help="消费平台")
    p_add.add_argument("--amount", type=float, required=True)
    p_add.add_argument("--invoice", default="无", choices=DOC_CHECKS)
    p_add.add_argument("--order", default="无", choices=DOC_CHECKS)
    p_add.add_argument("--payment", default="无", choices=DOC_CHECKS)
    p_add.add_argument("--material", default="核对中", choices=MATERIAL_STATUSES)
    p_add.add_argument("--status", default="未整理", choices=CLAIM_STATUSES)
    p_add.add_argument("--note", default="")
    p_add.add_argument("--attachment", default="", help="Relative path under vault/archive/")
    p_add.add_argument("--project-id", default="", help="Related MultiDB project record_id (rec_xxx)")
    p_add.add_argument("--task-ids", default=None, help="Comma-separated related MultiDB task record_ids")

    p_upd = sub.add_parser("update", help="Update a reimbursement record by --id (rec_xxx) or 1-based --row")
    p_upd.add_argument("--id", default="", help="MultiDB record_id (rec_xxx, recommended)")
    p_upd.add_argument("--row", type=int, default=None, help="1-based row_index from list")
    p_upd.add_argument("--date")
    p_upd.add_argument("--title")
    p_upd.add_argument("--platform")
    p_upd.add_argument("--amount", type=float)
    p_upd.add_argument("--invoice", choices=DOC_CHECKS)
    p_upd.add_argument("--order", choices=DOC_CHECKS)
    p_upd.add_argument("--payment", choices=DOC_CHECKS)
    p_upd.add_argument("--material", choices=MATERIAL_STATUSES)
    p_upd.add_argument("--status", choices=CLAIM_STATUSES)
    p_upd.add_argument("--note")
    p_upd.add_argument("--attachment")
    p_upd.add_argument("--project-id", default=None, help="Replace related project record_id")
    p_upd.add_argument("--task-ids", default=None, help="Comma-separated related task record_ids")

    p_del = sub.add_parser("delete", help="Soft-delete a reimbursement record by --id or --row")
    p_del.add_argument("--id", default="", help="MultiDB record_id (rec_xxx)")
    p_del.add_argument("--row", type=int, default=None, help="1-based row_index")

    args = p.parse_args()
    if args.vault_dir:
        return _run_offline_csv_mode(args)
    return _run_api_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
