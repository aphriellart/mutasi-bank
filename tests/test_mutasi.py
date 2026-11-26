import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from mutasi import parse, parse_text
from mutasi.cli import main
from mutasi.io import to_csv, to_ofx
from mutasi.utils import parse_amount, parse_date

FX = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("raw,expected", [
    ("1.234.567,89", D("1234567.89")),
    ("1,234,567.89", D("1234567.89")),
    ("1,234,567.89 DB", D("-1234567.89")),
    ("250000.00 CR", D("250000.00")),
    ("Rp 15.000", D("15000")),
    ("Rp15.000,50", D("15000.50")),
    ("(1.000,00)", D("-1000.00")),
    ("-500", D("-500")),
    ("12,5", D("12.5")),
    ("1.500", D("1500")),
    ("75,500.00 D", D("-75500.00")),
    ("", None),
    ("-", None),
    ("abc", None),
])
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw,year,expected", [
    ("31/12/2026", None, date(2026, 12, 31)),
    ("31/12/26", None, date(2026, 12, 31)),
    ("'05/02", 2026, date(2026, 2, 5)),
    ("05-Agu-2026", None, date(2026, 8, 5)),
    ("5 Desember 2026", None, date(2026, 12, 5)),
    ("01 Mar 2026", None, date(2026, 3, 1)),
    ("2026-04-01", None, date(2026, 4, 1)),
    ("05/02", None, None),
    ("31/02/2026", None, None),
])
def test_parse_date(raw, year, expected):
    assert parse_date(raw, year) == expected


def test_bca_estatement():
    st = parse(FX / "bca_estatement.txt")
    assert st.bank == "bca"
    assert st.account_number == "1234567890"
    assert st.opening_balance == D("10000000.00")
    assert st.closing_balance == D("11160734.56")
    t = st.transactions
    assert len(t) == 5
    assert t[0].amount == D("-250000.00")
    assert t[0].description.endswith("TOKO ABC")
    assert t[0].reference == "0202/FTSCY/WS95031"
    assert t[1].description == "KARTU DEBIT ALFAMART"          # branch code stripped
    assert t[2].amount == D("1500000.00")
    assert "GAJI FEB" in t[2].description
    assert t[4].date == date(2026, 2, 28)
    assert st.validate() == []
    assert st.total_debit == D("340500.00")


def test_generic_columns():
    st = parse(FX / "generic_columns.txt")
    assert st.account_number == "9876543210"
    assert st.opening_balance == D("5000000.00")
    assert [t.amount for t in st.transactions] == [D("2000000"), D("-350000"), D("-500000")]
    assert st.transactions[2].description == "Tarik Tunai ATM lokasi ATM Sudirman"
    assert st.validate() == []


def test_klikbca_csv():
    st = parse(FX / "klikbca.csv")
    assert st.bank == "bca"
    assert st.account_number == "1234567890"
    assert [t.amount for t in st.transactions] == [D("-250000"), D("1500000"), D("-15000")]
    assert st.transactions[0].date == date(2026, 2, 2)
    assert st.opening_balance == D("10000000")
    assert st.closing_balance == D("11235000")
    assert st.validate() == []


def test_semicolon_csv():
    st = parse(FX / "semicolon_id.csv")
    assert [t.amount for t in st.transactions] == [D("1000000"), D("-45500"), D("-200000")]
    assert st.transactions[-1].balance == D("754500")


def test_validate_catches_errors():
    text = (FX / "bca_estatement.txt").read_text().replace("15,000.00 DB", "16,000.00 DB")
    st = parse_text(text)
    assert st.validate()


def test_infer_direction_from_balance():
    text = ("Saldo Awal 1.000.000,00\n"
            "01/05/2026 sesuatu 100.000,00 900.000,00\n"
            "02/05/2026 lain 50.000,00 950.000,00\n")
    st = parse_text(text, bank="generic")
    assert [t.amount for t in st.transactions] == [D("-100000"), D("50000")]


def test_exports(tmp_path):
    st = parse(FX / "bca_estatement.txt")
    csv_text = to_csv([st])
    assert csv_text.splitlines()[0].startswith("date,description,debit,credit")
    assert "2026-02-02" in csv_text
    ofx = to_ofx([st])
    assert ofx.count("<STMTTRN>") == 5
    assert "<TRNAMT>-250000.00</TRNAMT>" in ofx
    ids = {t.id for t in st.transactions}
    assert len(ids) == 5


def test_cli(tmp_path, capsys):
    out = tmp_path / "x.json"
    assert main([str(FX / "klikbca.csv"), "-o", str(out), "--check"]) == 0
    data = json.loads(out.read_text())
    assert len(data["transactions"]) == 3
    assert main(["--list"]) == 0
    assert "bca" in capsys.readouterr().out
    assert main([str(FX / "bca_estatement.txt"), str(FX / "semicolon_id.csv"),
                 "-f", "csv", "-o", str(tmp_path / "all.csv")]) == 0
    assert len((tmp_path / "all.csv").read_text().splitlines()) == 1 + 5 + 3


def test_pdf_roundtrip(tmp_path):
    """Write the BCA fixture into a real PDF and parse it back."""
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    lines = (FX / "bca_estatement.txt").read_text().splitlines()
    fig = plt.figure(figsize=(8.27, 11.69))
    for i, line in enumerate(lines):
        fig.text(0.05, 0.95 - i * 0.03, line, family="monospace", fontsize=8)
    pdf = tmp_path / "bca.pdf"
    fig.savefig(pdf)
    plt.close(fig)
    st = parse(pdf)
    assert st.bank == "bca"
    assert len(st.transactions) == 5
    assert st.validate() == []


def test_anonymize_keeps_structure():
    from mutasi.anon import anonymize
    from mutasi import parse_text

    src = (FX / "bca_estatement.txt").read_text()
    anon = anonymize(src)
    assert "BUDI" not in anon and "1234567890" not in anon and "ALFAMART" not in anon
    assert "02/02 TRSF E-BANKING DB" in anon
    assert "1,000,000.00" in anon            # 9,674,500.00 -> 1,000,000.00 keeps format
    st = parse_text(anon)                     # structure still parses
    assert st.bank == "bca" and len(st.transactions) == 5
    assert st.transactions[0].date.year == 2026


def test_cli_anon_text(tmp_path):
    out = tmp_path / "anon.txt"
    assert main([str(FX / "bca_estatement.txt"), "--anon-text", str(out), "-o", str(tmp_path / "x.csv")]) == 0
    assert "TOKO ABC" not in out.read_text(encoding="utf-8")
