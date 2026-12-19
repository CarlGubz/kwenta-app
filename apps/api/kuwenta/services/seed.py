"""Default chart of accounts for a new firm. Firms can edit it afterwards."""

from sqlalchemy.orm import Session

from ..models import Account, AccountType

DEFAULT_ACCOUNTS: list[tuple[str, str, AccountType]] = [
    ("1000", "Cash on hand", AccountType.asset),
    ("1010", "Cash in bank / e-wallet", AccountType.asset),
    ("1200", "Inventory", AccountType.asset),
    ("2000", "Accounts payable", AccountType.liability),
    ("3000", "Owner's capital", AccountType.equity),
    ("4000", "Sales", AccountType.income),
    ("4100", "Other income", AccountType.income),
    ("5000", "Purchases / cost of goods sold", AccountType.expense),
    ("6000", "Rent", AccountType.expense),
    ("6100", "Utilities", AccountType.expense),
    ("6200", "Salaries and wages", AccountType.expense),
    ("6300", "Transportation and fuel", AccountType.expense),
    ("6400", "Office and store supplies", AccountType.expense),
    ("6500", "Repairs and maintenance", AccountType.expense),
    ("6600", "Meals and representation", AccountType.expense),
    ("6700", "Communication (load, internet)", AccountType.expense),
    ("6800", "Professional fees", AccountType.expense),
    ("6900", "Taxes and licenses", AccountType.expense),
    ("6990", "Miscellaneous expense", AccountType.expense),
]


def seed_accounts(db: Session, firm_id: str) -> None:
    for code, name, typ in DEFAULT_ACCOUNTS:
        db.add(Account(firm_id=firm_id, code=code, name=name, type=typ))
