"""In-app notifications and an optional email digest.

Categories keep operational failures apart from workflow tasks and from verified humanitarian information:
  system   - infrastructure/job failures (never humanitarian information)
  workflow - something needs a person (review, mapping, conflict)
  release  - a verified analytical release was published or rolled back
"""
from __future__ import annotations

from . import audit

KINDS = {
    "kafka_failure": "system", "spark_failure": "system", "mongodb_failure": "system",
    "source_unavailable": "system", "validation_failed": "system", "backup_completed": "system",
    "new_dataset_discovered": "workflow", "dataset_uploaded": "workflow", "mapping_required": "workflow",
    "approval_required": "workflow", "dataset_rejected": "workflow", "conflict_detected": "workflow",
    "duplicates_detected": "workflow", "processing_completed": "workflow",
    "release_published": "release", "rollback_completed": "release",
}
ORDER = ("system", "workflow", "release")


class NotificationError(ValueError):
    pass


def notify(db, kind: str, title: str, severity: str = "info", details: dict | None = None, at: str | None = None):
    if kind not in KINDS:
        raise NotificationError(f"unknown notification kind {kind!r}")
    return db.notifications.insert_one({"kind": kind, "category": KINDS[kind], "title": title, "severity": severity,
                                        "details": details or {}, "at": at or audit.utcnow(), "read": False,
                                        "emailed": False}).inserted_id


def list_unread(db):
    return list(db.notifications.find({"read": False}).sort("at", -1))


def mark_read(db, notification_id, actor: str) -> None:
    db.notifications.update_one({"_id": notification_id}, {"$set": {"read": True, "read_by": actor}})


def notify_discovery_summary(db, summary: dict) -> None:
    at = summary.get("started")
    if summary.get("new_snapshots"):
        notify(db, "new_dataset_discovered", f"{summary['new_snapshots']} new or changed file(s) discovered", at=at)
    if summary.get("unavailable"):
        notify(db, "source_unavailable", f"{summary['unavailable']} source(s) unavailable or refused access",
               severity="warning", at=at)


def build_digest(db, since: str) -> str:
    items = list(db.notifications.find({"at": {"$gte": since}, "emailed": False}).sort("at", 1))
    lines = ["Ma'wa V3 operational digest",
             "These are system and workflow messages, not verified humanitarian information.", ""]
    for cat in ORDER:
        group = [n for n in items if n["category"] == cat]
        if group:
            lines.append(cat.upper())
            lines.extend(f"- [{n['severity']}] {n['title']}" for n in group)
            lines.append("")
    return "\n".join(lines)


def send_digest(db, send_fn, to: str, since: str) -> bool:
    items = list(db.notifications.find({"at": {"$gte": since}, "emailed": False}))
    if not items:
        return False
    send_fn(to, "Ma'wa V3 digest", build_digest(db, since))
    db.notifications.update_many({"_id": {"$in": [n["_id"] for n in items]}}, {"$set": {"emailed": True}})
    return True


def smtp_sender_from_env(env):
    import smtplib
    from email.message import EmailMessage

    def send(to, subject, body):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = env["SMTP_FROM"], to, subject
        msg.set_content(body)
        with smtplib.SMTP(env["SMTP_HOST"], int(env.get("SMTP_PORT", "587")), timeout=30) as s:
            s.starttls()
            s.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
            s.send_message(msg)
    return send
