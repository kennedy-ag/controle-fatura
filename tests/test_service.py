import sqlite3
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from controle_fatura.repository import ExpenseRepository
from controle_fatura.service import ExpenseService, format_money


class ExpenseServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        repository = ExpenseRepository(Path(self.temporary_directory.name) / "test.sqlite3")
        self.service = ExpenseService(repository)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_installments_preserve_total_cents(self) -> None:
        self.service.add_expense(
            "Compra parcelada", "10,00", 3, True, "Visa",
            "13/11/2026", "11/2026",
        )

        installments = [
            self.service.list_invoice_lines(month)[0].amount
            for month in (date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1))
        ]

        self.assertEqual(installments, [Decimal("3.34"), Decimal("3.33"), Decimal("3.33")])
        self.assertEqual(sum(installments), Decimal("10.00"))
        expense = self.service.list_expenses()[0]
        self.assertEqual(expense.installment_amount, Decimal("3.34"))
        self.service.pay_invoice(date(2026, 11, 1))
        self.assertEqual(self.service.list_expenses()[0].installment_amount, Decimal("3.33"))

    def test_expense_category_defaults_and_can_be_changed(self) -> None:
        self.service.add_expense(
            "Compra operacional", "10,00", 1, True, "Visa",
            "13/11/2026", "11/2026",
        )
        self.service.add_expense(
            "Compra pessoal", "20,00", 1, True, "Mastercard",
            "13/11/2026", "11/2026", "Pessoal",
        )

        expenses = {expense.description: expense for expense in self.service.list_expenses()}
        self.assertEqual(expenses["Compra operacional"].category, "Operacional")
        self.assertEqual(expenses["Compra pessoal"].category, "Pessoal")

    def test_existing_database_gets_operational_category(self) -> None:
        database_path = Path(self.temporary_directory.name) / "legacy.sqlite3"
        connection = sqlite3.connect(database_path)
        try:
            connection.executescript(
                """
                CREATE TABLE expense (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    purchase_date TEXT NOT NULL,
                    description TEXT NOT NULL,
                    total_cents INTEGER NOT NULL,
                    owner INTEGER NOT NULL,
                    card TEXT NOT NULL
                );
                CREATE TABLE installment (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    expense_id INTEGER NOT NULL REFERENCES expense(id),
                    sequence INTEGER NOT NULL,
                    due_date TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    paid_at TEXT,
                    UNIQUE (expense_id, sequence)
                );
                INSERT INTO expense
                    (purchase_date, description, total_cents, owner, card)
                    VALUES ('2026-11-13', 'Compra antiga', 1000, 1, 'Visa');
                INSERT INTO installment
                    (expense_id, sequence, due_date, amount_cents)
                    VALUES (1, 1, '2026-11-01', 1000);
                """
            )
        finally:
            connection.close()

        migrated_service = ExpenseService(ExpenseRepository(database_path))

        self.assertEqual(migrated_service.list_expenses()[0].category, "Operacional")

    def test_payment_is_idempotent_and_updates_open_balance(self) -> None:
        self.service.add_expense(
            "Fone", "120,00", 2, True, "Mastercard",
            "13/11/2026", "11/2026",
        )

        self.assertEqual(self.service.pay_invoice(date(2026, 11, 1)), 1)
        self.assertEqual(self.service.pay_invoice(date(2026, 11, 1)), 0)
        expense = self.service.list_expenses()[0]
        self.assertEqual(expense.remaining, Decimal("60.00"))
        self.assertEqual(expense.remaining_installments, 1)
        self.assertEqual(self.service.get_invoice_total(date(2026, 12, 1)), Decimal("60.00"))

    def test_updating_expense_metadata_preserves_installments_and_payments(self) -> None:
        expense_id = self.service.add_expense(
            "Compra original", "120,00", 2, True, "Infinite",
            "13/11/2026", "11/2026", "Operacional",
        )
        self.service.pay_invoice(date(2026, 11, 1))
        months = (date(2026, 11, 1), date(2026, 12, 1))
        installments_before = [
            [
                (line.installment_id, line.amount, line.due_date, line.paid)
                for line in self.service.list_invoice_lines(month)
            ]
            for month in months
        ]

        self.service.update_expense(
            expense_id,
            "Compra atualizada",
            False,
            "Platinum",
            "20/11/2026",
            "Viagens",
        )

        expense = self.service.list_expenses()[0]
        self.assertEqual(
            (
                expense.description,
                expense.category,
                expense.card,
                expense.owner,
                expense.purchase_date,
            ),
            ("Compra atualizada", "Viagens", "Platinum", False, date(2026, 11, 20)),
        )
        installments_after = [
            [
                (line.installment_id, line.amount, line.due_date, line.paid)
                for line in self.service.list_invoice_lines(month)
            ]
            for month in months
        ]
        self.assertEqual(installments_after, installments_before)

    def test_invalid_expense_update_leaves_metadata_unchanged(self) -> None:
        expense_id = self.service.add_expense(
            "Compra original", "120,00", 2, True, "Infinite",
            "13/11/2026", "11/2026",
        )

        with self.assertRaisesRegex(ValueError, "descrição"):
            self.service.update_expense(
                expense_id, " ", False, "Platinum", "20/11/2026", "Viagens"
            )

        expense = self.service.list_expenses()[0]
        self.assertEqual(expense.description, "Compra original")
        self.assertEqual(expense.card, "Infinite")
        self.assertTrue(expense.owner)

    def test_expense_disappears_after_its_last_installment_is_paid(self) -> None:
        self.service.add_expense(
            "Compra à vista", "45,00", 1, True, "Visa",
            "13/11/2026", "11/2026",
        )
        self.assertEqual(len(self.service.list_expenses()), 1)

        self.assertEqual(self.service.pay_invoice(date(2026, 11, 1)), 1)

        self.assertEqual(self.service.list_expenses(), [])

    def test_remaining_months_follow_unpaid_installments(self) -> None:
        self.service.add_expense(
            "Compra de novembro", "50,00", 5, True, "Visa",
            "13/11/2026", "11/2026",
        )

        expense = self.service.list_expenses()[0]
        self.assertEqual(expense.remaining_months, "NDJFM")

        self.service.pay_invoice(date(2026, 11, 1))

        self.assertEqual(self.service.list_expenses()[0].remaining_months, "DJFM")

    def test_invalid_date_does_not_create_expense(self) -> None:
        with self.assertRaisesRegex(ValueError, "data válida"):
            self.service.add_expense(
                "Compra", "25,00", 1, True, "Visa",
                "31/02/2026", "03/2026",
            )
        self.assertEqual(self.service.list_expenses(), [])

    def test_money_format_omits_currency_symbol(self) -> None:
        self.assertEqual(format_money(Decimal("1234.5")), "1.234,50")


if __name__ == "__main__":
    unittest.main()