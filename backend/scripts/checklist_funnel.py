"""Where new owners stop in the sign-up checklist (owner pilot rule 2026-12-22, design.md 13.8).

Run from the backend folder, with the same .env the app uses:

    .venv/bin/python scripts/checklist_funnel.py              # owners who signed up in the last 14 days
    .venv/bin/python scripts/checklist_funnel.py --days 3
    .venv/bin/python scripts/checklist_funnel.py --people     # one line per owner too (email, parts, minutes)

Read-only. Counts come from users.onboarding_answers.checklist (done / skipped per part) and checklist_at (when each
part was first finished or skipped; recorded from 2026-12-22, so older sign-ups show no minutes).
"""
import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Lead, Site, User, utcnow  # noqa: E402

PARTS = ("you", "business", "brand")


def minutes(since: datetime, iso: str) -> str:
    try:
        return f"{(datetime.fromisoformat(iso) - since).total_seconds() / 60:.0f}m"
    except (TypeError, ValueError):
        return "-"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--people", action="store_true")
    a = ap.parse_args()
    db = SessionLocal()
    try:
        since = utcnow() - timedelta(days=a.days)
        users = db.scalars(select(User).where(User.created_at >= since).order_by(User.created_at)).all()
        rows, counts = [], {p: {"done": 0, "skipped": 0} for p in PARTS}
        started = paged = leaded = 0
        for u in users:
            ans = u.onboarding_answers or {}
            cl, at = ans.get("checklist") or {}, ans.get("checklist_at") or {}
            started += bool(cl)
            for p in PARTS:
                if cl.get(p) in ("done", "skipped"):
                    counts[p][cl[p]] += 1
            page = bool(db.scalar(select(func.count()).select_from(Site).where(Site.user_id == u.id)))
            lead = bool(db.scalar(select(func.count()).select_from(Lead).where(Lead.user_id == u.id, Lead.source != "manual")))
            paged += page
            leaded += lead
            rows.append((u.email, u.created_at, cl, at, page, lead))
        n = len(users)
        print(f"Signed up in the last {a.days} days: {n}")
        print(f"Started the checklist:  {started}")
        for p in PARTS:
            reached = counts[p]["done"] + counts[p]["skipped"]
            print(f"  {p:<9} reached {reached:>3}  (done {counts[p]['done']}, skipped {counts[p]['skipped']})")
        print(f"Have a page:            {paged}")
        print(f"Have a real lead:       {leaded}")
        if a.people:
            print()
            for email, created, cl, at, page, lead in rows:
                parts = " ".join(f"{p}={cl.get(p, '-')}@{minutes(created, at.get(p))}" for p in PARTS)
                print(f"{created:%Y-%m-%d %H:%M}  {email:<36} {parts}  page={'y' if page else 'n'} lead={'y' if lead else 'n'}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
