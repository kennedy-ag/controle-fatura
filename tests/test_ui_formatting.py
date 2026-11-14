import unittest

from controle_fatura.ui import (
    _complete_live_money,
    _format_first_invoice_month,
    _format_live_money,
)


class LiveInputFormattingTests(unittest.TestCase):
    def test_integer_amount_is_grouped_with_two_decimals_as_typed(self) -> None:
        value = ""
        cursor = 0
        decimal_mode = False
        for character in "4500":
            value = value[:cursor] + character + value[cursor:]
            cursor += 1
            value, cursor, decimal_mode = _format_live_money(
                value, cursor, decimal_mode
            )

        self.assertEqual(value, "4.500,00")
        self.assertEqual(cursor, len("4.500"))
        self.assertFalse(decimal_mode)

    def test_explicit_decimal_separator_allows_typing_cents(self) -> None:
        value, cursor, decimal_mode = _format_live_money("4.500,,00", 6, False)
        self.assertEqual((value, cursor, decimal_mode), ("4.500,", 6, True))

        for character in "50":
            value = value[:cursor] + character + value[cursor:]
            cursor += 1
            value, cursor, decimal_mode = _format_live_money(
                value, cursor, decimal_mode
            )

        self.assertEqual(value, "4.500,50")
        self.assertEqual(_complete_live_money(value, cursor, decimal_mode)[0], value)

    def test_partial_cents_are_completed_on_focus_out(self) -> None:
        self.assertEqual(_complete_live_money("12,5", 4, True)[0], "12,50")
        self.assertEqual(_complete_live_money("12,", 3, True)[0], "12,00")

    def test_first_invoice_month_adds_slash_after_month(self) -> None:
        value = ""
        cursor = 0
        for character in "112026":
            value = value[:cursor] + character + value[cursor:]
            cursor += 1
            value, cursor = _format_first_invoice_month(value, cursor)

        self.assertEqual(value, "11/2026")
        self.assertEqual(cursor, len(value))


if __name__ == "__main__":
    unittest.main()