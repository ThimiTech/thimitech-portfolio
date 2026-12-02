from django.conf import settings
from django.db import models


class Todo(models.Model):
    """A personal to-do on someone's dashboard. Private to its owner; not audited (apps/audit/policy.py)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='todos')
    text = models.CharField(max_length=300)
    done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    position = models.IntegerField(default=0, help_text='Lower comes first; new items go to the top.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['done', 'position', '-id']
        indexes = [models.Index(fields=['user', 'done'])]

    def __str__(self):
        return self.text
