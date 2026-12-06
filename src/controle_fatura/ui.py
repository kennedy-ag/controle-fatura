from datetime import date, datetime
from decimal import Decimal
from tkinter import Canvas, messagebox, ttk

import customtkinter as ctk
from tkcalendar import Calendar

from .domain import ExpenseSummary
from .service import ExpenseService, format_money

_MONTHS = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)
_BACKGROUND = "#F1F5FA"
_SURFACE = "#FFFFFF"
_INK = "#172B4D"
_MUTED = "#61738A"
_BLUE = "#3678C8"
_BLUE_HOVER = "#2B67B2"
_LINE = "#D7E1EC"
_CARD_OPTIONS = ("Infinite", "Platinum", "Amazon", "Adicional")
_CATEGORY_OPTIONS = ("Compras", "Viagens", "Operacional", "Casa", "Outros")


def _group_money_digits(digits: str) -> str:
    if not digits:
        return ""
    first_group_length = len(digits) % 3 or 3
    groups = [digits[:first_group_length]]
    groups.extend(
        digits[index:index + 3]
        for index in range(first_group_length, len(digits), 3)
    )
    return ".".join(groups)


def _format_live_money(
    value: str, cursor: int, decimal_mode: bool
) -> tuple[str, int, bool]:
    if not value:
        return "", 0, False

    cursor = max(0, min(cursor, len(value)))
    if not decimal_mode:
        for marker in (",,", ".,"):
            marker_index = value.find(marker)
            if marker_index >= 0:
                integer_digits = "".join(
                    character for character in value[:marker_index]
                    if character.isdigit()
                )
                grouped_integer = _group_money_digits(integer_digits)
                digits_before_cursor = sum(
                    character.isdigit()
                    for character in value[:min(cursor, marker_index)]
                )
                grouped_prefix = _group_money_digits(
                    integer_digits[:digits_before_cursor]
                )
                return f"{grouped_integer},", len(grouped_prefix) + 1, True

    separator_positions = [
        index for index, character in enumerate(value) if character in ",."
    ]
    separator_index = separator_positions[-1] if separator_positions else -1

    if not decimal_mode and separator_index >= 0 and cursor > separator_index:
        separator = value[separator_index]
        fractional_digits = "".join(
            character for character in value[separator_index + 1:]
            if character.isdigit()
        )
        has_grouping_before_separator = any(
            character == "." for character in value[:separator_index]
        )
        is_decimal_separator = (
            separator == ","
            or not has_grouping_before_separator
            or len(fractional_digits) <= 2
        )
        decimal_mode = is_decimal_separator

    if decimal_mode and separator_index >= 0:
        integer_digits = "".join(
            character for character in value[:separator_index]
            if character.isdigit()
        )
        fractional_digits = "".join(
            character for character in value[separator_index + 1:]
            if character.isdigit()
        )[:2]
        grouped_integer = _group_money_digits(integer_digits)
        grouped_prefix = _group_money_digits(
            integer_digits[:sum(
                character.isdigit() for character in value[:min(cursor, separator_index)]
            )]
        )
        if cursor <= separator_index:
            new_cursor = len(grouped_prefix)
        else:
            fractional_before_cursor = sum(
                character.isdigit()
                for character in value[separator_index + 1:min(cursor, len(value))]
            )
            new_cursor = len(grouped_integer) + 1 + min(
                fractional_before_cursor, len(fractional_digits)
            )
        return f"{grouped_integer},{fractional_digits}", new_cursor, True

    integer_end = separator_index if separator_index >= 0 else len(value)
    integer_digits = "".join(
        character for character in value[:integer_end] if character.isdigit()
    )
    digits_before_cursor = sum(
        character.isdigit() for character in value[:min(cursor, integer_end)]
    )
    grouped_integer = _group_money_digits(integer_digits)
    grouped_prefix = _group_money_digits(integer_digits[:digits_before_cursor])
    return f"{grouped_integer},00" if grouped_integer else "", len(grouped_prefix), False


def _complete_live_money(value: str, cursor: int, decimal_mode: bool) -> tuple[str, int, bool]:
    formatted, _cursor, decimal_mode = _format_live_money(value, cursor, decimal_mode)
    if decimal_mode and "," in formatted:
        integer_part, fractional_part = formatted.rsplit(",", 1)
        formatted = f"{integer_part},{(fractional_part + '00')[:2]}"
    return formatted, len(formatted), decimal_mode


