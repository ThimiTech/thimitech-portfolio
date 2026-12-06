"""Project roles: the plain `members` M2M gets an explicit through model (same table) with a `role`.
Existing members become developers; each project's lead becomes its head."""
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def leads_are_heads(apps, schema_editor):
    Project = apps.get_model('pm', 'Project')
    ProjectMember = apps.get_model('pm', 'ProjectMember')
    for project in Project.objects.all().only('pk', 'lead_id'):
        ProjectMember.objects.update_or_create(project_id=project.pk, user_id=project.lead_id, defaults={'role': 'head'})


class Migration(migrations.Migration):

    dependencies = [
        ('pm', '0007_document_summary_note_summary_projectpin'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='ProjectMember',
                    fields=[
                        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                        ('project', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='memberships', to='pm.project')),
                        ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='project_memberships', to=settings.AUTH_USER_MODEL)),
                    ],
                    options={'db_table': 'pm_project_members', 'unique_together': {('project', 'user')}},
                ),
                migrations.AlterField(
                    model_name='project',
                    name='members',
                    field=models.ManyToManyField(blank=True, related_name='work_projects', through='pm.ProjectMember', to=settings.AUTH_USER_MODEL),
                ),
            ],
            database_operations=[],
        ),
        migrations.AddField(
            model_name='projectmember',
            name='role',
            field=models.CharField(choices=[('head', 'Project head'), ('lead_dev', 'Lead developer'), ('developer', 'Developer'), ('viewer', 'Viewer')],
                                   default='developer', max_length=12),
        ),
        migrations.RunPython(leads_are_heads, migrations.RunPython.noop),
    ]
