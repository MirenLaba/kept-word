"""Two checks for a newsletter, written so that a non-programmer can adjust them.

Change only the three lines in CAPITALS below if your files or your limit differ.
"""
import csv
import datetime
import io
import os

RECIPIENTS = "mailing/recipients.csv"      # one column named "email"
UNSUBSCRIBED = "mailing/unsubscribed.csv"  # one column named "email"
SENT_LOG = "mailing/sent_log.csv"          # columns "date" (YYYY-MM-DD) and "email"
DAILY_LIMIT = 500                          # what your mail provider allows per day


def _emails(root, rel):
    with io.open(os.path.join(root, rel), encoding="utf-8", newline="") as fh:
        return {row["email"].strip().lower() for row in csv.DictReader(fh) if row.get("email", "").strip()}


def nobody_unsubscribed(ctx):
    both = _emails(ctx["root"], RECIPIENTS) & _emails(ctx["root"], UNSUBSCRIBED)
    if both:
        return False, "%d unsubscribed address(es) still in the recipient list, e.g. %s" % (
            len(both), sorted(both)[0])
    return True, "no unsubscribed address in the recipient list"


def within_daily_limit(ctx):
    today = datetime.date.today().isoformat()
    with io.open(os.path.join(ctx["root"], SENT_LOG), encoding="utf-8", newline="") as fh:
        sent_today = sum(1 for row in csv.DictReader(fh) if row.get("date") == today)
    planned = len(_emails(ctx["root"], RECIPIENTS))
    if sent_today + planned > DAILY_LIMIT:
        return False, "already sent today %d + planned %d > limit %d" % (sent_today, planned, DAILY_LIMIT)
    return True, "sent today %d + planned %d <= limit %d" % (sent_today, planned, DAILY_LIMIT)