def _format_first_invoice_month(value: str, cursor: int) -> tuple[str, int]:
    cursor = max(0, min(cursor, len(value)))
    digits = "".join(character for character in value if character.isdigit())[:6]
    digits_before_cursor = min(
        sum(character.isdigit() for character in value[:cursor]), len(digits)
    )
    if len(digits) <= 2:
        return digits, digits_before_cursor

    formatted = f"{digits[:2]}/{digits[2:]}"
    formatted_cursor = digits_before_cursor + (1 if digits_before_cursor > 2 else 0)
    return formatted, formatted_cursor


class FaturaApp(ctk.CTk):
    def __init__(self, service: ExpenseService) -> None:
        super().__init__()
        self.service = service
        self.sort_directions: dict[str, bool] = {}
        self.visible_expenses: dict[str, ExpenseSummary] = {}
        self.title("Controle de Faturas")
        self.geometry("1150x700")
        self.minsize(860, 560)
        self.configure(fg_color=_BACKGROUND)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self._build_interface()
        self.refresh()

    def _build_interface(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=30, pady=(24, 16))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Controle de Faturas",
            text_color=_INK,
            font=("Aptos Display", 28, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Visualização e gerenciamento das compras e parcelas.",
            text_color=_MUTED,
            font=("Aptos", 13),
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        ctk.CTkButton(
            header,
            text="Nova compra",
            command=self.open_add_expense,
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
            height=40,
            font=("Aptos", 14, "bold"),
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))

        metrics = ctk.CTkFrame(self, fg_color="transparent")
        metrics.grid(row=1, column=0, sticky="ew", padx=30, pady=(0, 18))
        for column in range(5):
            metrics.grid_columnconfigure(column, weight=1, uniform="metric")
        self.open_balance_value = self._metric(metrics, 0, "EM ABERTO")
        self.current_invoice_value = self._metric(metrics, 1, "FATURA DO MÊS")
        self.expense_count_value = self._metric(metrics, 2, "COMPRAS ATIVAS")
        self.total_payable_value = self._metric(metrics, 3, "TOTAL A PAGAR")
        self.selected_installments_value = self._metric(
            metrics, 4, "SOMA DAS PARCELAS"
        )

        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=2, column=0, sticky="ew", padx=30, pady=(0, 10))
        toolbar.grid_columnconfigure(0, weight=1)
        self.search_entry = ctk.CTkEntry(
            toolbar,
            placeholder_text="Buscar por compra, categoria ou cartão",
            height=36,
            border_color=_LINE,
            fg_color=_SURFACE,
            text_color=_INK,
        )
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.search_entry.bind("<KeyRelease>", lambda _event: self.refresh_table())
        self.owner_filter_value = ctk.StringVar(value="Todas")
        self.owner_filter = ctk.CTkFrame(
            toolbar,
            fg_color="transparent",
            corner_radius=6,
            border_width=1,
            border_color=_LINE,
        )
        self.owner_filter.grid(row=0, column=1, padx=(0, 16))
        self.owner_filter_buttons: dict[str, ctk.CTkButton] = {}
        for filter_value in ("Todas", "Minhas", "Outras"):
            selected = filter_value == self.owner_filter_value.get()
            button = ctk.CTkButton(
                self.owner_filter,
                text=filter_value,
                width=58,
                height=32,
                corner_radius=4,
                border_width=0,
                fg_color=_BLUE if selected else "transparent",
                hover_color=_BLUE_HOVER if selected else "#E5EDF7",
                text_color="white" if selected else _MUTED,
                command=lambda value=filter_value: self.set_owner_filter(value),
            )
            button.pack(side="left", padx=2, pady=2)
            self.owner_filter_buttons[filter_value] = button
        ctk.CTkButton(
            toolbar,
            text="Faturas",
            command=self.open_invoice_summary,
            fg_color="transparent",
            hover_color="#E5EDF7",
            text_color=_INK,
            border_width=1,
            border_color=_LINE,
            height=36,
        ).grid(row=0, column=2, padx=(0, 8))
        ctk.CTkButton(
            toolbar,
            text="Pagar mês atual",
            command=self.pay_current_invoice,
            fg_color="#E7EFFA",
            hover_color="#D9E5F5",
            text_color=_BLUE,
            height=36,
        ).grid(row=0, column=3, padx=(0, 8))
        ctk.CTkButton(
            toolbar,
            text="Editar",
            command=self.edit_selected_expense,
            fg_color="transparent",
            hover_color="#E5EDF7",
            text_color=_INK,
            border_width=1,
            border_color=_LINE,
            height=36,
        ).grid(row=0, column=4, padx=(0, 8))
        ctk.CTkButton(
            toolbar,
            text="Excluir",
            command=self.delete_selected,
            fg_color="transparent",
            hover_color="#F7E5E2",
            text_color="#A13E32",
            border_width=1,
            border_color="#E8C9C4",
            height=36,
        ).grid(row=0, column=5)

        table_frame = ctk.CTkFrame(
            self,
            fg_color=_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=_LINE,
        )
        table_frame.grid(row=3, column=0, sticky="nsew", padx=30, pady=(0, 14))
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)
        self._configure_table_style()
        columns = (
            "id", "date", "description", "remaining", "installments",
            "installment_amount", "owner", "card", "category", "remaining_months",
        )
        self.table = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="extended",
            style="Expenses.Treeview",
        )
        headings = {
            "id": ("ID", 55, "center"),
            "date": ("Data", 110, "center"),
            "description": ("Nome", 130, "w"),
            "remaining": ("A pagar", 100, "center"),
            "installments": ("Vezes", 75, "center"),
            "installment_amount": ("Parcela", 95, "center"),
            "owner": ("É meu?", 70, "center"),
            "card": ("Cartão", 105, "center"),
            "category": ("Categoria", 110, "center"),
            "remaining_months": ("Meses", 100, "w"),
        }
        self.sort_labels = {column: values[0] for column, values in headings.items()}
        self.column_base_widths = {
            column: width for column, (_label, width, _anchor) in headings.items()
        }
        for column, (label, width, anchor) in headings.items():
            self.table.heading(
                column,
                text=label,
                command=lambda selected=column: self.sort_table(selected),
            )
            self.table.column(
                column,
                width=width,
                minwidth=55,
                anchor=anchor,
                stretch=False,
            )
        self.table.tag_configure("not_mine", foreground="#955329")
        self.table.tag_configure("alternate", background="#EEF3F9")
        self.table.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.table.yview,
        )
        self.table.configure(yscrollcommand=self._on_table_scroll)
        self.table.bind(
            "<<TreeviewSelect>>",
            lambda _event: self._update_selected_installments_total(),
        )
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 10), pady=10)
        self.scrollbar.grid_remove()
        self.table.bind("<Configure>", self._resize_table_columns)
        self.after_idle(self._resize_table_columns)

        footer = ctk.CTkLabel(
            self,
            text="Os dados ficam armazenados localmente neste computador.",
            text_color=_MUTED,
            font=("Aptos", 11),
        )
        footer.grid(row=4, column=0, sticky="w", padx=30, pady=(0, 12))

    def _metric(self, parent: ctk.CTkFrame, column: int, title: str) -> ctk.CTkLabel:
        panel = ctk.CTkFrame(
            parent,
            fg_color=_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=_LINE,
            height=120,
        )
        panel.grid(
            row=0,
            column=column,
            sticky="ew",
            padx=(0 if column == 0 else 4, 4 if column < 4 else 0),
        )
        panel.grid_propagate(False)
        ctk.CTkLabel(
            panel,
            text=title,
            text_color=_MUTED,
            font=("Aptos", 11, "bold"),
        ).pack(anchor="w", padx=16, pady=(13, 1))
        value = ctk.CTkLabel(
            panel,
            text="0,00",
            text_color=_INK,
            font=("Aptos Display", 17, "bold"),
        )
        value.pack(anchor="w", padx=16, pady=(0, 10))
        return value

    @staticmethod
    def _configure_table_style() -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Expenses.Treeview",
            background=_SURFACE,
            fieldbackground=_SURFACE,
            foreground=_INK,
            rowheight=36,
            borderwidth=0,
            relief="flat",
            font=("Aptos", 11),
        )
        style.layout(
            "Expenses.Treeview",
            [
                (
                    "Treeview.padding",
                    {
                        "sticky": "nswe",
                        "children": [("Treeview.treearea", {"sticky": "nswe"})],
                    },
                )
            ],
        )
        style.configure(
            "Expenses.Treeview.Heading",
            background="#E8EFF8",
            foreground=_INK,
            relief="flat",
            borderwidth=0,
            padding=(4, 5),
            font=("Aptos", 10, "bold"),
        )
        style.map(
            "Expenses.Treeview",
            background=[("selected", "#DDE9F8")],
            foreground=[("selected", _INK)],
        )
        style.map("Expenses.Treeview.Heading", background=[("active", "#DAE6F4")])

    def _on_table_scroll(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            self.scrollbar.grid_remove()
        else:
            self.scrollbar.grid()

    def _resize_table_columns(self, _event: object = None) -> None:
        available_width = self.table.winfo_width() - 2
        if available_width <= 0:
            return

        total_base_width = sum(self.column_base_widths.values())
        remaining_width = available_width
        columns = tuple(self.table["columns"])
        for index, column in enumerate(columns):
            if index == len(columns) - 1:
                width = remaining_width
            else:
                proportional_width = round(
                    available_width * self.column_base_widths[column] / total_base_width
                )
                width = max(int(self.table.column(column, "minwidth")), proportional_width)
            self.table.column(column, width=width)
            remaining_width -= width

    def set_owner_filter(self, value: str) -> None:
        self.owner_filter_value.set(value)
        for filter_value, button in self.owner_filter_buttons.items():
            selected = filter_value == value
            button.configure(
                fg_color=_BLUE if selected else "transparent",
                hover_color=_BLUE_HOVER if selected else "#E5EDF7",
                text_color="white" if selected else _MUTED,
            )
        self.refresh_table()

    def sort_table(self, column: str) -> None:
        descending = self.sort_directions.get(column, False)
        self.sort_directions[column] = not descending
        items = list(self.table.get_children(""))

        def sort_key(item: str) -> object:
            value = self.table.set(item, column)
            if column == "date":
                return datetime.strptime(value, "%d/%m/%Y").date()
            if column in ("remaining", "installment_amount"):
                normalized = value.replace("R$", "").replace(".", "").replace(",", ".").strip()
                return Decimal(normalized)
            if column == "installments":
                return int(value.split("/", 1)[0])
            if column == "id":
                return int(value)
            return value.casefold()

        items.sort(key=sort_key, reverse=descending)
        for index, item in enumerate(items):
            self.table.move(item, "", index)
        direction = " ↓" if descending else " ↑"
        for name, label in self.sort_labels.items():
            heading = label + direction if name == column else label
            self.table.heading(name, text=heading)

    def refresh(self) -> None:
        current_month = date.today().replace(day=1)
        self.open_balance_value.configure(text=format_money(self.service.get_open_balance()))
        self.current_invoice_value.configure(
            text=format_money(self.service.get_invoice_total(current_month))
        )
        self.refresh_table()

    def refresh_table(self) -> None:
        for item in self.table.get_children():
            self.table.delete(item)
        self.visible_expenses.clear()
        search = self.search_entry.get().strip().casefold()
        owner_filter = self.owner_filter_value.get()
        total_payable = Decimal("0.00")
        for expense in self.service.list_expenses():
            if owner_filter == "Minhas" and not expense.owner:
                continue
            if owner_filter == "Outras" and expense.owner:
                continue
            if search and not any(
                search in value.casefold()
                for value in (expense.description, expense.category, expense.card)
            ):
                continue
            item_id = str(expense.expense_id)
            self.visible_expenses[item_id] = expense
            total_payable += expense.remaining
            row_tags = []
            if len(self.table.get_children()) % 2:
                row_tags.append("alternate")
            if not expense.owner:
                row_tags.append("not_mine")
            self.table.insert(
                "",
                "end",
                iid=item_id,
                values=(
                    expense.expense_id,
                    expense.purchase_date.strftime("%d/%m/%Y"),
                    expense.description,
                    format_money(expense.remaining),
                    f"{expense.remaining_installments}/{expense.installment_count}",
                    format_money(expense.installment_amount),
                    "Sim" if expense.owner else "Não",
                    expense.card,
                    expense.category,
                    expense.remaining_months,
                ),
                tags=tuple(row_tags),
            )
        self.expense_count_value.configure(text=str(len(self.visible_expenses)))
        self.total_payable_value.configure(text=format_money(total_payable))
        self._update_selected_installments_total()

    def _update_selected_installments_total(self) -> None:
        selected_total = sum(
            (
                self.visible_expenses[item_id].installment_amount
                for item_id in self.table.selection()
                if item_id in self.visible_expenses
            ),
            Decimal("0.00"),
        )
        self.selected_installments_value.configure(text=format_money(selected_total))

    def open_add_expense(self) -> None:
        self._open_expense_dialog()

    def edit_selected_expense(self) -> None:
        selected_ids = self.table.selection()
        if len(selected_ids) != 1:
            messagebox.showwarning(
                "Editar compra",
                "Selecione uma única compra na tabela para editar.",
                parent=self,
            )
            return
        expense = self.visible_expenses.get(selected_ids[0])
        if expense is None:
            messagebox.showerror(
                "Não foi possível editar",
                "O lançamento selecionado não está mais disponível.",
                parent=self,
            )
            return
        self._open_expense_dialog(expense)

    def _open_expense_dialog(self, expense: ExpenseSummary | None = None) -> None:
        is_editing = expense is not None
        dialog = ctk.CTkToplevel(self)
        dialog.title("Editar compra" if is_editing else "Nova compra")
        dialog.geometry("520x500" if is_editing else "520x680")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color=_BACKGROUND)
        dialog.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            dialog,
            text="Editar compra" if is_editing else "Adicionar compra",
            text_color=_INK,
            font=("Aptos Display", 23, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=28, pady=(24, 2))
        ctk.CTkLabel(
            dialog,
            text=(
                "Atualize os dados cadastrais da compra"
                if is_editing
                else "Informe os dados para adicionar uma nova compra"
            ),
            text_color=_MUTED,
            font=("Aptos", 12),
        ).grid(row=1, column=0, sticky="w", padx=28, pady=(0, 15))

        fields: dict[str, ctk.CTkEntry | ctk.CTkComboBox] = {}
        purchase_date_value = ctk.StringVar(
            value=(
                expense.purchase_date.strftime("%d/%m/%Y")
                if expense is not None
                else date.today().strftime("%d/%m/%Y")
            )
        )
        field_specs = [("description", "Descrição", "Passagens de avião")]
        if not is_editing:
            field_specs.extend(
                (
                    ("total", "Valor total", "1.234,56"),
                    ("count", "Quantidade de parcelas", "2"),
                )
            )
        field_specs.extend(
            (
                ("card_category", "", None),
                ("purchase_date", "Data da compra", None),
            )
        )
        if not is_editing:
            field_specs.append(("first_month", "Primeira parcela", "MM/AAAA"))
        for field_index, (key, label, placeholder) in enumerate(field_specs):
            label_row = 2 + field_index * 2
            input_row = label_row + 1
            if key == "card_category":
                card_fields = ctk.CTkFrame(dialog, fg_color="transparent")
                card_fields.grid(
                    row=label_row,
                    column=0,
                    sticky="ew",
                    padx=28,
                    pady=(8, 3),
                )
                card_fields.grid_columnconfigure(0, weight=1, uniform="card_category")
                card_fields.grid_columnconfigure(1, weight=1, uniform="card_category")
                for column, (field_key, field_label, options) in enumerate(
                    (
                        ("card", "Cartão utilizado", _CARD_OPTIONS),
                        ("category", "Categoria", _CATEGORY_OPTIONS),
                    )
                ):
                    if field_key == "card":
                        initial_value = expense.card if expense is not None else "Infinite"
                    else:
                        initial_value = (
                            expense.category if expense is not None else "Operacional"
                        )
                    if initial_value not in options:
                        options = (*options, initial_value)
                    ctk.CTkLabel(
                        card_fields,
                        text=field_label,
                        text_color=_INK,
                        font=("Aptos", 12, "bold"),
                    ).grid(row=0, column=column, sticky="w")
                    entry = ctk.CTkComboBox(
                        card_fields,
                        values=list(options),
                        state="readonly",
                        height=40,
                        border_color=_LINE,
                        fg_color=_SURFACE,
                        text_color=_INK,
                        button_color=_BLUE,
                        button_hover_color=_BLUE_HOVER,
                        dropdown_fg_color=_SURFACE,
                        dropdown_hover_color="#E5EDF7",
                        dropdown_text_color=_INK,
                        font=("Aptos", 12),
                        dropdown_font=("Aptos", 12),
                    )
                    entry.grid(
                        row=1,
                        column=column,
                        sticky="ew",
                        padx=(0, 6) if column == 0 else (6, 0),
                    )
                    entry.set(initial_value)
                    fields[field_key] = entry
                continue

            ctk.CTkLabel(
                dialog,
                text=label,
                text_color=_INK,
                font=("Aptos", 12, "bold"),
            ).grid(row=label_row, column=0, sticky="w", padx=28, pady=(8, 3))
            if key == "purchase_date":
                date_controls = ctk.CTkFrame(dialog, fg_color="transparent")
                date_controls.grid(row=input_row, column=0, sticky="ew", padx=28)
                date_controls.grid_columnconfigure(0, weight=1)
                ctk.CTkEntry(
                    date_controls,
                    height=40,
                    border_color=_LINE,
                    fg_color=_SURFACE,
                    text_color=_INK,
                    textvariable=purchase_date_value,
                    state="readonly",
                ).grid(row=0, column=0, sticky="ew", padx=(0, 8))

                def open_calendar() -> None:
                    picker = ctk.CTkToplevel(dialog)
                    picker.title("Data da compra")
                    picker.geometry("330x370")
                    picker.resizable(False, False)
                    picker.transient(dialog)
                    picker.configure(fg_color=_BACKGROUND)
                    picker.grid_columnconfigure(0, weight=1)
                    picker.grid_rowconfigure(0, weight=1)
                    calendar = Calendar(
                        picker,
                        locale="pt_BR",
                        date_pattern="dd/MM/yyyy",
                        selectmode="day",
                        background=_SURFACE,
                        foreground=_INK,
                        selectbackground=_BLUE,
                        selectforeground="#FFFFFF",
                        normalbackground=_SURFACE,
                        normalforeground=_INK,
                        weekendbackground=_SURFACE,
                        weekendforeground=_MUTED,
                        headersbackground="#E8EFF8",
                        headersforeground=_INK,
                        bordercolor=_LINE,
                        othermonthbackground=_BACKGROUND,
                        othermonthforeground=_MUTED,
                        showothermonthdays=False,
                    )
                    calendar.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
                    calendar.selection_set(
                        datetime.strptime(purchase_date_value.get(), "%d/%m/%Y").date()
                    )
                    picker_actions = ctk.CTkFrame(picker, fg_color="transparent")
                    picker_actions.grid(row=1, column=0, sticky="e", padx=16, pady=(0, 16))

                    def close_picker() -> None:
                        picker.grab_release()
                        picker.destroy()
                        dialog.grab_set()

                    def apply_date() -> None:
                        purchase_date_value.set(calendar.get_date())
                        close_picker()

                    ctk.CTkButton(
                        picker_actions,
                        text="Cancelar",
                        command=close_picker,
                        fg_color="transparent",
                        hover_color="#E5EDF7",
                        text_color=_INK,
                        width=90,
                    ).pack(side="left", padx=(0, 8))
                    ctk.CTkButton(
                        picker_actions,
                        text="Usar data",
                        command=apply_date,
                        fg_color=_BLUE,
                        hover_color=_BLUE_HOVER,
                        width=100,
                    ).pack(side="left")
                    picker.protocol("WM_DELETE_WINDOW", close_picker)
                    picker.grab_set()

                ctk.CTkButton(
                    date_controls,
                    text="Calendário",
                    command=open_calendar,
                    fg_color="transparent",
                    hover_color="#E5EDF7",
                    text_color=_INK,
                    border_width=1,
                    border_color=_LINE,
                    width=110,
                    height=40,
                ).grid(row=0, column=1)
            else:
                entry = ctk.CTkEntry(
                    dialog,
                    height=40,
                    border_color=_LINE,
                    fg_color=_SURFACE,
                    text_color=_INK,
                    placeholder_text=placeholder,
                )
                entry.grid(row=input_row, column=0, sticky="ew", padx=28)
                fields[key] = entry
                if key == "description" and expense is not None:
                    entry.insert(0, expense.description)
                if key == "total":
                    decimal_mode = False

                    def format_amount_entry(event, target=entry) -> None:
                        nonlocal decimal_mode
                        if event is not None:
                            is_paste = event.keysym.lower() == "v" and event.state & 0x4
                            is_edit_key = (
                                (event.char and (event.char.isdigit() or event.char in ",."))
                                or event.keysym in {"BackSpace", "Delete", "KP_Decimal"}
                                or is_paste
                            )
                            if not is_edit_key:
                                return
                        value = target.get()
                        formatted, cursor, decimal_mode = _format_live_money(
                            value, target.index("insert"), decimal_mode
                        )
                        if formatted != value:
                            target.delete(0, "end")
                            target.insert(0, formatted)
                        target.icursor(cursor)

                    def complete_amount_entry(_event, target=entry) -> None:
                        nonlocal decimal_mode
                        formatted, cursor, decimal_mode = _complete_live_money(
                            target.get(), target.index("insert"), decimal_mode
                        )
                        if formatted != target.get():
                            target.delete(0, "end")
                            target.insert(0, formatted)
                        target.icursor(cursor)

                    entry.bind("<KeyRelease>", format_amount_entry)
                    entry.bind(
                        "<<Paste>>",
                        lambda _event, target=entry: target.after_idle(
                            format_amount_entry, None, target
                        ),
                    )
                    entry.bind("<FocusOut>", complete_amount_entry)
                elif key == "first_month":
                    def format_month_entry(event, target=entry) -> None:
                        if event is not None:
                            is_paste = event.keysym.lower() == "v" and event.state & 0x4
                            is_edit_key = (
                                (event.char and (event.char.isdigit() or event.char == "/"))
                                or event.keysym in {"BackSpace", "Delete"}
                                or is_paste
                            )
                            if not is_edit_key:
                                return
                        value = target.get()
                        formatted, cursor = _format_first_invoice_month(
                            value, target.index("insert")
                        )
                        if formatted != value:
                            target.delete(0, "end")
                            target.insert(0, formatted)
                        target.icursor(cursor)

                    entry.bind("<KeyRelease>", format_month_entry)
                    entry.bind(
                        "<<Paste>>",
                        lambda _event, target=entry: target.after_idle(
                            format_month_entry, None, target
                        ),
                    )

        owner = ctk.BooleanVar(value=expense.owner if expense is not None else True)
        ctk.CTkCheckBox(
            dialog,
            text="Esta compra é minha",
            variable=owner,
            text_color=_INK,
            checkbox_width=20,
            checkbox_height=20,
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
        ).grid(
            row=2 + len(field_specs) * 2,
            column=0,
            sticky="w",
            padx=28,
            pady=(16, 12),
        )

        actions = ctk.CTkFrame(dialog, fg_color="transparent")
        actions.grid(
            row=3 + len(field_specs) * 2,
            column=0,
            sticky="e",
            padx=28,
            pady=(4, 24),
        )
        ctk.CTkButton(
            actions,
            text="Cancelar",
            command=dialog.destroy,
            fg_color="transparent",
            hover_color="#E5EDF7",
            text_color=_INK,
            width=100,
        ).pack(side="left", padx=(0, 8))

        def save_expense() -> None:
            try:
                if expense is None:
                    self.service.add_expense(
                        fields["description"].get(),
                        fields["total"].get(),
                        fields["count"].get(),
                        owner.get(),
                        fields["card"].get(),
                        purchase_date_value.get(),
                        fields["first_month"].get(),
                        fields["category"].get(),
                    )
                else:
                    self.service.update_expense(
                        expense.expense_id,
                        fields["description"].get(),
                        owner.get(),
                        fields["card"].get(),
                        purchase_date_value.get(),
                        fields["category"].get(),
                    )
            except (ValueError, OSError) as error:
                messagebox.showerror("Não foi possível salvar", str(error), parent=dialog)
                return
            self.refresh()
            dialog.destroy()

        ctk.CTkButton(
            actions,
            text="Salvar alterações" if is_editing else "Salvar",
            command=save_expense,
            fg_color=_BLUE,
            hover_color=_BLUE_HOVER,
            width=150 if is_editing else 130,
        ).pack(side="left")

    def open_invoice_summary(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Previsão de faturas")
        dialog.geometry("420x480")
        dialog.minsize(420, 360)
        dialog.transient(self)
        dialog.configure(fg_color=_BACKGROUND)
        dialog.grid_columnconfigure(0, weight=1)
        dialog.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(
            dialog,
            text="Previsão mensal",
            text_color=_INK,
            font=("Aptos Display", 23, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=24, pady=(22, 3))
        ctk.CTkLabel(
            dialog,
            text="Parcelas pendentes agrupadas por mês de vencimento.",
            text_color=_MUTED,
            font=("Aptos", 12),
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 16))
        rows = ctk.CTkFrame(
            dialog,
            fg_color=_SURFACE,
            corner_radius=8,
            border_width=1,
            border_color=_LINE,
        )
        rows.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 16))
        rows.grid_columnconfigure(0, weight=1)
        rows.grid_rowconfigure(0, weight=1)
        canvas = Canvas(rows, background=_SURFACE, borderwidth=0, highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        invoice_scrollbar = ttk.Scrollbar(rows, orient="vertical", command=canvas.yview)
        invoice_scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        invoice_scrollbar.grid_remove()
        invoice_rows = ctk.CTkFrame(canvas, fg_color=_SURFACE)
        invoice_rows.grid_columnconfigure(0, weight=1)
        invoice_window = canvas.create_window((0, 0), window=invoice_rows, anchor="nw")

        def update_invoice_scrollbar(first: str, last: str) -> None:
            invoice_scrollbar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                invoice_scrollbar.grid_remove()
            else:
                invoice_scrollbar.grid()

        def scroll_invoice_list(event) -> str:
            button_number = getattr(event, "num", None)
            if button_number == 4:
                scroll_units = -1
            elif button_number == 5:
                scroll_units = 1
            else:
                delta = getattr(event, "delta", 0)
                scroll_units = int(-delta / 120)
                if scroll_units == 0 and delta:
                    scroll_units = -1 if delta > 0 else 1
            if scroll_units:
                canvas.yview_scroll(scroll_units, "units")
            return "break"

        def enable_invoice_mousewheel(widget) -> None:
            widget.bind("<MouseWheel>", scroll_invoice_list, add="+")
            widget.bind("<Button-4>", scroll_invoice_list, add="+")
            widget.bind("<Button-5>", scroll_invoice_list, add="+")

        for scroll_target in (canvas, invoice_rows, rows):
            enable_invoice_mousewheel(scroll_target)

        canvas.configure(yscrollcommand=update_invoice_scrollbar)
        invoice_rows.bind(
            "<Configure>",
            lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(invoice_window, width=event.width),
        )
        summary = self.service.list_invoice_summary()
        if not summary:
            ctk.CTkLabel(
                invoice_rows,
                text="Nenhuma parcela pendente.",
                text_color=_MUTED,
                font=("Aptos", 13),
            ).grid(row=0, column=0, sticky="w", padx=16, pady=12)
        for index, invoice in enumerate(summary):
            month_name = _MONTHS[invoice.month.month - 1].capitalize()
            row_background = "#F3F7FC" if index % 2 else _SURFACE
            invoice_row = ctk.CTkFrame(
                invoice_rows,
                fg_color=row_background,
                corner_radius=4,
            )
            invoice_row.grid(
                row=index,
                column=0,
                sticky="ew",
                padx=8,
                pady=2,
            )
            invoice_row.grid_columnconfigure(1, weight=1)
            month_label = ctk.CTkLabel(
                invoice_row,
                text=f"{month_name} {invoice.month.year}",
                text_color=_INK,
                font=("Aptos", 13),
            )
            month_label.grid(row=0, column=0, sticky="w", padx=(12, 0), pady=8)
            amount_label = ctk.CTkLabel(
                invoice_row,
                text=format_money(invoice.amount),
                text_color=_BLUE,
                font=("Aptos", 13, "bold"),
            )
            amount_label.grid(row=0, column=1, sticky="e", padx=(16, 12), pady=8)
            separator = ctk.CTkFrame(invoice_row, fg_color=_LINE, height=1)
            separator.grid(row=1, column=0, columnspan=2, sticky="ew")
            for scroll_target in (
                invoice_row,
                month_label,
                amount_label,
                separator,
            ):
                enable_invoice_mousewheel(scroll_target)

    def pay_current_invoice(self) -> None:
        current_month = date.today().replace(day=1)
        amount = self.service.get_invoice_total(current_month)
        if amount <= Decimal("0.00"):
            messagebox.showinfo(
                "Fatura do mês",
                "Não há parcelas pendentes para pagar neste mês.",
                parent=self,
            )
            return
        month_name = _MONTHS[current_month.month - 1]
        if not messagebox.askyesno(
            "Confirmar pagamento",
            f"Marcar a fatura de {month_name} como paga?\n\nTotal: {format_money(amount)}",
            parent=self,
        ):
            return
        paid_count = self.service.pay_invoice(current_month)
        self.refresh()
        messagebox.showinfo(
            "Pagamento registrado",
            f"{paid_count} parcela(s) foram marcadas como pagas.",
            parent=self,
        )

    def delete_selected(self) -> None:
        selected_ids = [int(item) for item in self.table.selection()]
        if not selected_ids:
            messagebox.showinfo("Excluir compras", "Selecione uma ou mais compras na tabela.", parent=self)
            return
        if not messagebox.askyesno(
            "Confirmar exclusão",
            f"Excluir {len(selected_ids)} compra(s) selecionada(s)?",
            parent=self,
        ):
            return
        try:
            self.service.delete_expenses(selected_ids)
        except ValueError as error:
            messagebox.showerror("Não foi possível excluir", str(error), parent=self)
            return
        self.refresh()
