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