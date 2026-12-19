"""Admin commands.

  python -m kuwenta.cli init-db            create tables (dev only; use Alembic in prod)
  python -m kuwenta.cli demo               demo firm + client + sample documents
  python -m kuwenta.cli send-summaries     weekly Messenger summaries to linked owners
"""

import argparse
from pathlib import Path

from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import ClientBusiness, DocSource, Firm, Role, User
from .security import hash_password
from .services import messenger
from .services.intake import create_document
from .services.seed import seed_accounts
from .services.summary import build_summary, period_bounds, summary_message

SAMPLES = Path(__file__).resolve().parents[3] / "evals" / "datasets" / "receipts_v1"


def init_db() -> None:
    Base.metadata.create_all(engine)
    print("Tables created.")


def demo() -> None:
    init_db()
    with SessionLocal() as db:
        if db.scalars(select(User).where(User.email == "demo@example.com")).first():
            print("Demo data already exists. Sign in with demo@example.com / demo-password-123")
            return
        firm = Firm(name="Demo Bookkeeping Services")
        db.add(firm)
        db.flush()
        db.add(User(firm_id=firm.id, email="demo@example.com", full_name="Demo Reviewer",
                    password_hash=hash_password("demo-password-123"), role=Role.admin))
        seed_accounts(db, firm.id)
        client = ClientBusiness(firm_id=firm.id, name="Aling Nena's Sari-Sari Store", industry="Retail")
        db.add(client)
        db.flush()
        count = 0
        for f in sorted(SAMPLES.glob("*.txt")):
            create_document(db, client, f.read_bytes(), f.name, "text/plain", DocSource.web)
            count += 1
        db.commit()
        print(f"Demo firm created with {count} sample documents.")
        print("Sign in: demo@example.com / demo-password-123")
        print("Run the worker (python -m kuwenta.worker --once) to process them.")


def send_summaries() -> None:
    start, end = period_bounds("week")
    with SessionLocal() as db:
        clients = db.scalars(select(ClientBusiness).where(ClientBusiness.messenger_psid.is_not(None))).all()
        for c in clients:
            s = build_summary(db, c, start, end)
            if s.approved_entries == 0:
                continue
            messenger.send_text(c.messenger_psid, summary_message(c, s))
        print(f"Checked {len(clients)} linked clients.")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["init-db", "demo", "send-summaries"])
    cmd = p.parse_args().command
    {"init-db": init_db, "demo": demo, "send-summaries": send_summaries}[cmd]()


if __name__ == "__main__":
    main()
