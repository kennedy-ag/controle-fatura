import customtkinter as ctk

from .repository import ExpenseRepository, default_database_path
from .service import ExpenseService
from .ui import FaturaApp


def main() -> None:
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    repository = ExpenseRepository(default_database_path())
    app = FaturaApp(ExpenseService(repository))
    app.mainloop()


if __name__ == "__main__":
    main()
