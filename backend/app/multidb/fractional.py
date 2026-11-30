"""Lexicographic Fractional Indexing for O(1) arbitrary ordering in tables & boards.

Uses ASCII base-62 digits (`0-9`, `A-Z`, `a-z`) in strict ASCII order so SQLite
`ORDER BY sort_key ASC` matches mathematical order without renumbering siblings.
"""
from __future__ import annotations

DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(DIGITS)
IDX = {ch: i for i, ch in enumerate(DIGITS)}
DEFAULT_KEY = "a0"


def _validate_key(key: str | None) -> str | None:
    if key is None or key == "":
        return None
    if any(ch not in IDX for ch in key):
        raise ValueError(f"Invalid fractional sort key: {key!r}")
    return key


def _midpoint(a: str, b: str | None) -> str:
    """Return a strictly ordered base-62 string between `a` and `b` (`a < mid < b`)."""
    if b is not None and a >= b:
        raise ValueError(f"Expected a < b, got {a!r} >= {b!r}")

    # Find first differing position
    i = 0
    while True:
        ca = IDX[a[i]] if i < len(a) else 0
        cb = IDX[b[i]] if (b is not None and i < len(b)) else BASE
        if ca == cb:
            i += 1
            continue
        if cb - ca > 1:
            mid = (ca + cb) // 2
            return a.ljust(i, DIGITS[0])[:i] + DIGITS[mid]
        # Adjacent digits: extend prefix with `a[i]` (or '0') and search suffix
        prefix = a.ljust(i, DIGITS[0])[:i] + DIGITS[ca]
        if b is None:
            return prefix + DIGITS[BASE // 2]
        # Advance past `a[i]` while `b` has further digits or we can go above `a`'s suffix
        i += 1
        while True:
            da = IDX[a[i]] if i < len(a) else 0
            if da < BASE - 1:
                mid = (da + BASE) // 2
                return prefix + a[len(prefix) : i] + DIGITS[mid]
            prefix = prefix + DIGITS[da]
            i += 1


def key_between(prev_key: str | None = None, next_key: str | None = None) -> str:
    """Compute a sort key strictly between `prev_key` and `next_key`."""
    a = _validate_key(prev_key)
    b = _validate_key(next_key)
    if a is None and b is None:
        return DEFAULT_KEY
    if a is None:
        assert b is not None
        # Step strictly below `b`
        if b[0] > DIGITS[1]:
            return DIGITS[IDX[b[0]] // 2] + "0"
        return _midpoint("0", b)
    if b is None:
        # Step strictly above `a`
        lead = IDX[a[0]]
        if lead < BASE - 2:
            return DIGITS[lead + 1] + "0"
        return _midpoint(a, None)
    return _midpoint(a, b)


def generate_n_keys_between(
    prev_key: str | None, next_key: str | None, count: int
) -> list[str]:
    """Generate `count` strictly ascending keys between `prev_key` and `next_key`."""
    if count <= 0:
        return []
    if count == 1:
        return [key_between(prev_key, next_key)]
    mid = key_between(prev_key, next_key)
    left_n = count // 2
    right_n = count - left_n - 1
    return (
        generate_n_keys_between(prev_key, mid, left_n)
        + [mid]
        + generate_n_keys_between(mid, next_key, right_n)
    )
