"""Data model: a statement and its transactions."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class Transaction:
    date: date
    description: str
    amount: Decimal                 # positive = money in (credit), negative = out (debit)
    balance: Decimal | None = None
    bank: str = ""
    reference: str = ""
    raw: str = ""

    @property
    def debit(self) -> Decimal:
        return -self.amount if self.amount < 0 else Decimal(0)

    @property
    def credit(self) -> Decimal:
        return self.amount if self.amount > 0 else Decimal(0)

    @property
    def type(self) -> str:
        return "CR" if self.amount >= 0 else "DB"

    @property
    def id(self) -> str:
        """Stable id, used as FITID in OFX exports and for de-duplication."""
        key = f"{self.bank}|{self.date}|{self.description}|{self.amount}|{self.balance}"
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("raw")
        d["date"] = self.date.isoformat()
        d["amount"] = str(self.amount)
        d["balance"] = None if self.balance is None else str(self.balance)
        d["debit"] = str(self.debit)
        d["credit"] = str(self.credit)
        d["type"] = self.type
        d["id"] = self.id
        return d


@dataclass
class Statement:
    bank: str
    transactions: list[Transaction] = field(default_factory=list)
    account_number: str = ""
    account_name: str = ""
    currency: str = "IDR"
    period: str = ""
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    source: str = ""

    @property
    def total_debit(self) -> Decimal:
        return sum((t.debit for t in self.transactions), Decimal(0))

    @property
    def total_credit(self) -> Decimal:
        return sum((t.credit for t in self.transactions), Decimal(0))

    def validate(self) -> list[str]:
        """Check that amounts add up to the printed balances.

        Returns a list of human-readable problems (empty when consistent).
        """
        problems: list[str] = []
        bal = self.opening_balance
        for i, t in enumerate(self.transactions, 1):
            if bal is not None:
                bal += t.amount
                if t.balance is not None and t.balance != bal:
                    problems.append(
                        f"row {i} ({t.date} {t.description[:30]!r}): expected balance "
                        f"{bal:,} but statement says {t.balance:,}")
                    bal = t.balance
            elif t.balance is not None:
                bal = t.balance
        if (self.closing_balance is not None and bal is not None
                and self.opening_balance is not None and bal != self.closing_balance):
            problems.append(f"closing balance {self.closing_balance:,} != computed {bal:,}")
        return problems

    def to_dict(self) -> dict:
        return {
            "bank": self.bank,
            "account_number": self.account_number,
            "account_name": self.account_name,
            "currency": self.currency,
            "period": self.period,
            "opening_balance": None if self.opening_balance is None else str(self.opening_balance),
            "closing_balance": None if self.closing_balance is None else str(self.closing_balance),
            "total_debit": str(self.total_debit),
            "total_credit": str(self.total_credit),
            "transactions": [t.to_dict() for t in self.transactions],
        }
