"""Line-based parsers for statements extracted from PDF / TXT.

The generic parser understands most Indonesian e-statements whose rows look
like::

    DATE  DESCRIPTION ...  AMOUNT [DB|CR]  [BALANCE]
    DATE  DESCRIPTION ...  DEBIT  CREDIT  BALANCE

Lines without a leading date are treated as a continuation of the previous
transaction's description. When a row has no DB/CR marker, the direction is
inferred from how the running balance changed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..model import Statement, Transaction
from ..utils import CREDIT_MARKERS, DEBIT_MARKERS, MONTHS, parse_amount, parse_date, parse_period
from .base import text_parser

_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RE = re.compile(
    rf"^\s*(\d{{1,2}}[/.\-]\d{{1,2}}(?:[/.\-]\d{{2,4}})?"
    rf"|\d{{4}}-\d{{2}}-\d{{2}}"
    rf"|\d{{1,2}}[\s\-](?:{_MON})\.?(?:[\s\-]\d{{2,4}})?)(?=\s|$)",
    re.IGNORECASE)
AMOUNT_TOKEN = re.compile(
    r"^\(?-?(?:Rp\.?)?(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+[.,]\d{2})\)?$|^-$",
    re.IGNORECASE)
MARKERS = {"DB", "CR", "D", "K", "DR", "KR"}
SKIP = re.compile(
    r"(?i)^\s*(halaman|page|tanggal\s+keterangan|date\s+description|bersambung|"
    r"saldo\s+akhir|mutasi\s+(cr|db)|total|keterangan|catatan|informasi|"
    r"no\.?\s*rekening|periode|mata\s+uang|nama|alamat)")
OPENING = re.compile(r"(?i)saldo\s+awal|opening\s+balance|beginning\s+balance|saldo\s+sebelumnya")
CLOSING = re.compile(r"(?i)saldo\s+akhir|closing\s+balance|ending\s+balance")


@dataclass
class _Row:
    date: object
    desc: list[str]
    amounts: list[Decimal]
    marker: str | None
    raw: list[str] = field(default_factory=list)


def _split_tail(rest: str):
    """Split trailing amount / marker tokens off a line."""
    tokens = rest.split()
    amounts: list[str] = []
    marker = None
    while tokens:
        t = tokens[-1]
        if t.upper().rstrip(".") in MARKERS and marker is None and len(tokens) > 1 \
                and AMOUNT_TOKEN.match(tokens[-2]):
            marker = t.upper().rstrip(".")
            tokens.pop()
            continue
        if AMOUNT_TOKEN.match(t):
            amounts.insert(0, t)
            tokens.pop()
            continue
        break
    return " ".join(tokens), amounts, marker


def _account(text: str) -> str:
    m = re.search(r"(?i)(?:no\.?\s*rek(?:ening)?|nomor\s+rekening|account\s+(?:no|number))"
                  r"\.?\s*:?\s*([\d\-\s]{6,24}\d)", text)
    return re.sub(r"\D", "", m[1]) if m else ""


def parse_generic_text(text: str, bank: str = "generic",
                       unmarked_is_credit: bool | None = None) -> Statement:
    year, _ = parse_period(text)
    st = Statement(bank=bank, account_number=_account(text))
    m = re.search(r"(?i)periode\s*:?\s*([^\n]+)", text)
    if m:
        st.period = m[1].strip()

    rows: list[_Row] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        dm = DATE_RE.match(line)
        rest = line[dm.end():] if dm else line
        if CLOSING.search(line):
            _, am, _ = _split_tail(rest)
            if am:
                st.closing_balance = parse_amount(am[-1])
            continue
        if OPENING.search(line):
            _, am, _ = _split_tail(rest)
            if am:
                st.opening_balance = parse_amount(am[-1])
            continue
        if dm:
            d = parse_date(dm[1], year)
            desc, amounts, marker = _split_tail(rest)
            if d and amounts:
                vals = [parse_amount(a) or Decimal(0) for a in amounts]
                rows.append(_Row(d, [desc.strip()], vals, marker, [line]))
                continue
        if rows and not SKIP.match(line) and len(line.strip()) < 120:
            desc, amounts, _ = _split_tail(line.strip())
            if not amounts and desc:
                rows[-1].desc.append(desc)
                rows[-1].raw.append(line)

    prev = st.opening_balance
    for r in rows:
        amount, balance = _resolve(r, prev, unmarked_is_credit)
        if balance is not None:
            prev = balance
        elif prev is not None:
            prev += amount
        desc = " ".join(p for p in r.desc if p)
        ref = ""
        mref = re.search(r"\b(\d{4}/[A-Z0-9]+/[A-Z0-9]+)\b", desc)
        if mref:
            ref = mref[1]
        st.transactions.append(Transaction(
            date=r.date, description=re.sub(r"\s+", " ", desc).strip(),
            amount=amount, balance=balance, bank=bank, reference=ref,
            raw="\n".join(r.raw)))
    return st


def _resolve(r: _Row, prev: Decimal | None, unmarked_is_credit: bool | None):
    vals = [abs(v) for v in r.amounts]
    balance = None
    if len(vals) >= 3:                       # debit, credit, balance
        debit, credit, balance = vals[-3], vals[-2], r.amounts[-1]
        return credit - debit, balance
    if len(vals) == 2:                       # amount, balance
        amt, balance = vals[0], r.amounts[1]
    else:
        amt = vals[0]
    if r.marker:
        sign = -1 if r.marker in DEBIT_MARKERS else 1
    elif r.amounts[0] < 0:
        sign = -1
    elif balance is not None and prev is not None:
        sign = 1 if balance >= prev else -1
    elif unmarked_is_credit is not None:
        sign = 1 if unmarked_is_credit else -1
    else:
        sign = _guess_sign(" ".join(r.desc))
    return amt * sign, balance


_DEBIT_WORDS = re.compile(r"(?i)\b(DB|DEBIT|DEBET|TARIK|TARIKAN|BIAYA|PAJAK|ADM|PEMBAYARAN|"
                          r"BAYAR|TRANSFER KE|TRF KE|PURCHASE|WITHDRAWAL|QRIS)\b")
_CREDIT_WORDS = re.compile(r"(?i)\b(CR|KREDIT|CREDIT|SETOR|SETORAN|BUNGA|TRANSFER DARI|"
                           r"TRF DARI|DEPOSIT|REFUND|GAJI|SALARY)\b")


def _guess_sign(desc: str) -> int:
    """Last resort when there is no marker and no balance: look at keywords."""
    if _CREDIT_WORDS.search(desc) and not _DEBIT_WORDS.search(desc):
        return 1
    return -1  # most unmarked rows in statements are spending


# --------------------------------------------------------------------------- #
# Registered parsers
# --------------------------------------------------------------------------- #
def _detect_generic(text: str) -> float:
    return 0.1


@text_parser("generic", _detect_generic,
             "Any statement with one transaction per line (DATE ... AMOUNT [BALANCE])")
def generic(text: str) -> Statement:
    return parse_generic_text(text)


def _detect_bca(text: str) -> float:
    t = text.upper()
    score = 0.0
    if "BCA" in t or "BANK CENTRAL ASIA" in t:
        score += 0.5
    if "TAHAPAN" in t or "KLIKBCA" in t:
        score += 0.3
    if re.search(r"TANGGAL\s+KETERANGAN\s+CBG\s+MUTASI\s+SALDO", t):
        score += 0.5
    return score


@text_parser("bca", _detect_bca, "BCA e-statement (PDF) - rows marked DB are debits")
def bca(text: str) -> Statement:
    st = parse_generic_text(text, bank="bca", unmarked_is_credit=True)
    for t in st.transactions:   # strip the 4-digit branch code (CBG) BCA prints before the amount
        t.description = re.sub(r"\s+\d{4}$", "", t.description)
    return st


def _detect_mandiri(text: str) -> float:
    t = text.upper()
    return 0.6 if ("MANDIRI" in t and ("REKENING" in t or "ACCOUNT" in t)) else 0.0


@text_parser("mandiri", _detect_mandiri, "Bank Mandiri statement (debit/credit/balance columns)")
def mandiri(text: str) -> Statement:
    return parse_generic_text(text, bank="mandiri")


def _detect_bri(text: str) -> float:
    t = text.upper()
    return 0.6 if ("BANK RAKYAT INDONESIA" in t or re.search(r"\bBRI\b", t)) else 0.0


@text_parser("bri", _detect_bri, "BRI statement (debit/credit/balance columns)")
def bri(text: str) -> Statement:
    return parse_generic_text(text, bank="bri")


def _detect_bni(text: str) -> float:
    t = text.upper()
    return 0.6 if ("BANK NEGARA INDONESIA" in t or re.search(r"\bBNI\b", t)) else 0.0


@text_parser("bni", _detect_bni, "BNI statement (amount with D/K marker or debit/credit columns)")
def bni(text: str) -> Statement:
    return parse_generic_text(text, bank="bni")
