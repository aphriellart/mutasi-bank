"""``mutasi`` command line tool."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, available, parse
from .io import WRITERS
from .parsers.base import DESCRIPTIONS


def _fmt(n) -> str:
    return f"{n:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="mutasi",
        description="Ubah mutasi / e-statement bank Indonesia (PDF, CSV, XLSX) "
                    "menjadi CSV, JSON, atau OFX.")
    p.add_argument("files", nargs="*", help="file mutasi (.pdf, .csv, .xlsx, .txt)")
    p.add_argument("-b", "--bank", help="paksa parser tertentu (lihat --list)")
    p.add_argument("-p", "--password", nargs="?", const="?",
                   help="password PDF e-statement; tulis -p saja untuk diketik tersembunyi")
    p.add_argument("--anon-text", metavar="FILE",
                   help="simpan teks hasil baca yang sudah dianonimkan (untuk lapor bug)")
    p.add_argument("-f", "--format", choices=sorted(WRITERS), help="format output (default dari ekstensi -o, atau csv)")
    p.add_argument("-o", "--output", help="file output (default: stdout)")
    p.add_argument("--check", action="store_true",
                   help="validasi saldo berjalan; exit 1 jika tidak cocok")
    p.add_argument("--list", action="store_true", help="tampilkan parser yang tersedia")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    a = p.parse_args(argv)

    if a.list:
        for kind, names in available().items():
            print(f"{kind}:")
            for n in names:
                print(f"  {n:<12} {DESCRIPTIONS.get(n, '')}")
        return 0
    if not a.files:
        p.error("butuh minimal satu file")

    if a.password == "?":
        import getpass
        a.password = getpass.getpass("Password PDF: ")

    if a.anon_text:
        from .anon import anonymize
        from .io import read_pdf_text
        chunks = []
        for f in a.files:
            path = Path(f)
            if path.suffix.lower() == ".pdf":
                text = read_pdf_text(path, a.password)
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
            chunks.append(anonymize(text))
        Path(a.anon_text).write_text("\n".join(chunks), encoding="utf-8")
        print(f"teks anonim disimpan ke {a.anon_text}", file=sys.stderr)

    statements, problems = [], 0
    for f in a.files:
        try:
            st = parse(f, bank=a.bank, password=a.password)
        except Exception as exc:
            print(f"mutasi: {f}: {exc}", file=sys.stderr)
            return 2
        statements.append(st)
        issues = st.validate()
        problems += len(issues)
        print(f"{f}: {st.bank}, {len(st.transactions)} transaksi, "
              f"debit {_fmt(st.total_debit)}, kredit {_fmt(st.total_credit)}"
              + (f", {len(issues)} masalah saldo" if issues else ", saldo cocok"),
              file=sys.stderr)
        for i in issues[:10]:
            print(f"  ! {i}", file=sys.stderr)

    fmt = a.format or (Path(a.output).suffix.lstrip(".").lower() if a.output else "csv")
    if fmt not in WRITERS:
        fmt = "csv"
    out = WRITERS[fmt](statements)
    if a.output:
        Path(a.output).write_text(out, encoding="utf-8", newline="")
    else:
        sys.stdout.write(out)
    return 1 if (a.check and problems) else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
