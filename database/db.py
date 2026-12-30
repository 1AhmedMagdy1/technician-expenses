"""SQLite storage for confirmed expense batches."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from itertools import chain, groupby
from operator import itemgetter
from pathlib import Path

from pydantic import ValidationError

from database.models import Expense, SavedExpense

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "expenses.sqlite3"


class DatabaseError(Exception):
    """The expense database could not complete an operation."""


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(DB_PATH)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    submission_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    amount TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    PRIMARY KEY (submission_id, sequence)
                )
                """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS receipt_items (
                    submission_id TEXT NOT NULL,
                    expense_sequence INTEGER NOT NULL,
                    item_sequence INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    quantity TEXT,
                    unit_price TEXT,
                    line_total TEXT,
                    PRIMARY KEY (submission_id, expense_sequence, item_sequence),
                    FOREIGN KEY (submission_id, expense_sequence)
                        REFERENCES expenses (submission_id, sequence) ON DELETE CASCADE
                )
                """)
            yield db
    except OSError, sqlite3.Error, ValidationError:
        raise DatabaseError from None


def _read_expenses(db: sqlite3.Connection, submission_id: str | None = None) -> list[SavedExpense]:
    where = "WHERE e.submission_id = ?" if submission_id is not None else ""
    params = (submission_id,) if submission_id is not None else ()
    rows = db.execute(
        f"""
        SELECT e.submission_id, e.sequence, e.amount, e.currency, e.category, e.description, e.saved_at,
               i.name, i.quantity, i.unit_price, i.line_total
        FROM expenses AS e
        LEFT JOIN receipt_items AS i ON i.submission_id = e.submission_id AND i.expense_sequence = e.sequence
        {where}
        ORDER BY e.saved_at DESC, e.submission_id, e.sequence, i.item_sequence
        """,
        params,
    )

    saved = []
    for _, group in groupby(rows, key=itemgetter("submission_id", "sequence")):
        first = next(group)
        data = {
            key: first[key] for key in ("submission_id", "amount", "currency", "category", "description", "saved_at")
        }
        data["receipt_items"] = [
            {key: row[key] for key in ("name", "quantity", "unit_price", "line_total")}
            for row in chain((first,), group)
            if row["name"] is not None
        ]
        saved.append(SavedExpense.model_validate(data))
    return saved


def save_batch(submission_id: str, expenses: Sequence[Expense]) -> list[SavedExpense]:
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        saved = _read_expenses(db, submission_id)
        if saved:
            return saved

        saved_at = datetime.now(UTC)
        db.executemany(
            """
            INSERT INTO expenses (submission_id, sequence, amount, currency, category, description, saved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    submission_id,
                    sequence,
                    format(expense.amount, "f"),
                    expense.currency,
                    expense.category,
                    expense.description,
                    saved_at.isoformat(),
                )
                for sequence, expense in enumerate(expenses)
            ],
        )
        db.executemany(
            """
            INSERT INTO receipt_items (
                submission_id, expense_sequence, item_sequence, name, quantity, unit_price, line_total
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    submission_id,
                    expense_sequence,
                    item_sequence,
                    item.name,
                    item.quantity,
                    item.unit_price,
                    item.line_total,
                )
                for expense_sequence, expense in enumerate(expenses)
                for item_sequence, item in enumerate(expense.receipt_items)
            ],
        )
        return _read_expenses(db, submission_id)


def list_expenses() -> list[SavedExpense]:
    with connection() as db:
        return _read_expenses(db)
