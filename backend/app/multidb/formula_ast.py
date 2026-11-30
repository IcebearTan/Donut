"""Stage 4a: Pure-Python Formula 2.0 safe AST parser & sandbox evaluator (zero eval/exec).

Supports Notion Formula 2.0 primitives: `prop(...)`, `if/ifs`, `lets`, `empty`, UTC+8 date
functions (`today`, `dateStart`, `dateEnd`, `dateBetween`, `dateAdd`, `inDateWindow`),
arithmetic/boolean operators, and chain methods (`.length()`, `.empty()`, `.sum()`, `.join()`, `.contains()`).
"""
from __future__ import annotations

import datetime
import re
from typing import Any, Callable

from .types import now_cn_iso, today_cn_str

MAX_STEPS = 1000
MAX_DEPTH = 32

_TOK_RE = re.compile(
    r"""
    (?P<WS>\s+)
  | (?P<NUM>\d+(?:\.\d+)?)
  | (?P<STR>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')
  | (?P<OP>==|!=|<=|>=|&&|\|\||[+\-*/%<>!(),.])
  | (?P<IDENT>[A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]*)
    """,
    re.VERBOSE,
)


class FormulaError(ValueError):
    """Raised on formula syntax errors, unknown functions, or guardrail violations."""


def _tokenize(src: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(src):
        m = _TOK_RE.match(src, pos)
        if not m:
            raise FormulaError(f"Unexpected character at {pos}: {src[pos:pos+12]!r}")
        kind = m.lastgroup
        assert kind is not None
        if kind != "WS":
            tokens.append((kind, m.group(0)))
        pos = m.end()
    tokens.append(("EOF", ""))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.depth = 0

    def _peek(self) -> tuple[str, str]:
        return self.tokens[self.pos]

    def _eat(self, kind: str | None = None, val: str | None = None) -> tuple[str, str]:
        tok = self.tokens[self.pos]
        if (kind and tok[0] != kind) or (val and tok[1] != val):
            raise FormulaError(f"Expected {kind or val}, got {tok}")
        self.pos += 1
        return tok

    def parse(self) -> tuple[Any, ...]:
        node = self._parse_or()
        if self._peek()[0] != "EOF":
            raise FormulaError(f"Unexpected trailing token: {self._peek()}")
        return node

    def _enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError("Formula nesting exceeds maximum depth")

    def _parse_or(self) -> tuple[Any, ...]:
        left = self._parse_and()
        while self._peek()[1] == "||" or (self._peek()[0] == "IDENT" and self._peek()[1] == "or"):
            self._eat()
            left = ("bin", "||", left, self._parse_and())
        return left

    def _parse_and(self) -> tuple[Any, ...]:
        left = self._parse_eq()
        while self._peek()[1] == "&&" or (self._peek()[0] == "IDENT" and self._peek()[1] == "and"):
            self._eat()
            left = ("bin", "&&", left, self._parse_eq())
        return left

    def _parse_eq(self) -> tuple[Any, ...]:
        left = self._parse_cmp()
        while self._peek()[1] in ("==", "!="):
            op = self._eat()[1]
            left = ("bin", op, left, self._parse_cmp())
        return left

    def _parse_cmp(self) -> tuple[Any, ...]:
        left = self._parse_add()
        while self._peek()[1] in ("<", "<=", ">", ">="):
            op = self._eat()[1]
            left = ("bin", op, left, self._parse_add())
        return left

    def _parse_add(self) -> tuple[Any, ...]:
        left = self._parse_mul()
        while self._peek()[1] in ("+", "-"):
            op = self._eat()[1]
            left = ("bin", op, left, self._parse_mul())
        return left

    def _parse_mul(self) -> tuple[Any, ...]:
        left = self._parse_unary()
        while self._peek()[1] in ("*", "/", "%"):
            op = self._eat()[1]
            left = ("bin", op, left, self._parse_unary())
        return left

    def _parse_unary(self) -> tuple[Any, ...]:
        if self._peek()[1] in ("-", "!"):
            op = self._eat()[1]
            return ("unary", op, self._parse_unary())
        return self._parse_postfix()

    def _parse_postfix(self) -> tuple[Any, ...]:
        node = self._parse_primary()
        while self._peek()[1] == ".":
            self._eat("OP", ".")
            method = self._eat("IDENT")[1]
            args = self._parse_args()
            node = ("method", node, method, args)
        return node

    def _parse_args(self) -> list[tuple[Any, ...]]:
        self._eat("OP", "(")
        args: list[tuple[Any, ...]] = []
        if self._peek()[1] != ")":
            args.append(self._parse_or())
            while self._peek()[1] == ",":
                self._eat("OP", ",")
                args.append(self._parse_or())
        self._eat("OP", ")")
        return args

    def _parse_primary(self) -> tuple[Any, ...]:
        self._enter()
        try:
            kind, val = self._peek()
            if kind == "NUM":
                self._eat()
                return ("lit", float(val) if "." in val else int(val))
            if kind == "STR":
                self._eat()
                inner = val[1:-1].replace('\\"', '"').replace("\\'", "'").replace("\\\\", "\\")
                return ("lit", inner)
            if kind == "OP" and val == "(":
                self._eat()
                node = self._parse_or()
                self._eat("OP", ")")
                return node
            if kind == "IDENT":
                self._eat()
                if val == "true":
                    return ("lit", True)
                if val == "false":
                    return ("lit", False)
                if val == "null":
                    return ("lit", None)
                if self._peek()[1] == "(":
                    return ("call", val, self._parse_args())
                return ("var", val)
            raise FormulaError(f"Unexpected token {val!r}")
        finally:
            self.depth -= 1


def _extract_date_str(v: Any, which: str = "start") -> str | None:
    if isinstance(v, dict):
        s = v.get(which) or (v.get("start") if which == "end" else None)
        return str(s)[:10] if s else None
    if isinstance(v, str) and len(v) >= 10:
        return v[:10]
    return None


def _is_empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def parse_formula(expression: str) -> tuple[Any, ...]:
    return _Parser(_tokenize(expression)).parse()


def evaluate_formula(
    expression: str,
    prop_resolver: Callable[[str], Any],
    *,
    ref_today: str | None = None,
) -> Any:
    """Safely evaluate a Formula 2.0 expression against `prop_resolver`."""
    ast = parse_formula(expression)
    today = ref_today or today_cn_str()
    steps = [0]

    def _eval(node: tuple[Any, ...], env: dict[str, Any]) -> Any:
        steps[0] += 1
        if steps[0] > MAX_STEPS:
            raise FormulaError("Formula evaluation exceeded step budget")
        tag = node[0]
        if tag == "lit":
            return node[1]
        if tag == "var":
            return env.get(node[1])
        if tag == "unary":
            v = _eval(node[2], env)
            return (not bool(v)) if node[1] == "!" else (-float(v or 0))
        if tag == "bin":
            op = node[1]
            if op == "&&":
                return bool(_eval(node[2], env)) and bool(_eval(node[3], env))
            if op == "||":
                return bool(_eval(node[2], env)) or bool(_eval(node[3], env))
            lv, rv = _eval(node[2], env), _eval(node[3], env)
            if op == "==":
                return lv == rv
            if op == "!=":
                return lv != rv
            if op == "+":
                if isinstance(lv, str) or isinstance(rv, str):
                    return f"{'' if lv is None else lv}{'' if rv is None else rv}"
                return (lv or 0) + (rv or 0)
            if op == "-":
                return (lv or 0) - (rv or 0)
            if op == "*":
                return (lv or 0) * (rv or 0)
            if op == "/":
                return None if not rv else (lv or 0) / rv
            if op == "%":
                return None if not rv else (lv or 0) % rv
            if lv is None or rv is None:
                return False
            if op == "<":
                return lv < rv
            if op == "<=":
                return lv <= rv
            if op == ">":
                return lv > rv
            if op == ">=":
                return lv >= rv
        if tag == "call":
            fn, args = node[1], node[2]
            if fn == "prop":
                return prop_resolver(str(_eval(args[0], env))) if args else None
            if fn == "if":
                return _eval(args[1], env) if bool(_eval(args[0], env)) else _eval(args[2], env)
            if fn == "ifs":
                for i in range(0, len(args) - 1, 2):
                    if bool(_eval(args[i], env)):
                        return _eval(args[i + 1], env)
                return _eval(args[-1], env) if len(args) % 2 == 1 else None
            if fn == "lets":
                local = dict(env)
                for i in range(0, len(args) - 1, 2):
                    if args[i][0] != "var":
                        raise FormulaError("lets() variable name must be an identifier")
                    local[args[i][1]] = _eval(args[i + 1], local)
                return _eval(args[-1], local)
            ev = [_eval(a, env) for a in args]
            if fn == "empty":
                return _is_empty(ev[0] if ev else None)
            if fn == "not":
                return not bool(ev[0] if ev else False)
            if fn == "and":
                return all(bool(x) for x in ev)
            if fn == "or":
                return any(bool(x) for x in ev)
            if fn == "today":
                return today
            if fn == "now":
                return now_cn_iso()
            if fn == "dateStart":
                return _extract_date_str(ev[0], "start") if ev else None
            if fn == "dateEnd":
                return _extract_date_str(ev[0], "end") if ev else None
            if fn == "dateBetween":
                d1, d2 = _extract_date_str(ev[0]), _extract_date_str(ev[1])
                if not d1 or not d2:
                    return None
                return (datetime.date.fromisoformat(d1) - datetime.date.fromisoformat(d2)).days
            if fn == "dateAdd":
                d1 = _extract_date_str(ev[0])
                if not d1:
                    return None
                return (datetime.date.fromisoformat(d1) + datetime.timedelta(days=int(ev[1]))).isoformat()
            if fn == "inDateWindow":
                ds, de = _extract_date_str(ev[0], "start"), _extract_date_str(ev[0], "end")
                ref = _extract_date_str(ev[1]) if len(ev) > 1 else today
                return bool(ds and de and ref and ds <= ref <= de)
            if fn == "formatDate":
                d1 = _extract_date_str(ev[0]) if ev else None
                if not d1:
                    return ""
                fmt = str(ev[1]) if len(ev) > 1 else "YYYY-MM-DD"
                return (
                    fmt.replace("YYYY", d1[0:4])
                    .replace("MM", d1[5:7])
                    .replace("DD", d1[8:10])
                )
            if fn == "length":
                return len(ev[0]) if isinstance(ev[0], (str, list, dict)) else 0
            if fn == "concat":
                return "".join("" if x is None else str(x) for x in ev)
            if fn == "contains":
                return (ev[1] in ev[0]) if isinstance(ev[0], (str, list)) else False
            if fn == "round":
                return round(float(ev[0]), int(ev[1]) if len(ev) > 1 else 0) if ev[0] is not None else None
            if fn == "abs":
                return abs(float(ev[0])) if ev[0] is not None else None
            if fn == "min":
                nums = [x for x in ev if x is not None]
                return min(nums) if nums else None
            if fn == "max":
                nums = [x for x in ev if x is not None]
                return max(nums) if nums else None
            if fn == "toNumber":
                return float(ev[0]) if ev and ev[0] not in (None, "") else 0
            if fn == "format":
                return "" if (not ev or ev[0] is None) else str(ev[0])
            raise FormulaError(f"Unknown formula function: {fn!r}")
        if tag == "method":
            target = _eval(node[1], env)
            mname = node[2]
            margs = [_eval(a, env) for a in node[3]]
            if mname == "length":
                return len(target) if isinstance(target, (str, list, dict)) else 0
            if mname == "empty":
                return _is_empty(target)
            if mname == "sum":
                return sum(float(x) for x in (target or []) if isinstance(x, (int, float)))
            if mname == "join":
                sep = str(margs[0]) if margs else ", "
                return sep.join(str(x) for x in (target or []) if x is not None)
            if mname == "contains":
                return (margs[0] in target) if isinstance(target, (str, list)) and margs else False
            if mname == "lower":
                return str(target or "").lower()
            if mname == "upper":
                return str(target or "").upper()
            raise FormulaError(f"Unknown formula method: .{mname}()")
        raise FormulaError(f"Unsupported AST node: {tag!r}")

    return _eval(ast, {})
