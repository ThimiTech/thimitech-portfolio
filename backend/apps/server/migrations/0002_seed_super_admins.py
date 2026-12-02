"""Start the server access list with everyone who is a super admin now. After this, super admins add and remove
people in Server health -> Access (being a super admin later does not by itself grant access)."""
from django.db import migrations


def seed(apps, schema_editor):
    User = apps.get_model('users', 'User')
    ServerAccess = apps.get_model('server', 'ServerAccess')
    for user in User.objects.filter(role='super_admin', is_active=True):
        ServerAccess.objects.get_or_create(user=user)


class Migration(migrations.Migration):
    dependencies = [('server', '0001_initial'), ('users', '0008_alter_user_role')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
