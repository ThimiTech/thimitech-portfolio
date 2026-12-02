"""The "Visibility" view of a classified item: who in its audience can open it at its level, and how many would at
each level of the ladder. Counts per level, never anyone's exact clearance, so the directory rule still holds."""
from .models import Clearance


def person(u):
    return {'id': u.pk, 'name': u.get_full_name() or u.email, 'role': u.get_role_display()}


def visibility_payload(item, audience, viewer, can_edit, always=()):
    """`audience` = the active users the module already lets reach the item (project people, drive space readers).
    `always` = user ids who open it whatever its level (an employee's own linked file)."""
    people = [u for u in audience if u.is_active]
    level, always = item.classification, set(always)
    opens = lambda u, lv: u.pk in always or u.clearance >= lv  # noqa: E731
    return {
        'classification': level,
        'summary': getattr(item, 'summary', ''),
        'can_edit': can_edit,
        'max_level': viewer.clearance,
        'levels': [{'level': lv.value, 'label': lv.label, 'can_open': sum(1 for u in people if opens(u, lv.value))}
                   for lv in sorted(Clearance, reverse=True)],
        'can_open': sorted((person(u) for u in people if opens(u, level)), key=lambda p: p['name'].lower()),
        'below': sum(1 for u in people if not opens(u, level)),
        'audience': len(people),
    }
