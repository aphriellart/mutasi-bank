"""Reading input files and writing exports."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime
from pathlib import Path

from .model import Statement


# --------------------------------------------------------------------------- #
# Readers
# --------------------------------------------------------------------------- #
def read_pdf_text(path: str | Path, password: str | None = None) -> str:
    """Extract text from a (possibly password-protected) PDF statement."""
    import pdfplumber

    pages = []
    with pdfplumber.open(str(path), password=password or "") as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text(layout=False, x_tolerance=1.5) or "")
    return "\n".join(pages)


def read_rows(path: str | Path) -> list[list[str]]:
    """Read a CSV (any delimiter / encoding) or XLSX file into rows of strings."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("Reading XLSX needs: pip install 'mutasi-bank[xlsx]'") from exc
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        rows = []
        for row in wb.active.iter_rows(values_only=True):
            rows.append(["" if v is None else _cell_str(v) for v in row])
        return rows
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        delim = max(",;\t|", key=sample.count)
    return [row for row in csv.reader(io.StringIO(text), delimiter=delim)]


def _cell_str(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    return str(v)


# --------------------------------------------------------------------------- #
# Writers
# --------------------------------------------------------------------------- #
CSV_FIELDS = ["date", "description", "debit", "credit", "amount", "balance",
              "type", "reference", "bank", "id"]


def to_csv(statements: list[Statement]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    for st in statements:
        for t in st.transactions:
            w.writerow(t.to_dict())
    return buf.getvalue()


def to_json(statements: list[Statement]) -> str:
    data = [s.to_dict() for s in statements]
    return json.dumps(data[0] if len(data) == 1 else data, indent=2, ensure_ascii=False)


def to_ofx(statements: list[Statement]) -> str:
    """OFX 2.x export - imports into GnuCash, HomeBank, Money Manager Ex, ..."""
    now = datetime.now().strftime("%Y%m%d%H%M%S")
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<?OFX OFXHEADER="200" VERSION="211" SECURITY="NONE" OLDFILEUID="NONE" NEWFILEUID="NONE"?>',
             "<OFX><SIGNONMSGSRSV1><SONRS><STATUS><CODE>0</CODE><SEVERITY>INFO</SEVERITY></STATUS>",
             f"<DTSERVER>{now}</DTSERVER><LANGUAGE>IND</LANGUAGE></SONRS></SIGNONMSGSRSV1>",
             "<BANKMSGSRSV1>"]
    for st in statements:
        txs = st.transactions
        start = min((t.date for t in txs), default=None)
        end = max((t.date for t in txs), default=None)
        parts.append("<STMTTRNRS><TRNUID>1</TRNUID><STATUS><CODE>0</CODE><SEVERITY>INFO</SEVERITY></STATUS><STMTRS>")
        parts.append(f"<CURDEF>{st.currency}</CURDEF><BANKACCTFROM><BANKID>{_x(st.bank.upper())}</BANKID>"
                     f"<ACCTID>{_x(st.account_number or 'UNKNOWN')}</ACCTID><ACCTTYPE>CHECKING</ACCTTYPE></BANKACCTFROM>")
        parts.append("<BANKTRANLIST>")
        if start:
            parts.append(f"<DTSTART>{start:%Y%m%d}</DTSTART><DTEND>{end:%Y%m%d}</DTEND>")
        for t in txs:
            parts.append(
                f"<STMTTRN><TRNTYPE>{'CREDIT' if t.amount >= 0 else 'DEBIT'}</TRNTYPE>"
                f"<DTPOSTED>{t.date:%Y%m%d}</DTPOSTED><TRNAMT>{t.amount:.2f}</TRNAMT>"
                f"<FITID>{t.id}</FITID><NAME>{_x(t.description[:32])}</NAME>"
                f"<MEMO>{_x(t.description)}</MEMO></STMTTRN>")
        parts.append("</BANKTRANLIST>")
        bal = st.closing_balance
        if bal is None:
            bal = next((t.balance for t in reversed(txs) if t.balance is not None), None)
        if bal is not None and end:
            parts.append(f"<LEDGERBAL><BALAMT>{bal:.2f}</BALAMT><DTASOF>{end:%Y%m%d}</DTASOF></LEDGERBAL>")
        parts.append("</STMTRS></STMTTRNRS>")
    parts.append("</BANKMSGSRSV1></OFX>")
    return "\n".join(parts)


def _x(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


WRITERS = {"csv": to_csv, "json": to_json, "ofx": to_ofx}
