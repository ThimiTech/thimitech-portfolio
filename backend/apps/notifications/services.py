"""push() is the one entry point modules use to drop items into people's in-app inboxes; email_people() mails them."""
from django.conf import settings
from django.db import transaction

from .models import Notification


def push(users, kind, title, body='', link='', exclude=None):
    """Create one notification per distinct active user (None and `exclude` are skipped). Runs inside the caller's
    transaction, so a rolled-back action leaves no orphan notifications."""
    seen, rows = set(), []
    for u in users:
        if u is None or not u.is_active or u.pk in seen or (exclude is not None and u.pk == exclude.pk):
            continue
        seen.add(u.pk)
        rows.append(Notification(recipient=u, kind=kind, title=title[:200], body=body, link=link))
    Notification.objects.bulk_create(rows)
    return len(rows)


def mail_address(user):
    """Where a person reads mail: the mailbox they connected in /app/mail, else their account email."""
    account = getattr(user, 'mail_account', None)  # the reverse one-to-one raises an AttributeError subclass when absent
    return (account.email if account else '') or user.email


def email_people(users, subject, body, link='', exclude=None):
    """Email each distinct active user (skipping None and `exclude`) at mail_address(). Queued once the caller's
    transaction commits, so a rolled-back action sends nothing. `link` is an in-app path appended as a full URL."""
    from apps.users.tasks import send_email
    seen, to = set(), []
    for u in users:
        if u is None or not u.is_active or u.pk in seen or (exclude is not None and u.pk == exclude.pk):
            continue
        seen.add(u.pk)
        if address := mail_address(u):
            to.append(address)
    if not to:
        return 0
    text = body + (f'\n\nOpen it: {settings.FRONTEND_URL}{link}' if link else '')
    for address in to:  # one message each, so nobody sees the other recipients
        transaction.on_commit(lambda a=address: send_email.delay(subject, text, [a]))
    return len(to)
