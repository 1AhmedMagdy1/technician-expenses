"""Dashboard for confirmed technician expenses."""

import streamlit as st

from services import expense_service

st.title("Saved Expenses")

try:
    expenses = expense_service.list_saved()
except expense_service.ExpenseError as error:
    st.error(str(error))
    if st.button("Reload expenses"):
        st.rerun()
else:
    if expenses:
        selection = st.dataframe(
            [
                {
                    "Description": expense.description,
                    "Category": expense.category.replace("_", " ").capitalize(),
                    "Amount": format(expense.amount, "f"),
                    "Currency": expense.currency,
                    "Saved at (UTC)": expense.saved_at.strftime("%Y-%m-%d %H:%M:%S"),
                }
                for expense in expenses
            ],
            hide_index=True,
            key="saved_expenses",
            on_select="rerun",
            selection_mode="single-row",
        )
        if selection.selection.rows:
            selected = expenses[selection.selection.rows[0]]
            st.subheader("Receipt items")
            if selected.receipt_items:
                st.dataframe(
                    [
                        {
                            "Item": item.name,
                            "Quantity": item.quantity,
                            "Unit price": item.unit_price,
                            "Line total": item.line_total,
                        }
                        for item in selected.receipt_items
                    ],
                    hide_index=True,
                )
            else:
                st.info("No receipt items were recorded for this expense.")
        elif any(expense.receipt_items for expense in expenses):
            st.caption("Select an expense to view its receipt items.")
    else:
        st.info("No expenses have been saved yet.")
