from rest_framework_simplejwt.tokens import AccessToken
from apps.audit.models import AuditLog
from .tests import OrgBase, ORG, PEOPLE


class WorkspaceTests(OrgBase):
    def test_support(self):
        from django.core.cache import cache
        cache.clear()
        url = f'{PEOPLE}{self.emp.pk}/support/'
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.hr)}')
        self.assertEqual(self.client.post(url, {'password': 'x-Pass-123'}).status_code, 403)
        auth = f'Bearer {AccessToken.for_user(self.sup)}'
        self.client.credentials(HTTP_AUTHORIZATION=auth)
        self.assertEqual(self.client.post(url, {'password': 'bad'}).status_code, 403)
        ticket = self.client.post(url, {'password': 'x-Pass-123'}).data['ticket']
        self.assertTrue(AuditLog.objects.filter(action='support', actor_id=self.sup.pk).exists())
        self.client.credentials(HTTP_AUTHORIZATION=auth, HTTP_X_EMPLOYEE_SESSION=ticket)
        self.assertEqual(self.client.get('/api/me/').data['id'], self.emp.pk)
        self.assertEqual(self.client.patch('/api/me/', {}).status_code, 403)
        self.assertEqual(self.client.get('/api/mail/messages/').status_code, 403)
        self.emp.is_active = False
        self.emp.save()
        self.assertEqual(self.client.get('/api/me/').status_code, 403)

    def test_direction(self):
        plan = dict(vision='Future', strategy='Pilot', values='Trust', goal='Clients',
                    owner='CEO', review=None, current=1, target=3)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.patch(ORG, {'direction': plan}, format='json').status_code, 403)
        self.client.force_authenticate(self.sup)
        self.assertEqual(self.client.patch(ORG, {'direction': plan}, format='json').status_code, 200)
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.get(ORG).data['direction'], plan)
        self.assertNotIn('direction', self.client.get('/api/org/public/').data)
        self.assertEqual(self.client.get(f'{PEOPLE}{self.emp.pk}/work/').status_code, 200)

    def test_overdue_and_equipment_privacy(self):
        from datetime import date
        from apps.inventory.models import Category, Asset, Assignment
        category = Category.objects.create(name='Survey')
        asset = Asset.objects.create(tag='GPS', name='Receiver', category=category, created_by=self.hr)
        loan = Assignment.objects.create(asset=asset, employee=self.emp, assigned_by=self.hr, due_back=date(2000, 1, 1))
        url = f'{PEOPLE}{self.emp.pk}/work/'
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).data['loans'], [])
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get(url).data['loans'][0]['id'], loan.pk)
        self.assertEqual(len(self.client.get('/api/inventory/assets/?overdue=1').data), 1)
        from django.utils import timezone
        loan.returned_at = timezone.now()
        loan.save()
        self.assertEqual(len(self.client.get('/api/inventory/assets/?overdue=1').data), 0)
