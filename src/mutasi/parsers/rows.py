"""Parsers for CSV / XLSX exports (internet banking "download mutasi")."""

from __future__ import annotations

import re
from decimal import Decimal

from ..model import Statement, Transaction
from ..utils import CREDIT_MARKERS, DEBIT_MARKERS, parse_amount, parse_date, parse_period
from .base import rows_parser

COLUMNS = {
    "date": ["tanggal transaksi", "tgl transaksi", "tanggal", "tgl", "transaction date",
             "posting date", "post date", "date", "waktu", "tanggal & waktu"],
    "description": ["keterangan", "deskripsi", "description", "uraian", "remark",
                    "remarks", "detail", "rincian", "transaksi", "narasi", "berita"],
    "debit": ["debit", "debet", "db", "mutasi debet", "mutasi debit", "keluar",
              "uang keluar", "withdrawal", "withdrawals", "pengeluaran"],
    "credit": ["kredit", "credit", "cr", "mutasi kredit", "masuk", "uang masuk",
               "deposit", "deposits", "pemasukan"],
    "amount": ["jumlah", "amount", "nominal", "mutasi", "nilai", "total"],
    "type": ["tipe", "type", "jenis", "d/k", "db/cr", "dk", "cr/db", "d/c"],
    "balance": ["saldo", "balance", "saldo akhir", "running balance", "ending balance"],
    "reference": ["referensi", "reference", "no. referensi", "no referensi", "ref", "ref no"],
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().strip("'\"").lower())


def find_header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    """Locate the header row and map logical fields to column indexes."""
    for i, row in enumerate(rows[:40]):
        cells = [_norm(c) for c in row]
        mapping: dict[str, int] = {}
        for field, names in COLUMNS.items():
            for name in names:                       # exact matches first
                if name in cells and cells.index(name) not in mapping.values():
                    mapping[field] = cells.index(name)
                    break
            else:
                for j, c in enumerate(cells):        # then "starts with"
                    if j not in mapping.values() and any(c.startswith(n) for n in names) and c:
                        mapping[field] = j
                        break
        has_money = "amount" in mapping or "debit" in mapping or "credit" in mapping
        if "date" in mapping and has_money:
            return i, mapping
    return None


def _cell(row, idx):
    return row[idx] if idx is not None and idx < len(row) else ""


def parse_table(rows: list[list[str]], bank: str = "generic-csv",
                unmarked_is_credit: bool | None = None) -> Statement:
    flat = "\n".join(" ".join(map(str, r)) for r in rows[:15])
    year, _ = parse_period(flat)
    found = find_header(rows)
    if not found:
        raise ValueError("could not find a header row with a date and an amount column")
    hi, col = found
    st = Statement(bank=bank)
    m = re.search(r"(?i)(?:no\.?\s*rek(?:ening)?|account\s+(?:no|number))\s*:?\s*'?([\d\-]{6,24})", flat)
    if m:
        st.account_number = re.sub(r"\D", "", m[1])

    prev: Decimal | None = None
    for row in rows[hi + 1:]:
        d = parse_date(_cell(row, col.get("date")), year)
        if d is None:
            text = _norm(" ".join(map(str, row)))
            if text.startswith(("saldo awal", "opening balance", "beginning balance")):
                st.opening_balance = _last_amount(row)
                prev = st.opening_balance
            elif text.startswith(("saldo akhir", "closing balance", "ending balance")):
                st.closing_balance = _last_amount(row)
            continue
        desc = str(_cell(row, col.get("description"))).strip()
        balance = parse_amount(_cell(row, col.get("balance"))) if "balance" in col else None

        if "debit" in col or "credit" in col:
            db = abs(parse_amount(_cell(row, col.get("debit"))) or 0)
            cr = abs(parse_amount(_cell(row, col.get("credit"))) or 0)
            amount = Decimal(cr) - Decimal(db)
        else:
            raw = str(_cell(row, col.get("amount")))
            amount = parse_amount(raw) or Decimal(0)
            marker = str(_cell(row, col.get("type"))).strip().upper() if "type" in col else ""
            has_marker = bool(re.search(r"(?i)\b(DB|DR|D|CR|KR|K|C)\.?$", raw.strip()))
            if marker in DEBIT_MARKERS:
                amount = -abs(amount)
            elif marker in CREDIT_MARKERS:
                amount = abs(amount)
            elif not has_marker and amount > 0:
                if balance is not None and prev is not None:
                    amount = amount if balance >= prev else -amount
                elif unmarked_is_credit is False:
                    amount = -amount
        if balance is not None:
            prev = balance
        elif prev is not None:
            prev += amount
        st.transactions.append(Transaction(
            date=d, description=re.sub(r"\s+", " ", desc), amount=amount,
            balance=balance, bank=bank,
            reference=str(_cell(row, col.get("reference"))).strip(),
            raw=",".join(map(str, row))))
    return st


def _last_amount(row) -> Decimal | None:
    for c in reversed(row):
        v = parse_amount(c)
        if v is not None:
            return v
    return None


@rows_parser("generic-csv", lambda rows: 0.1 if find_header(rows) else 0.0,
             "Any CSV/XLSX with recognisable headers (Tanggal, Keterangan, Debit/Kredit or Jumlah, Saldo)")
def generic_csv(rows):
    return parse_table(rows)


def _detect_klikbca(rows) -> float:
    flat = " ".join(_norm(c) for r in rows[:15] for c in r)
    score = 0.0
    if "bca" in flat or "tahapan" in flat:
        score += 0.4
    if "tanggal transaksi" in flat and "cabang" in flat and "jumlah" in flat:
        score += 0.5
    return score


@rows_parser("bca-csv", _detect_klikbca, "KlikBCA / myBCA 'Mutasi Rekening' CSV (Jumlah ends in DB/CR)")
def bca_csv(rows):
    return parse_table(rows, bank="bca")
