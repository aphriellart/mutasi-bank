"""Anonymise statement text so it can be shared in a bug report.

Keeps the *structure* a parser needs (line layout, dates, number formats,
DB/CR markers and common statement keywords) and masks everything personal:
names, descriptions, account numbers and the digits of amounts.
"""

from __future__ import annotations

import re

KEEP = {
    # layout / header words
    "tanggal", "tgl", "keterangan", "uraian", "deskripsi", "cbg", "cabang", "mutasi",
    "saldo", "awal", "akhir", "debit", "debet", "kredit", "credit", "jumlah", "periode",
    "halaman", "page", "rekening", "no", "nomor", "mata", "uang", "idr", "rp", "total",
    "bersambung", "catatan", "date", "description", "balance", "amount", "opening",
    "closing", "transaksi", "nama", "alamat", "valuta", "referensi", "ref",
    # markers
    "db", "cr", "d", "k", "dr", "kr",
    # common transaction keywords (not personal)
    "trsf", "transfer", "e-banking", "kartu", "biaya", "adm", "bunga", "pajak", "tarik",
    "tunai", "setor", "setoran", "atm", "qris", "bi-fast", "bifast", "switching", "flazz",
    "va", "virtual", "account", "kliring", "rtgs", "byr", "bayar", "pembayaran",
    "tahapan", "bca", "mandiri", "bri", "bni", "bank", "tbk", "pt", "ke", "dari",
    # months
    "jan", "januari", "feb", "februari", "mar", "maret", "apr", "april", "mei", "jun",
    "juni", "jul", "juli", "agu", "agt", "agustus", "aug", "sep", "september", "okt",
    "oktober", "oct", "nov", "november", "des", "desember", "dec",
}

_AMOUNT = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+[.,]\d{2}")
_DATE = re.compile(r"\b\d{1,2}[/.\-]\d{1,2}(?:[/.\-]\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b")
_WORD = re.compile(r"[A-Za-z][A-Za-z\-']*")


def _mask_digits(s: str) -> str:
    out, first = [], True
    for ch in s:
        if ch.isdigit():
            out.append("1" if first else "0")   # keeps magnitude: 1,234,567.89 -> 1,000,000.00
            first = False
        else:
            out.append(ch)
    return "".join(out)


def anonymize_line(line: str) -> str:
    keep: list[tuple[int, int, str]] = []
    for m in _DATE.finditer(line):
        keep.append((m.start(), m.end(), m[0]))
    taken = [(s, e) for s, e, _ in keep]

    def free(s, e):
        return all(e <= a or s >= b for a, b in taken)

    for m in _AMOUNT.finditer(line):
        if free(m.start(), m.end()):
            keep.append((m.start(), m.end(), _mask_digits(m[0])))
            taken.append((m.start(), m.end()))
    out, pos = [], 0
    for s, e, rep in sorted(keep):
        out.append(_mask_rest(line[pos:s]))
        out.append(rep)
        pos = e
    out.append(_mask_rest(line[pos:]))
    return "".join(out)


def _mask_rest(s: str) -> str:
    # account numbers, references, branch codes; keep years (19xx/20xx) for the period
    s = re.sub(r"\d+", lambda m: m[0] if re.fullmatch(r"(19|20)\d\d", m[0]) else "9" * len(m[0]), s)
    return _WORD.sub(lambda m: m[0] if m[0].lower() in KEEP else "X" * len(m[0]), s)


def anonymize(text: str) -> str:
    return "\n".join(anonymize_line(line) for line in text.splitlines())
