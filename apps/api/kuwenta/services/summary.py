"""Owner summaries from approved entries, plus the weekly Messenger send."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ClientBusiness, Entry, EntryKind, EntryStatus
from ..schemas import SummaryOut


def period_bounds(period: str, today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    if period == "month":
        start = today.replace(day=1)
    else:  # week, Monday start
        start = today - timedelta(days=today.weekday())
    return start, today


def build_summary(db: Session, client: ClientBusiness, start: date, end: date) -> SummaryOut:
    rows = db.scalars(
        select(Entry).where(
            Entry.client_id == client.id,
            Entry.status == EntryStatus.approved,
            Entry.date >= start,
            Entry.date <= end,
        )
    ).all()
    sales = sum((e.amount for e in rows if e.kind == EntryKind.sale), Decimal("0"))
    expenses = sum((e.amount for e in rows if e.kind == EntryKind.expense), Decimal("0"))
    by_account: dict[str, Decimal] = defaultdict(Decimal)
    for e in rows:
        if e.kind == EntryKind.expense:
            by_account[e.account.name if e.account else "Uncategorized"] += e.amount
    top = sorted(by_account.items(), key=lambda kv: kv[1], reverse=True)[:5]
    pending = db.scalar(
        select(func.count()).select_from(Entry).where(
            Entry.client_id == client.id, Entry.status == EntryStatus.proposed
        )
    )
    return SummaryOut(
        client_id=client.id,
        period_start=start,
        period_end=end,
        sales=sales,
        expenses=expenses,
        estimated_profit=sales - expenses,
        approved_entries=len(rows),
        pending_review=pending or 0,
        top_expenses=[{"account": k, "amount": str(v)} for k, v in top],
    )


def peso(v: Decimal) -> str:
    return f"₱{v:,.2f}"


def summary_message(client: ClientBusiness, s: SummaryOut) -> str:
    lines = [
        f"Kuwenta summary for {client.name}",
        f"{s.period_start:%b %d} – {s.period_end:%b %d}",
        f"Sales: {peso(s.sales)}",
        f"Expenses: {peso(s.expenses)}",
        f"Estimated profit: {peso(s.estimated_profit)}",
    ]
    if s.pending_review:
        lines.append(f"({s.pending_review} records still being reviewed by your accountant)")
    lines.append("Figures are estimates from approved records, not financial statements.")
    return "\n".join(lines)
