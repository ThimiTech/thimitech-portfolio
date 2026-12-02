import datetime

from rest_framework.test import APITestCase

from apps.org.models import Organization
from apps.users.models import User

from .models import LeaveType


def mk(email, role):
    return User.objects.create_user(username=email.split('@')[0], email=email, password='x', role=role)


class LeaveAdjustmentTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.load()
        org.weekend_days = [5]
        org.save()
        cls.hr = mk('hr@adj.test', 'hr_admin')
        cls.emp = mk('emp@adj.test', 'employee')
        cls.annual = LeaveType.objects.create(name='Annual', code='annual', annual_quota=2, is_paid=True)

    def balance(self):
        self.client.force_authenticate(self.hr)
        rows = self.client.get('/api/leave/balances/', {'user': self.emp.pk, 'year': 2027}).data['balances']
        return next(r for r in rows if r['leave_type']['id'] == self.annual.pk)

    def adjust(self, days, who=None):
        self.client.force_authenticate(who or self.hr)
        return self.client.post('/api/leave/adjustments/', {'user': self.emp.pk, 'leave_type': self.annual.pk, 'year': 2027,
                                                            'days': days, 'reason': 'Carry-over'}, format='json')

    def test_adjustment_changes_balance_and_request_limit(self):
        self.assertEqual(self.adjust(3).status_code, 201)
        self.assertEqual(self.adjust(-0.5).status_code, 201)
        b = self.balance()
        self.assertEqual((b['quota'], b['adjusted'], b['remaining']), (4.5, 2.5, 4.5))
        self.client.force_authenticate(self.emp)
        # Mon 4 - Fri 8 Jan 2027 = 5 working days > 4.5 allowed; Mon-Thu = 4 fits
        r = self.client.post('/api/leave/requests/', {'leave_type': self.annual.pk, 'start_date': '2027-01-04',
                                                     'end_date': '2027-01-08', 'reason': 'Trip'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/leave/requests/', {'leave_type': self.annual.pk, 'start_date': '2027-01-04',
                                                     'end_date': '2027-01-07', 'reason': 'Trip'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)

    def test_delete_undoes_and_rules(self):
        a = self.adjust(1).data
        self.client.delete(f"/api/leave/adjustments/{a['id']}/")
        self.assertEqual(self.balance()['quota'], 2.0)
        self.assertIn('days', self.adjust(0).data)
        self.assertIn('days', self.adjust(0.3).data)
        self.assertEqual(self.adjust(1, who=self.emp).status_code, 403)
        self.client.force_authenticate(self.hr)
        r = self.client.post('/api/leave/adjustments/', {'user': self.hr.pk, 'leave_type': self.annual.pk, 'year': 2027,
                                                         'days': 5, 'reason': 'me'}, format='json')
        self.assertEqual(r.status_code, 403)
