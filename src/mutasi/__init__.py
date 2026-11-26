"""mutasi-bank: turn Indonesian bank statements (PDF/CSV/XLSX) into clean data."""

from __future__ import annotations

from pathlib import Path

from . import parsers  # noqa: F401  (registers parsers)
from .model import Statement, Transaction
from .parsers.base import available, parse_rows, parse_text

__version__ = "0.1.0"
__all__ = ["parse", "parse_text", "parse_rows", "available", "Statement",
           "Transaction", "__version__"]


def parse(path: str | Path, bank: str | None = None,
          password: str | None = None) -> Statement:
    """Parse a statement file. The format and bank are detected automatically.

    ``bank`` forces a specific parser (see :func:`available`).
    ``password`` opens password-protected PDF e-statements.
    """
    from .io import read_pdf_text, read_rows

    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        st = parse_text(read_pdf_text(path, password), bank)
    elif suffix in (".txt", ".text"):
        st = parse_text(path.read_text(encoding="utf-8", errors="replace"), bank)
    else:
        st = parse_rows(read_rows(path), bank)
    st.source = str(path)
    return st
