
import streamlit as st
import sqlite3
import pandas as pd
from datetime import date, datetime
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm


# ==========================================
# 1. APP SETTINGS
# ==========================================

st.set_page_config(
    page_title="Friend Money Tracker",
    page_icon="💰",
    layout="wide"
)

st.title("💰 Friend Money Tracker")
st.caption("Give money | Receive money | Monthly PDF | Running balance")


# ==========================================
# 2. DATABASE
# ==========================================

conn = sqlite3.connect(
    "friend_tracker.db",
    check_same_thread=False
)

conn.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_date TEXT NOT NULL,
    transaction_type TEXT NOT NULL,
    amount REAL NOT NULL,
    note TEXT
)
""")

conn.execute("""
CREATE TABLE IF NOT EXISTS monthly_closings (
    month TEXT PRIMARY KEY,
    closed_at TEXT NOT NULL,
    opening_balance REAL NOT NULL,
    total_given REAL NOT NULL,
    total_received REAL NOT NULL,
    closing_balance REAL NOT NULL
)
""")

conn.commit()


# ==========================================
# 3. HELPER FUNCTIONS
# ==========================================

def get_transactions():
    return pd.read_sql_query("""
        SELECT * FROM transactions
        ORDER BY transaction_date ASC, id ASC
    """, conn)


def get_month_transactions(month):
    return pd.read_sql_query("""
        SELECT * FROM transactions
        WHERE substr(transaction_date, 1, 7) = ?
        ORDER BY transaction_date ASC, id ASC
    """, conn, params=(month,))


def get_balance():
    result = conn.execute("""
        SELECT
        COALESCE(SUM(
            CASE WHEN transaction_type='Given'
            THEN amount ELSE -amount END
        ), 0)
        FROM transactions
    """).fetchone()

    return float(result[0])


def get_month_balance(month):
    result = conn.execute("""
        SELECT
        COALESCE(SUM(
            CASE WHEN transaction_type='Given'
            THEN amount ELSE -amount END
        ), 0)
        FROM transactions
        WHERE substr(transaction_date, 1, 7) = ?
    """, (month,)).fetchone()

    return float(result[0])


def get_opening_balance(month):
    first_day = month + "-01"

    result = conn.execute("""
        SELECT
        COALESCE(SUM(
            CASE WHEN transaction_type='Given'
            THEN amount ELSE -amount END
        ), 0)
        FROM transactions
        WHERE transaction_date < ?
    """, (first_day,)).fetchone()

    return float(result[0])


def get_month_totals(month):
    df = get_month_transactions(month)

    if df.empty:
        return 0.0, 0.0

    given = df.loc[
        df["transaction_type"] == "Given", "amount"
    ].sum()

    received = df.loc[
        df["transaction_type"] == "Received", "amount"
    ].sum()

    return float(given), float(received)


def is_month_closed(month):
    result = conn.execute(
        "SELECT month FROM monthly_closings WHERE month=?",
        (month,)
    ).fetchone()

    return result is not None


def money(value):
    return f"₹{value:,.2f}"


# ==========================================
# 4. PDF GENERATION
# ==========================================

def create_monthly_pdf(month):

    df = get_month_transactions(month)

    opening = get_opening_balance(month)
    given, received = get_month_totals(month)
    closing = opening + given - received

    month_name = datetime.strptime(
        month, "%Y-%m"
    ).strftime("%B %Y")

    buffer = BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm
    )

    styles = getSampleStyleSheet()
    elements = []

    elements.append(
        Paragraph("FRIEND MONEY TRACKER", styles["Title"])
    )

    elements.append(
        Paragraph(
            f"Monthly Statement - {month_name}",
            styles["Heading2"]
        )
    )

    elements.append(Spacer(1, 15))

    summary = [
        ["Description", "Amount"],
        ["Opening Balance", money(opening)],
        ["Total Given", money(given)],
        ["Total Received", money(received)],
        ["Closing Pending Balance", money(closing)]
    ]

    summary_table = Table(
        summary,
        colWidths=[95 * mm, 65 * mm]
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 4), (-1, 4), colors.HexColor("#D9EAD3")),
        ("FONTNAME", (0, 4), (-1, 4), "Helvetica-Bold")
    ]))

    elements.append(summary_table)
    elements.append(Spacer(1, 20))

    elements.append(
        Paragraph("Transaction History", styles["Heading2"])
    )

    table_data = [
        ["Date", "Type", "Given", "Received", "Balance"]
    ]

    running_balance = opening

    for _, row in df.iterrows():

        amount = float(row["amount"])

        if row["transaction_type"] == "Given":
            running_balance += amount
            given_amount = money(amount)
            received_amount = "-"
        else:
            running_balance -= amount
            given_amount = "-"
            received_amount = money(amount)

        table_data.append([
            row["transaction_date"],
            row["transaction_type"],
            given_amount,
            received_amount,
            money(running_balance)
        ])

    if len(table_data) == 1:
        table_data.append(["No transactions", "-", "-", "-", money(closing)])

    transaction_table = Table(
        table_data,
        colWidths=[32 * mm, 28 * mm, 32 * mm, 32 * mm, 36 * mm],
        repeatRows=1
    )

    transaction_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243B53")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("FONTSIZE", (0, 0), (-1, -1), 8)
    ]))

    elements.append(transaction_table)
    elements.append(Spacer(1, 25))

    elements.append(
        Paragraph(
            f"Final Pending Balance: <b>{money(closing)}</b>",
            styles["Heading2"]
        )
    )

    elements.append(Spacer(1, 15))

    elements.append(
        Paragraph(
            "Generated by Friend Money Tracker",
            styles["Normal"]
        )
    )

    pdf.build(elements)

    return buffer.getvalue()


# ==========================================
# 5. MONTH SELECTOR
# ==========================================

st.sidebar.header("📅 Select Month")

selected_date = st.sidebar.date_input(
    "Choose any date in the month",
    value=date.today()
)

selected_month = selected_date.strftime("%Y-%m")

month_name = selected_date.strftime("%B %Y")

closed = is_month_closed(selected_month)

st.sidebar.write("Selected:", month_name)

if closed:
    st.sidebar.success("Month Closed 🔒")
else:
    st.sidebar.info("Month Open 🟢")


# ==========================================
# 6. CURRENT BALANCE DASHBOARD
# ==========================================

st.header("📊 Overall Balance")

transactions = get_transactions()

total_given = (
    transactions.loc[
        transactions["transaction_type"] == "Given", "amount"
    ].sum()
    if not transactions.empty else 0
)

total_received = (
    transactions.loc[
        transactions["transaction_type"] == "Received", "amount"
    ].sum()
    if not transactions.empty else 0
)

balance = get_balance()

c1, c2, c3 = st.columns(3)

c1.metric("Total Given", money(total_given))
c2.metric("Total Received", money(total_received))
c3.metric("Current Pending", money(balance))


# ==========================================
# 7. MONTHLY SUMMARY
# ==========================================

st.divider()
st.header(f"📅 {month_name} Summary")

opening = get_opening_balance(selected_month)
month_given, month_received = get_month_totals(selected_month)
closing_balance = opening + month_given - month_received

c1, c2, c3, c4 = st.columns(4)

c1.metric("Opening Balance", money(opening))
c2.metric("Given This Month", money(month_given))
c3.metric("Received This Month", money(month_received))
c4.metric("Closing Balance", money(closing_balance))


# ==========================================
# 8. GIVE / RECEIVE MONEY
# ==========================================

st.divider()
st.header("➕ Add Transaction")

if closed:

    st.warning(
        "This month is closed. You cannot add transactions."
    )

else:

    with st.form("add_transaction"):

        transaction_type = st.radio(
            "Transaction Type",
            ["Given", "Received"],
            horizontal=True
        )

        transaction_date = st.date_input(
            "Transaction Date",
            value=date.today()
        )

        amount = st.number_input(
            "Amount (₹)",
            min_value=0.01,
            value=500.0,
            step=100.0
        )

        note = st.text_input("Note (optional)")

        submit = st.form_submit_button(
            "Save Transaction",
            use_container_width=True
        )

        if submit:

            transaction_month = transaction_date.strftime("%Y-%m")

            if transaction_month != selected_month:
                st.error("Transaction date must be in the selected month.")

            elif is_month_closed(transaction_month):
                st.error("This month is already closed.")

            elif transaction_type == "Received" and amount > 0:

                current_balance = get_balance()

                if amount > current_balance:
                    st.error(
                        f"Only {money(current_balance)} is currently pending."
                    )
                else:
                    conn.execute("""
                        INSERT INTO transactions
                        (transaction_date, transaction_type, amount, note)
                        VALUES (?, ?, ?, ?)
                    """, (
                        transaction_date.isoformat(),
                        transaction_type,
                        amount,
                        note
                    ))

                    conn.commit()
                    st.success("Money received successfully!")
                    st.rerun()

            else:

                conn.execute("""
                    INSERT INTO transactions
                    (transaction_date, transaction_type, amount, note)
                    VALUES (?, ?, ?, ?)
                """, (
                    transaction_date.isoformat(),
                    transaction_type,
                    amount,
                    note
                ))

                conn.commit()
                st.success("Transaction saved!")
                st.rerun()


# ==========================================
# 9. MONTHLY TRANSACTION HISTORY
# ==========================================

st.divider()
st.header("📋 Monthly Transaction History")

month_df = get_month_transactions(selected_month)

if not month_df.empty:

    display_df = month_df.copy()

    display_df["Given"] = display_df.apply(
        lambda x: money(x["amount"])
        if x["transaction_type"] == "Given" else "-",
        axis=1
    )

    display_df["Received"] = display_df.apply(
        lambda x: money(x["amount"])
        if x["transaction_type"] == "Received" else "-",
        axis=1
    )

    display_df = display_df[
        ["id", "transaction_date", "Given", "Received", "note"]
    ]

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No transactions for this month.")


# ==========================================
# 10. EDIT TRANSACTION
# ==========================================

st.divider()
st.header("✏️ Edit Transaction")

if closed:
    st.info("Closed month transactions cannot be edited.")

elif not month_df.empty:

    transaction_ids = month_df["id"].tolist()

    edit_id = st.selectbox(
        "Select transaction ID",
        transaction_ids,
        key="edit_id"
    )

    old = conn.execute("""
        SELECT transaction_date, transaction_type, amount, note
        FROM transactions WHERE id=?
    """, (edit_id,)).fetchone()

    with st.form("edit_form"):

        edit_date = st.date_input(
            "New date",
            value=date.fromisoformat(old[0])
        )

        edit_type = st.radio(
            "Type",
            ["Given", "Received"],
            index=0 if old[1] == "Given" else 1,
            horizontal=True
        )

        edit_amount = st.number_input(
            "New amount",
            min_value=0.01,
            value=float(old[2]),
            step=100.0
        )

        edit_note = st.text_input(
            "New note",
            value=old[3] or ""
        )

        update = st.form_submit_button("Update Transaction")

        if update:

            new_month = edit_date.strftime("%Y-%m")

            other = conn.execute("""
                SELECT COALESCE(SUM(
                    CASE WHEN transaction_type='Given'
                    THEN amount ELSE -amount END
                ), 0)
                FROM transactions
                WHERE id != ?
            """, (edit_id,)).fetchone()[0]

            if new_month != selected_month:
                st.error("Date must belong to the selected month.")

            elif is_month_closed(new_month):
                st.error("The selected month is closed.")

            elif edit_type == "Received" and edit_amount > other:
                st.error("Received amount cannot exceed available balance.")

            else:
                conn.execute("""
                    UPDATE transactions
                    SET transaction_date=?,
                        transaction_type=?,
                        amount=?,
                        note=?
                    WHERE id=?
                """, (
                    edit_date.isoformat(),
                    edit_type,
                    edit_amount,
                    edit_note,
                    edit_id
                ))

                conn.commit()
                st.success("Transaction updated!")
                st.rerun()


# ==========================================
# 11. DELETE TRANSACTION
# ==========================================

st.divider()
st.header("🗑️ Delete Transaction")

if closed:
    st.info("Closed month transactions cannot be deleted.")

elif not month_df.empty:

    delete_id = st.selectbox(
        "Select transaction to delete",
        month_df["id"].tolist(),
        key="delete_id"
    )

    confirm_delete = st.checkbox(
        "I confirm that I want to delete this transaction."
    )

    if st.button("Delete Transaction", type="secondary"):

        if confirm_delete:
            conn.execute(
                "DELETE FROM transactions WHERE id=?",
                (delete_id,)
            )
            conn.commit()
            st.success("Transaction deleted!")
            st.rerun()
        else:
            st.warning("Please confirm deletion.")


# ==========================================
# 12. MONTHLY CLOSING AND PDF
# ==========================================

st.divider()
st.header("📄 Monthly Closing & PDF")

st.write(
    "Generate the monthly report, close the month and carry "
    "the remaining balance to the next month."
)

pdf_data = create_monthly_pdf(selected_month)

if not closed:

    st.warning(
        f"Closing this month will lock its transactions. "
        f"Pending balance carried forward: {money(closing_balance)}"
    )

    if st.button(
        "🔒 Close Month & Generate PDF",
        type="primary",
        use_container_width=True
    ):

        conn.execute("""
            INSERT INTO monthly_closings
            (month, closed_at, opening_balance, total_given,
             total_received, closing_balance)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            selected_month,
            datetime.now().isoformat(timespec="seconds"),
            opening,
            month_given,
            month_received,
            closing_balance
        ))

        conn.commit()

        st.success(
            f"{month_name} closed successfully! "
            f"Balance carried forward: {money(closing_balance)}"
        )

        st.rerun()

else:

    st.success("This month has been closed successfully.")

    st.write(
        "Closing balance carried forward:",
        money(closing_balance)
    )


# PDF download available for both open and closed months

st.download_button(
    label="⬇️ Download Monthly PDF",
    data=pdf_data,
    file_name=f"Friend_Report_{selected_month}.pdf",
    mime="application/pdf",
    use_container_width=True
)


# ==========================================
# 13. CLOSING HISTORY
# ==========================================

st.divider()
st.header("📚 Previous Monthly Reports")

closing_df = pd.read_sql_query("""
    SELECT * FROM monthly_closings
    ORDER BY month DESC
""", conn)

if not closing_df.empty:

    st.dataframe(
        closing_df,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No months closed yet.")


# ==========================================
# 14. FOOTER
# ==========================================

st.divider()

st.caption(
    "Friend Money Tracker | SQLite Database | Monthly PDF Reports"
)

conn.close()
