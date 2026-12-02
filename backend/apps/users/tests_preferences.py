from rest_framework.test import APITestCase

from apps.audit.models import AuditLog
from .models import User


class PreferencesTests(APITestCase):
    def setUp(self):
        self.u = User.objects.create_user(username='p', email='p@pref.test', password='x', role='employee')
        self.client.force_authenticate(self.u)

    def test_patch_merges_keys_and_is_not_audited(self):
        before = AuditLog.objects.count()
        r = self.client.patch('/api/me/', {'preferences': {'template': 'glacier'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        layout = {'order': ['todos', 'tasks'], 'hidden': ['notices'], 'size': {'tasks': 3}}
        r = self.client.patch('/api/me/', {'preferences': {'dashboard': layout}}, format='json')
        self.assertEqual(r.data['preferences'], {'template': 'glacier', 'dashboard': layout})
        self.assertEqual(AuditLog.objects.count(), before)

    def test_rejects_unknown_keys_values_and_shapes(self):
        for bad in ({'colour': 'x'}, {'template': 'neon'}, {'clocks': 'yes'}, {'dashboard': {'order': [1]}},
                    {'dashboard': {'size': {'tasks': 5}}}, {'dashboard': {'order': ['x' * 41]}}, 'glacier'):
            self.assertEqual(self.client.patch('/api/me/', {'preferences': bad}, format='json').status_code, 400, bad)
