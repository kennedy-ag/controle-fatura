from datetime import date
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from controle_fatura.domain import ExpenseSummary
from controle_fatura.ui import FaturaApp


class ExpenseTableTests(unittest.TestCase):
    def test_active_count_tracks_visible_expenses(self) -> None:
        expenses = [
            ExpenseSummary(
                expense_id=1,
                purchase_date=date(2026, 11, 1),
                description="Minha compra",
                category="Operacional",
                total=Decimal("10.00"),
                remaining=Decimal("10.00"),
                installment_amount=Decimal("10.00"),
                installment_count=1,
                remaining_installments=1,
                remaining_months="N",
                owner=True,
                card="Visa",
            ),
            ExpenseSummary(
                expense_id=2,
                purchase_date=date(2026, 11, 2),
                description="Outra compra",
                category="Pessoal",
                total=Decimal("20.00"),
                remaining=Decimal("20.00"),
                installment_amount=Decimal("20.00"),
                installment_count=1,
                remaining_installments=1,
                remaining_months="N",
                owner=False,
                card="Mastercard",
            ),
        ]
        app = SimpleNamespace(
            table=Mock(),
            visible_expenses={},
            search_entry=Mock(),
            owner_filter_value=Mock(),
            service=Mock(),
            total_payable_value=Mock(),
            expense_count_value=Mock(),
            _update_selected_installments_total=Mock(),
        )
        app.table.get_children.return_value = []
        app.table.selection.return_value = []
        app.search_entry.get.return_value = ""
        app.owner_filter_value.get.return_value = "Minhas"
        app.service.list_expenses.return_value = expenses

        FaturaApp.refresh_table(app)

        app.expense_count_value.configure.assert_called_once_with(text="1")
        self.assertEqual(list(app.visible_expenses), ["1"])
        inserted_values = app.table.insert.call_args.kwargs["values"]
        self.assertEqual(inserted_values[7:9], ("Visa", "Operacional"))

    def test_edit_button_opens_the_selected_expense(self) -> None:
        expense = object()
        app = SimpleNamespace(
            table=Mock(),
            visible_expenses={"42": expense},
            _open_expense_dialog=Mock(),
        )
        app.table.selection.return_value = ("42",)

        FaturaApp.edit_selected_expense(app)

        app._open_expense_dialog.assert_called_once_with(expense)


if __name__ == "__main__":
    unittest.main()
