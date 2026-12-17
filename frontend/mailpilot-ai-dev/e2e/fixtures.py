"""Fixture mailbox served by the E2E backend instead of Gmail IMAP."""

from datetime import datetime, timedelta

NOW = datetime.now().replace(second=0, microsecond=0)


def _mail(mail_id, subject, sender, body, hours_ago, mail_type, classification):
    date_obj = NOW - timedelta(hours=hours_ago)
    return {
        "id": mail_id,
        "subject": subject,
        "from": sender,
        "body": body,
        "date": date_obj.strftime("%Y-%m-%d %H:%M"),
        "date_obj": date_obj,
        "mail_type": mail_type,
        "classification": classification,  # read by the fake classifier, not by the app
    }


INBOX = [
    _mail(
        "e2e-inbox-1",
        "Project meeting tomorrow",
        "Alice <alice@example.com>",
        "Hi team, we have a project meeting tomorrow at 3 PM in room 201. "
        "Please review the attached agenda before the meeting.",
        hours_ago=1,
        mail_type="inbox",
        classification="company.",
    ),
    _mail(
        "e2e-inbox-2",
        "Limited time offer",
        "Shop <deals@shop.example.com>",
        "Buy now and save 50 percent on all items this weekend only.",
        hours_ago=2,
        mail_type="inbox",
        classification="spam mail.",
    ),
]

SENT = [
    _mail(
        "e2e-sent-1",
        "Quarterly report draft",
        "tester@example.com",
        "Sharing the quarterly report draft for review.",
        hours_ago=3,
        mail_type="sent",
        classification="sent",
    ),
]

CLASSIFICATION_BY_BODY = {mail["body"]: mail["classification"] for mail in INBOX}
