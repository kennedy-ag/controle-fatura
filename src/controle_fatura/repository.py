import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterator, Sequence

from .domain import ExpenseSummary, InvoiceLine, InvoiceSummary

_MONTH_INITIALS = ("J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D")


class ExpenseRepository:
    def __init__(self, database_path: Path | str) -> None:
        self.database_path = Path(database_path).expanduser()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS expense (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_date TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Operacional',
                    total_cents INTEGER NOT NULL CHECK (total_cents > 0),
                    owner INTEGER NOT NULL CHECK (owner IN (0, 1)),
                    card TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS installment (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    expense_id INTEGER NOT NULL REFERENCES expense(id) ON DELETE CASCADE,
                    sequence INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
                    paid_at TEXT,
                    UNIQUE (expense_id, sequence)
                );

                CREATE INDEX IF NOT EXISTS idx_installment_due_paid
                    ON installment (due_date, paid_at);
                """
            )
            expense_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(expense)")
            }
            if "category" not in expense_columns:
                connection.execute(
                    "ALTER TABLE expense ADD COLUMN category TEXT NOT NULL "
                    "DEFAULT 'Operacional'"
                )

    def create_expense(
        self,
        purchase_date: date,
        description: str,
        total_cents: int,
        owner: bool,
        card: str,
        installments: Sequence[tuple[date, int]],
        category: str = "Operacional",
    ) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO expense
                   (purchase_date, description, category, total_cents, owner, card)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    purchase_date.isoformat(),
                    description,
                    category,
                    total_cents,
                    int(owner),
                    card,
                ),
            )
            expense_id = int(cursor.lastrowid)
            connection.executemany(
                """INSERT INTO installment
                   (expense_id, sequence, due_date, amount_cents)
                   VALUES (?, ?, ?, ?)""",
                [
                    (expense_id, index, due_date.isoformat(), amount_cents)
                    for index, (due_date, amount_cents) in enumerate(installments, start=1)
                ],
            )
        return expense_id

    def list_expenses(self) -> list[ExpenseSummary]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT e.id, e.purchase_date, e.description, e.category, e.total_cents,
                          e.owner, e.card,
                          COUNT(i.id) AS installment_count,
                          COALESCE(SUM(CASE WHEN i.paid_at IS NULL THEN 1 ELSE 0 END), 0)
                              AS remaining_installments,
                          COALESCE(SUM(CASE WHEN i.paid_at IS NULL THEN i.amount_cents ELSE 0 END), 0)
                              AS remaining_cents,
                          (SELECT amount_cents FROM installment AS next_i
                           WHERE next_i.expense_id = e.id AND next_i.paid_at IS NULL
                           ORDER BY next_i.sequence LIMIT 1) AS installment_amount_cents
                   FROM expense AS e
                   LEFT JOIN installment AS i ON i.expense_id = e.id
                   GROUP BY e.id
                   HAVING SUM(CASE WHEN i.paid_at IS NULL THEN 1 ELSE 0 END) > 0
                   ORDER BY e.purchase_date DESC, e.id DESC"""
            ).fetchall()
            installment_rows = connection.execute(
                """SELECT expense_id, due_date
                   FROM installment
                   WHERE paid_at IS NULL
                   ORDER BY expense_id, sequence"""
            ).fetchall()
        initials_by_expense: dict[int, list[str]] = {}
        for installment_row in installment_rows:
            month_number = date.fromisoformat(installment_row["due_date"]).month
            initials_by_expense.setdefault(installment_row["expense_id"], []).append(
                _MONTH_INITIALS[month_number - 1]
            )
        return [
            ExpenseSummary(
                expense_id=row["id"],
                purchase_date=date.fromisoformat(row["purchase_date"]),
                description=row["description"],
                category=row["category"],
                total=Decimal(row["total_cents"]) / 100,
                remaining=Decimal(row["remaining_cents"]) / 100,
                installment_amount=Decimal(row["installment_amount_cents"] or 0) / 100,
                installment_count=row["installment_count"],
                remaining_installments=row["remaining_installments"],
                remaining_months="".join(initials_by_expense.get(row["id"], [])),
                owner=bool(row["owner"]),
                card=row["card"],
            )
            for row in rows
        ]

    def list_invoice_summary(self) -> list[InvoiceSummary]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT substr(due_date, 1, 7) AS invoice_month,
                          SUM(amount_cents) AS amount_cents
                   FROM installment
                   WHERE paid_at IS NULL
                   GROUP BY invoice_month
                   ORDER BY invoice_month"""
            ).fetchall()
        return [
            InvoiceSummary(
                month=date.fromisoformat(f"{row['invoice_month']}-01"),
                amount=Decimal(row["amount_cents"]) / 100,
            )
            for row in rows
        ]

    def list_invoice_lines(self, month: date) -> list[InvoiceLine]:
        start = date(month.year, month.month, 1)
        end = _next_month(start)
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT i.id, e.description, i.amount_cents, i.due_date, i.paid_at
                   FROM installment AS i
                   JOIN expense AS e ON e.id = i.expense_id
                   WHERE i.due_date >= ? AND i.due_date < ?
                   ORDER BY e.description, i.sequence""",
                (start.isoformat(), end.isoformat()),
            ).fetchall()
        return [
            InvoiceLine(
                installment_id=row["id"],
                description=row["description"],
                amount=Decimal(row["amount_cents"]) / 100,
                due_date=date.fromisoformat(row["due_date"]),
                paid=row["paid_at"] is not None,
            )
            for row in rows
        ]

    def get_invoice_total(self, month: date) -> Decimal:
        start = date(month.year, month.month, 1)
        end = _next_month(start)
        with self._connect() as connection:
            row = connection.execute(
                """SELECT COALESCE(SUM(amount_cents), 0) AS amount_cents
                   FROM installment
                   WHERE paid_at IS NULL AND due_date >= ? AND due_date < ?""",
                (start.isoformat(), end.isoformat()),
            ).fetchone()
        return Decimal(row["amount_cents"]) / 100

    def get_open_balance(self) -> Decimal:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT COALESCE(SUM(amount_cents), 0) AS amount_cents
                   FROM installment WHERE paid_at IS NULL"""
            ).fetchone()
        return Decimal(row["amount_cents"]) / 100

    def pay_invoice(self, month: date) -> int:
        start = date(month.year, month.month, 1)
        end = _next_month(start)
        paid_at = datetime.now().astimezone().isoformat(timespec="seconds")
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE installment SET paid_at = ?
                   WHERE paid_at IS NULL AND due_date >= ? AND due_date < ?""",
                (paid_at, start.isoformat(), end.isoformat()),
            )
        return cursor.rowcount

    def delete_expenses(self, expense_ids: Sequence[int]) -> None:
        ids = tuple(dict.fromkeys(expense_ids))
        if not ids:
            return
        placeholders = ", ".join("?" for _ in ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT id FROM expense WHERE id IN ({placeholders})", ids
            ).fetchall()
            found = {row["id"] for row in rows}
            missing = set(ids) - found
            if missing:
                raise ValueError(f"Lançamentos não encontrados: {', '.join(map(str, sorted(missing)))}")
            connection.execute(f"DELETE FROM expense WHERE id IN ({placeholders})", ids)

    def update_expense(
        self,
        expense_id: int,
        purchase_date: date,
        description: str,
        owner: bool,
        card: str,
        category: str,
    ) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE expense
                   SET purchase_date = ?, description = ?, category = ?, owner = ?, card = ?
                   WHERE id = ?""",
                (
                    purchase_date.isoformat(),
                    description,
                    category,
                    int(owner),
                    card,
                    expense_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Lançamento não encontrado: {expense_id}")


def default_database_path() -> Path:
    configured_path = os.environ.get("CONTROLE_FATURA_DB")
    if configured_path:
        return Path(configured_path).expanduser()
    return Path.home() / ".controle-fatura" / "controle.sqlite3"


def _next_month(month: date) -> date:
    if month.month == 12:
        return date(month.year + 1, 1, 1)
    return date(month.year, month.month + 1, 1)
