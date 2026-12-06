import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Sequence

from .domain import ExpenseSummary, InvoiceLine, InvoiceSummary
from .repository import ExpenseRepository

_CENT = Decimal("0.01")


class ExpenseService:
    def __init__(self, repository: ExpenseRepository) -> None:
        self.repository = repository

    def add_expense(
        self,
        description: str,
        total: str | Decimal,
        installment_count: str | int,
        owner: bool,
        card: str,
        purchase_date: str | date,
        first_invoice_month: str | date,
        category: str = "Operacional",
    ) -> int:
        description, card, category = _validate_expense_metadata(
            description, card, category
        )

        amount = parse_money(total)
        if amount <= 0:
            raise ValueError("O valor deve ser maior que zero.")
        total_cents = int(amount * 100)
        count = _parse_installment_count(installment_count)
        if count > total_cents:
            raise ValueError("A quantidade de parcelas não pode exceder o total em centavos.")

        purchase_day = parse_date(purchase_date)
        first_month = parse_month(first_invoice_month)
        schedule = _create_schedule(total_cents, count, first_month)
        return self.repository.create_expense(
            purchase_day, description, total_cents, owner, card, schedule, category
        )

    def update_expense(
        self,
        expense_id: int,
        description: str,
        owner: bool,
        card: str,
        purchase_date: str | date,
        category: str,
    ) -> None:
        if expense_id <= 0:
            raise ValueError("Selecione um lançamento válido para editar.")
        description, card, category = _validate_expense_metadata(
            description, card, category
        )
        self.repository.update_expense(
            expense_id,
            parse_date(purchase_date),
            description,
            owner,
            card,
            category,
        )

    def list_expenses(self) -> list[ExpenseSummary]:
        return self.repository.list_expenses()

    def list_invoice_summary(self) -> list[InvoiceSummary]:
        return self.repository.list_invoice_summary()

    def list_invoice_lines(self, month: date) -> list[InvoiceLine]:
        return self.repository.list_invoice_lines(month)

    def get_invoice_total(self, month: date) -> Decimal:
        return self.repository.get_invoice_total(month)

    def get_open_balance(self) -> Decimal:
        return self.repository.get_open_balance()

    def pay_invoice(self, month: date) -> int:
        return self.repository.pay_invoice(month)

    def delete_expenses(self, expense_ids: Sequence[int]) -> None:
        if not expense_ids or any(expense_id <= 0 for expense_id in expense_ids):
            raise ValueError("Selecione ao menos um lançamento válido.")
        self.repository.delete_expenses(expense_ids)


def _validate_expense_metadata(
    description: str, card: str, category: str
) -> tuple[str, str, str]:
    description = description.strip()
    card = card.strip()
    category = category.strip()
    if not description:
        raise ValueError("Informe a descrição da compra.")
    if len(description) > 100:
        raise ValueError("A descrição deve ter no máximo 100 caracteres.")
    if not card:
        raise ValueError("Informe o cartão utilizado.")
    if len(card) > 40:
        raise ValueError("O nome do cartão deve ter no máximo 40 caracteres.")
    return description, card, category


def parse_money(value: str | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        raw_value = value
    else:
        raw = value.strip().replace("R$", "").replace(" ", "")
        if "," in raw and "." in raw:
            if raw.rfind(",") > raw.rfind("."):
                raw = raw.replace(".", "").replace(",", ".")
            else:
                raw = raw.replace(",", "")
        else:
            raw = raw.replace(",", ".")
        try:
            raw_value = Decimal(raw)
        except InvalidOperation as error:
            raise ValueError("Informe um valor monetário válido.") from error
    if not raw_value.is_finite():
        raise ValueError("Informe um valor monetário válido.")
    return raw_value.quantize(_CENT, rounding=ROUND_HALF_UP)


def parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    raw = value.strip()
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, pattern).date()
        except ValueError:
            continue
    raise ValueError("Use uma data válida no formato DD/MM/AAAA.")


def parse_month(value: str | date) -> date:
    if isinstance(value, date):
        return date(value.year, value.month, 1)
    raw = value.strip()
    for pattern in ("%m/%Y", "%Y-%m", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(raw, pattern).date()
            return date(parsed.year, parsed.month, 1)
        except ValueError:
            continue
    raise ValueError("Use um mês válido no formato MM/AAAA.")


def format_money(value: Decimal) -> str:
    formatted = f"{value:,.2f}"
    return formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def _parse_installment_count(value: str | int) -> int:
    raw = str(value).strip()
    if not re.fullmatch(r"\d+", raw):
        raise ValueError("A quantidade de parcelas deve ser um inteiro positivo.")
    count = int(raw)
    if count <= 0:
        raise ValueError("A quantidade de parcelas deve ser um inteiro positivo.")
    return count


def _create_schedule(
    total_cents: int, count: int, first_month: date
) -> list[tuple[date, int]]:
    base_amount, extra_cents = divmod(total_cents, count)
    schedule: list[tuple[date, int]] = []
    for index in range(count):
        due_month = _add_months(first_month, index)
        installment_cents = base_amount + (1 if index < extra_cents else 0)
        schedule.append((due_month, installment_cents))
    return schedule


def _add_months(month: date, offset: int) -> date:
    month_index = month.year * 12 + month.month - 1 + offset
    year, zero_based_month = divmod(month_index, 12)
    return date(year, zero_based_month + 1, 1)
