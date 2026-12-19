"""Field-level accuracy report for the extraction pipeline.

Runs OCR → structuring → categorization on every document in a dataset folder and
compares against labels.json. Uses whatever engines are configured (Azure or local).

  python evals/run_evals.py --dataset evals/datasets/receipts_v1
  python evals/run_evals.py --dataset evals/datasets/receipts_v1 --json out/eval.json
"""

import argparse
import json
import mimetypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from kuwenta.models import Account, AccountType  # noqa: E402
from kuwenta.pipeline.categorize import categorize  # noqa: E402
from kuwenta.pipeline.ocr import run_ocr  # noqa: E402
from kuwenta.pipeline.structuring import structure  # noqa: E402
from kuwenta.services.seed import DEFAULT_ACCOUNTS  # noqa: E402


def norm(v):
    return (v or "").strip().lower() if isinstance(v, str) or v is None else v


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--json", help="write a JSON report here")
    args = ap.parse_args()

    ds = Path(args.dataset)
    labels = json.loads((ds / "labels.json").read_text())
    accounts = [Account(id=code, code=code, name=name, type=AccountType(t.value)) for code, name, t in DEFAULT_ACCOUNTS]

    fields = ["vendor", "date", "total", "kind", "account_code"]
    hits = {f: 0 for f in fields}
    rows = []
    for name, want in labels.items():
        path = ds / name
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        ocr = run_ocr(path.read_bytes(), mime)
        got, engine = structure(ocr, [f"{a.code} {a.name}" for a in accounts], {})
        acct, _, method = categorize(got, ocr.text, accounts, {})
        got_view = {
            "vendor": got.get("vendor"),
            "date": got.get("date"),
            "total": got.get("total"),
            "kind": got.get("kind"),
            "account_code": acct.code if acct else None,
        }
        result = {}
        for f in fields:
            if f == "total":
                ok = got_view[f] is not None and want[f] is not None and abs(float(got_view[f]) - float(want[f])) < 0.01
            else:
                ok = norm(got_view[f]) == norm(want[f])
            hits[f] += ok
            result[f] = ok
        rows.append({"file": name, "engine": engine, "category_method": method, "got": got_view,
                     "want": want, "ok": result})
        marks = " ".join(("✓" if result[f] else "✗") + f for f in fields)
        print(f"{name:28s} {marks}")

    n = len(labels)
    print("\nField accuracy")
    for f in fields:
        print(f"  {f:13s} {hits[f]}/{n}  ({hits[f] / n:.0%})")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps({"rows": rows, "accuracy": {f: hits[f] / n for f in fields}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
