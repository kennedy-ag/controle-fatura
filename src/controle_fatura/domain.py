from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class ExpenseSummary:
    expense_id: int
    purchase_date: date
    description: str
    category: str
    total: Decimal
    remaining: Decimal
    installment_amount: Decimal
    installment_count: int
    remaining_installments: int
    remaining_months: str
    owner: bool
    card: str


@dataclass(frozen=True)
class InvoiceSummary:
    month: date
    amount: Decimal


@dataclass(frozen=True)
class InvoiceLine:
    installment_id: int
    description: str
    amount: Decimal
    due_date: date
    paid: bool
