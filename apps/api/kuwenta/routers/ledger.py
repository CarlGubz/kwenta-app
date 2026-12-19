import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import audit, current_user, get_client_for_firm
from ..models import Entry, EntryStatus, User
from ..schemas import EntryOut, SummaryOut
from ..services.serialize import entry_out
from ..services.summary import build_summary, period_bounds

router = APIRouter(tags=["ledger"])

COLUMNS = ["Date", "Type", "Counterparty", "Description", "Account code", "Account", "Amount", "VAT",
           "Payment method", "Approved at", "Entry ID", "Document ID"]


def _ledger(db: Session, client_id: str, start: date | None, end: date | None) -> list[Entry]:
    q = select(Entry).where(Entry.client_id == client_id, Entry.status == EntryStatus.approved)
    if start:
        q = q.where(Entry.date >= start)
    if end:
        q = q.where(Entry.date <= end)
    return list(db.scalars(q.order_by(Entry.date, Entry.created_at)))


@router.get("/clients/{client_id}/ledger", response_model=list[EntryOut])
def ledger(
    client_id: str,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    client = get_client_for_firm(db, client_id, user)
    return [entry_out(db, e, client.name) for e in _ledger(db, client.id, start, end)]


def _row(e: Entry) -> list:
    return [
        e.date.isoformat() if e.date else "",
        e.kind.value,
        e.counterparty,
        e.description,
        e.account.code if e.account else "",
        e.account.name if e.account else "",
        float(e.amount),
        float(e.vat_amount) if e.vat_amount is not None else None,
        e.payment_method or "",
        e.approved_at.isoformat(timespec="seconds") if e.approved_at else "",
        e.id,
        e.document_id or "",
    ]


@router.get("/clients/{client_id}/export")
def export(
    client_id: str,
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    client = get_client_for_firm(db, client_id, user)
    rows = [_row(e) for e in _ledger(db, client.id, start, end)]
    audit(db, user, user.firm_id, "ledger.exported", f"client:{client.id}", format=format, rows=len(rows))
    db.commit()
    safe = "".join(ch if ch.isalnum() else "_" for ch in client.name)[:40] or "client"

    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(COLUMNS)
        w.writerows(rows)
        return Response(
            buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{safe}_ledger.csv"'},
        )

    wb = Workbook()
    ws = wb.active
    ws.title = "Ledger"
    ws.append(COLUMNS)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2, min_col=7, max_col=8):
        for c in row:
            c.number_format = "#,##0.00"
    widths = [12, 9, 28, 40, 12, 30, 14, 12, 14, 22, 38, 38]
    for i, wdt in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = wdt
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{safe}_ledger.xlsx"'},
    )


@router.get("/clients/{client_id}/summary", response_model=SummaryOut)
def summary(
    client_id: str,
    period: str = Query("week", pattern="^(week|month)$"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    client = get_client_for_firm(db, client_id, user)
    start, end = period_bounds(period)
    return build_summary(db, client, start, end)
