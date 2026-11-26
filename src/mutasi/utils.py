"""Parsing helpers for Indonesian number and date formats."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {
    # Indonesian
    "jan": 1, "januari": 1, "feb": 2, "februari": 2, "peb": 2, "pebruari": 2,
    "mar": 3, "maret": 3, "apr": 4, "april": 4, "mei": 5, "jun": 6, "juni": 6,
    "jul": 7, "juli": 7, "agu": 8, "agt": 8, "ags": 8, "agus": 8, "agustus": 8,
    "sep": 9, "sept": 9, "september": 9, "okt": 10, "oktober": 10,
    "nov": 11, "nop": 11, "november": 11, "nopember": 11, "des": 12, "desember": 12,
    # English
    "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7,
    "aug": 8, "august": 8, "oct": 10, "october": 10, "dec": 12, "december": 12,
}

DEBIT_MARKERS = {"DB", "D", "DR", "DEBIT", "DEBET", "-"}
CREDIT_MARKERS = {"CR", "K", "C", "KR", "CREDIT", "KREDIT", "+"}

AMOUNT_RE = r"-?\(?(?:Rp\.?\s?)?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?\)?"


def parse_amount(text: str | float | int | None) -> Decimal | None:
    """Parse an amount written in Indonesian or English style.

    >>> parse_amount("1.234.567,89")
    Decimal('1234567.89')
    >>> parse_amount("1,234,567.89 DB")
    Decimal('-1234567.89')
    >>> parse_amount("Rp 15.000")
    Decimal('15000')
    """
    if text is None:
        return None
    if isinstance(text, (int, float, Decimal)):
        return Decimal(str(text))
    s = str(text).strip().replace(" ", " ")
    if not s or s in ("-", "--"):
        return None
    sign = 1
    up = s.upper()
    m = re.search(r"\s*\b(DB|DR|D|CR|KR|K|C)\.?$", up)
    if m:
        if m.group(1) in DEBIT_MARKERS:
            sign = -1
        s = s[: m.start()]
    s = re.sub(r"(?i)\b(?:rp|idr)\.?", "", s).replace(" ", "")
    if s.startswith("(") and s.endswith(")"):
        sign, s = -1, s[1:-1]
    if s.startswith("-"):
        sign, s = -1, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if not s or not re.fullmatch(r"[\d.,]+", s):
        return None

    dots, commas = s.count("."), s.count(",")
    if dots and commas:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        s = s.replace(thou, "").replace(dec, ".")
    elif dots or commas:
        sep = "." if dots else ","
        parts = s.split(sep)
        if len(parts) > 2 or len(parts[-1]) == 3:
            s = s.replace(sep, "")          # thousands separator
        else:
            s = s.replace(sep, ".")         # decimal separator
    try:
        return Decimal(s) * sign
    except InvalidOperation:
        return None


def parse_date(text: str, year: int | None = None,
               dayfirst: bool = True) -> date | None:
    """Parse common Indonesian bank date formats.

    Handles ``31/12/2026``, ``31/12/26``, ``31/12`` (needs ``year``),
    ``31-Des-2026``, ``31 Desember 2026``, ``2026-12-31``.
    """
    if text is None:
        return None
    s = str(text).strip().strip("'").strip()
    if not s:
        return None
    s = s.split(" ")[0] if re.match(r"\d{4}-\d{2}-\d{2}[ T]", s) else s

    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return _mk(int(m[1]), int(m[2]), int(m[3]))

    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?", s)
    if m:
        a, b = int(m[1]), int(m[2])
        d, mo = (a, b) if dayfirst else (b, a)
        y = _year(m[3], year)
        return _mk(y, mo, d) if y else None

    m = re.fullmatch(r"(\d{1,2})[\s\-/]+([A-Za-z]{3,9})\.?(?:[\s\-/]+(\d{2,4}))?", s)
    if m and m[2].lower() in MONTHS:
        y = _year(m[3], year)
        return _mk(y, MONTHS[m[2].lower()], int(m[1])) if y else None
    return None


def _year(text: str | None, default: int | None) -> int | None:
    if not text:
        return default
    y = int(text)
    return y + 2000 if y < 100 else y


def _mk(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def parse_period(text: str) -> tuple[int | None, int | None]:
    """Find a ``(year, month)`` statement period such as 'PERIODE : FEBRUARI 2026'."""
    m = re.search(r"(?i)periode\s*:?\s*([A-Za-z]+)\s+(\d{4})", text)
    if m and m[1].lower() in MONTHS:
        return int(m[2]), MONTHS[m[1].lower()]
    m = re.search(r"(?i)periode\s*:?\s*\d{1,2}[/\-\s]+(\w+)[/\-\s]+(\d{4})", text)
    if m:
        mo = MONTHS.get(m[1].lower()) or (int(m[1]) if m[1].isdigit() else None)
        return int(m[2]), mo
    m = re.search(r"\b(19|20)\d{2}\b", text)
    return (int(m[0]), None) if m else (None, None)
