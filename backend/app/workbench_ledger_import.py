"""Ledger deterministic parsers: quick natural-language text & WeChat/Alipay bills.
Zero external AI calls (0 tokens): everything below is pure stdlib and fully offline.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from typing import Any, Optional

from .workbench_ledger_bill import decode_bill_rows, excel_date, optional_cell
from .workbench_ledger_rules import (
    ALL_CATEGORIES,
    CATEGORIES,
    ENTRY_TYPES,
    EXPENSE_CATEGORIES,
    INCOME_CATEGORIES,
    PAYMENT_METHODS,
    classify_entry,
    classify_expense,
    detect_entry_type,
    extract_payment_method,
    normalize_category,
    strip_pii,
    tidy_text,
)

__all__ = [
    "ALL_CATEGORIES", "CATEGORIES", "ENTRY_TYPES", "EXPENSE_CATEGORIES", "INCOME_CATEGORIES",
    "PAYMENT_METHODS", "build_item", "classify_entry", "classify_expense", "detect_entry_type",
    "make_fingerprint", "parse_bill_file", "parse_quick_text", "resolve_date", "strip_pii",
]


def build_item(
    occurred_date: str, amount: float, text: str, payment_method: str = "", source: str = "quick",
    note: str = "", fingerprint: str = "", entry_type: str = "expense", category: str = "",
) -> dict[str, Any]:
    """Build one sanitized preview/entry dict (PII stripped, classified)."""
    etype = entry_type if entry_type in ENTRY_TYPES else "expense"
    merchant_text = strip_pii(text).replace("\n", " ").strip("-—+")
    note_text = tidy_text(strip_pii(note).replace("\n", " "))[:120]
    resolved_cat = (
        normalize_category(category, etype)
        if category and category in ALL_CATEGORIES
        else classify_entry(f"{merchant_text} {note_text}", etype)
    )
    return {
        "occurred_date": occurred_date, "month": occurred_date[:7], "entry_type": etype,
        "amount": round(float(amount), 2), "category": resolved_cat,
        "merchant": tidy_text(merchant_text)[:40],
        "payment_method": payment_method if payment_method in PAYMENT_METHODS else "",
        "note": note_text, "source": source, "fingerprint": fingerprint,
    }


# --- Quick natural-language multi-item parser -------------------------------
_SPLIT_RE = re.compile(r"[，；;\n]+|,(?!\d{3}(?:\D|$))|以及|还有|外加")
_DATE_RE = re.compile(
    r"(?P<y>\d{4})[-/年.](?P<m>\d{1,2})[-/月.](?P<d>\d{1,2})[日号]?"
    r"|(?<![\d.])(?P<m2>\d{1,2})[-/月](?P<d2>\d{1,2})[日号]?(?![\d.])"
)
_WEEKDAY_RE = re.compile(r"(?P<prev>上)?(?:周|星期)(?P<wd>[一二三四五六日天])")
_WEEKDAY_MAP = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
_REL_DAYS = (("大前天", 3), ("前天", 2), ("昨天", 1), ("昨日", 1), ("今天", 0), ("今日", 0), ("刚刚", 0), ("刚才", 0))
_COUNT_RE = re.compile(r"(?<!\d)\d+(?:\.\d+)?\s*(?:杯|个|份|人|次|张|瓶|包|斤|件|位|盒|袋|套|双|只|支|罐|桶|听|根)")
_PAREN_NOTE_RE = re.compile(r"[（(\[]([^）)\]]{1,80})[）)\]]")
_EXPLICIT_NOTE_RE = re.compile(r"(?:备注\s*[:：]?\s*|//\s*|--\s*)(.+)$")
_TAG_RE = re.compile(r"(?:^|\s)[#@]([^\s#@]{1,24})")
_KUAI_MAO_RE = re.compile(r"(?P<sign>[+-])?\s*[¥￥]?\s*(?P<yuan>\d+)\s*(?:块|元)\s*(?P<jiao>\d)(?:\s*毛)?")
_WAN_RE = re.compile(r"(?P<sign>[+-])?\s*[¥￥]?\s*(?P<num>\d+(?:\.\d{1,2})?)\s*万(?:元|块)?")
_YUAN_RE = re.compile(r"(?P<sign>[+-])?\s*[¥￥]?\s*(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*(?:元|块)")
_CURR_RE = re.compile(r"(?P<sign>[+-])?\s*[¥￥]\s*(?P<num>\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)")
_NUM_RE = re.compile(r"(?P<sign>[+-])?\s*(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)")
_FLUFF_PREFIX_RE = re.compile(
    r"^(?:支出|消费|花了|花费|买了|买了个|买了一[个份杯瓶包盒袋件]|购买|付了|支付了?|扣了|扣款|"
    r"收入|进账|入账|到账|收到|收了|收款|赚了|赚到|挣了|领了|领到|发了)\s*"
)


def resolve_date(year: int, month: int, day: int) -> Optional[str]:
    """ISO date for an explicit year, or a month/day (last year if that day is still in the future)."""
    today = date.today()
    for candidate_year in ((year,) if year else (today.year, today.year - 1)):
        try:
            candidate = date(candidate_year, month, day)
        except ValueError:
            return None
        if year or candidate <= today:
            return candidate.isoformat()
    return None


def _extract_date(segment: str, default_day: date) -> tuple[Optional[date], str, bool]:
    """Return `(resolved_day, segment_without_date, found_explicit_date)`. `None` day = invalid date."""
    cleaned = segment
    found = False
    day = default_day
    matched = _DATE_RE.search(cleaned)
    if matched:
        g = matched.groupdict()
        resolved = resolve_date(int(g["y"] or 0), int(g["m"] or g["m2"]), int(g["d"] or g["d2"]))
        if not resolved:
            return None, cleaned, True
        day = date.fromisoformat(resolved)
        cleaned = _DATE_RE.sub(" ", cleaned, count=1)
        found = True
    else:
        for word, offset in _REL_DAYS:
            if word in cleaned:
                day = date.today() - timedelta(days=offset)
                cleaned = cleaned.replace(word, " ")
                found = True
                break
        else:
            wd = _WEEKDAY_RE.search(cleaned)
            if wd:
                today = date.today()
                target = _WEEKDAY_MAP[wd.group("wd")]
                delta = (today.weekday() - target) % 7
                if wd.group("prev"):
                    delta += 7
                day = today - timedelta(days=delta)
                cleaned = _WEEKDAY_RE.sub(" ", cleaned, count=1)
                found = True
    return day, cleaned, found


def _extract_amount(text: str) -> Optional[tuple[float, str, int, int]]:
    """Find the primary amount; return `(value, sign, start, end)`."""
    for regex, kind in ((_KUAI_MAO_RE, "km"), (_WAN_RE, "wan"), (_YUAN_RE, "num"), (_CURR_RE, "num"), (_NUM_RE, "num")):
        matches = list(regex.finditer(text))
        if not matches:
            continue
        m = matches[-1]
        sign = m.group("sign") or ""
        if kind == "km":
            val = float(f"{m.group('yuan')}.{m.group('jiao')}")
        elif kind == "wan":
            val = float(m.group("num")) * 10000.0
        else:
            val = float(m.group("num").replace(",", ""))
        if val > 0:
            return round(val, 2), sign, m.start(), m.end()
    return None


def _clean_merchant(raw: str) -> str:
    text = tidy_text(re.sub(r"[元块¥￥]", " ", raw))
    stripped = tidy_text(_FLUFF_PREFIX_RE.sub("", text))
    return stripped or text


def parse_quick_text(text: Any) -> list[dict[str, Any]]:
    """Parse natural-language expense/income lines into sanitized entry dicts (0 tokens)."""
    items: list[dict[str, Any]] = []
    sticky_day = date.today()
    for segment in _SPLIT_RE.split(str(text or "")):
        raw_seg = segment.strip()
        if not raw_seg:
            continue
        day, work, found_date = _extract_date(raw_seg, sticky_day)
        if day is None:
            continue

        # Extract bracketed notes, explicit `备注:` tails, and `#tag` / `@category` hints
        notes: list[str] = []
        cat_override = ""

        def _take_paren(match: re.Match[str]) -> str:
            inner = tidy_text(match.group(1))
            nonlocal cat_override
            if inner in ALL_CATEGORIES and not cat_override:
                cat_override = inner
            elif inner:
                notes.append(inner)
            return " "

        work = _PAREN_NOTE_RE.sub(_take_paren, work)
        explicit_note = _EXPLICIT_NOTE_RE.search(work)
        if explicit_note:
            note_val = tidy_text(explicit_note.group(1))
            if note_val:
                notes.append(note_val)
            work = work[:explicit_note.start()]

        def _take_tag(match: re.Match[str]) -> str:
            tag = tidy_text(match.group(1))
            nonlocal cat_override
            if tag in ALL_CATEGORIES and not cat_override:
                cat_override = tag
            elif tag:
                notes.append(tag)
            return " "

        work = _TAG_RE.sub(_take_tag, work)
        pay, work = extract_payment_method(work)
        work_for_amt = _COUNT_RE.sub(" ", work)
        found_amt = _extract_amount(work_for_amt)
        if not found_amt:
            # Date-only header like `11月27日` or `昨天：` sets the date for subsequent segments.
            if found_date and not tidy_text(work_for_amt):
                sticky_day = day
            continue

        amount, sign, start, end = found_amt
        before_raw = tidy_text(work_for_amt[:start])
        after_raw = tidy_text(re.sub(r"^[元块毛角]+", "", work_for_amt[end:]))
        if before_raw and after_raw:
            merchant = _clean_merchant(before_raw)
            notes.insert(0, after_raw)
        elif before_raw:
            merchant = _clean_merchant(before_raw)
        else:
            merchant = _clean_merchant(after_raw)

        entry_type = (
            "income" if cat_override in INCOME_CATEGORIES
            else ("expense" if cat_override in EXPENSE_CATEGORIES else detect_entry_type(raw_seg, sign))
        )
        note = " · ".join(n for n in notes if n)
        items.append(build_item(
            day.isoformat(), amount, merchant, pay, "quick",
            note=note, entry_type=entry_type, category=cat_override,
        ))
    return items


# --- WeChat / Alipay official bill import -----------------------------------
_DAY_RE = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
_INTERNAL_RE = re.compile(r"零钱通|余额宝|提现|不计收支|转入|转出|还款|理财|基金|余额|充值")
_SERVICE_CHARGE_RE = re.compile(r"话费|流量|点卡")  # `话费充值` is real spending, not an internal transfer
_YIELD_RE = re.compile(r"收益|利息|分红|派息")  # `余额宝收益` is real income, not an internal transfer


def make_fingerprint(
    day: str, amount: float, merchant: str, order_hint: str = "", entry_type: str = "expense"
) -> str:
    """Deterministic dedup key; raw order ID is hashed and never stored. Keeps expense hash stable."""
    hint = hashlib.sha1((order_hint or "").encode("utf-8")).hexdigest()[:12]
    prefix = "income|" if entry_type == "income" else ""
    return hashlib.sha1(f"{prefix}{day}|{amount:.2f}|{merchant}|{hint}".encode("utf-8")).hexdigest()[:16]


def _norm(cell: str) -> str:
    return re.sub(r"\s+", "", cell).replace("（", "(").replace("）", ")")


def _col(header: list[str], *names: str) -> Optional[int]:
    """Column index by exact header name first, then by prefix (金额(元) / 金额（元） variants)."""
    for name in names:
        if name in header:
            return header.index(name)
    return next((i for i, cell in enumerate(header) for name in names if cell.startswith(name)), None)


def _parse_amount(raw: str) -> Optional[float]:
    try:
        return float(re.sub(r"[¥￥,，\s元+-]", "", raw))
    except ValueError:
        return None


def _parse_bill_rows(rows: list[list[str]], ext: str) -> dict[str, Any]:
    header_idx = next((i for i, row in enumerate(rows[:60])
                       if "收/支" in (cells := [_norm(c) for c in row]) and {"交易时间", "交易创建时间"} & set(cells)), -1)
    if header_idx < 0:
        raise ValueError("未识别到账单表头，请上传微信支付 / 支付宝官方导出的 CSV 或 XLSX 账单")
    header = [_norm(c) for c in rows[header_idx]]
    prelude = "".join(" ".join(r) for r in rows[:header_idx + 1])
    is_wechat = "微信" in prelude or "交易单号" in header
    if not is_wechat and "支付宝" not in prelude and not any(h.startswith("商品") for h in header):
        raise ValueError("未识别到微信支付 / 支付宝账单格式")
    provider = "wechat" if is_wechat else "alipay"
    i_time = _col(header, "交易时间", "交易创建时间")
    i_party, i_dir, i_amount = _col(header, "交易对方"), _col(header, "收/支"), _col(header, "金额(元)", "金额")
    i_product = _col(header, "商品", "商品名称", "商品说明")
    i_status = _col(header, "当前状态", "交易状态")
    i_order, i_type = _col(header, "交易单号", "交易订单号", "交易号"), _col(header, "交易类型")
    if None in (i_time, i_party, i_dir, i_amount):
        raise ValueError("账单缺少关键列（交易时间 / 交易对方 / 收/支 / 金额）")
    payment = "微信" if provider == "wechat" else "支付宝"
    skipped = {"refund": 0, "transfer": 0, "income": 0, "neutral": 0, "invalid": 0}
    items: list[dict[str, Any]] = []
    for row in rows[header_idx + 1:]:
        if len(row) <= max(i_time, i_party, i_dir, i_amount):
            continue
        when, direction = excel_date(row[i_time].strip()), row[i_dir].strip()
        if direction not in ("支出", "收入"):
            skipped["neutral"] += 1
            continue
        entry_type = "income" if direction == "收入" else "expense"
        matched, amount = _DAY_RE.match(when), _parse_amount(row[i_amount].strip())
        if not matched or amount is None or amount <= 0:
            skipped["invalid"] += 1
            continue
        party, product, status, order_id, tx_type = (
            optional_cell(row, i) for i in (i_party, i_product, i_status, i_order, i_type)
        )
        if "退款" in status or "退款" in product or "退款" in tx_type:
            skipped["refund"] += 1
            continue
        meta_blob = f"{tx_type} {status} {party} {product}"
        internal = _INTERNAL_RE.search(meta_blob)
        is_service = bool(internal and internal.group(0) == "充值" and _SERVICE_CHARGE_RE.search(product))
        is_yield = entry_type == "income" and bool(_YIELD_RE.search(meta_blob))
        if internal and not is_service and not is_yield:
            skipped["transfer"] += 1
            continue
        day = "{:04d}-{:02d}-{:02d}".format(*(int(g) for g in matched.groups()))
        merchant = tidy_text(strip_pii(party).replace("\n", " "))[:40] or ("收入来源" if entry_type == "income" else "未知商户")
        note = product if product and product != "/" else tx_type
        items.append(build_item(
            day, amount, merchant, payment, f"{provider}_import", note,
            make_fingerprint(day, amount, merchant, order_id or when, entry_type),
            entry_type=entry_type,
        ))
    exp_items = [x for x in items if x["entry_type"] == "expense"]
    inc_items = [x for x in items if x["entry_type"] == "income"]
    expense_total = round(sum(x["amount"] for x in exp_items), 2)
    income_total = round(sum(x["amount"] for x in inc_items), 2)
    return {
        "provider": provider, "format": ext, "count": len(items),
        "total": expense_total, "expense_total": expense_total, "income_total": income_total,
        "expense_count": len(exp_items), "income_count": len(inc_items),
        "items": items, "skipped": skipped,
    }


def parse_bill_file(filename: str, raw_bytes: bytes) -> dict[str, Any]:
    """Parse an official WeChat Pay / Alipay bill (CSV or XLSX) into PII-free, dedupable items."""
    ext, rows = decode_bill_rows(filename, raw_bytes)
    return _parse_bill_rows(rows, ext)
