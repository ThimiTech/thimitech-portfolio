from rest_framework.test import APITestCase

from apps.users.models import User

from .models import Service


class ServiceManageTests(APITestCase):
    def test_hr_edits_public_reads_employee_cannot(self):
        hr = User.objects.create_user(username='h', email='h@svc.test', password='x', role='hr_admin')
        emp = User.objects.create_user(username='e', email='e@svc.test', password='x', role='employee')
        self.client.force_authenticate(hr)
        s = self.client.post('/api/services/', {'title': 'GIS', 'description': 'Maps', 'display_order': 2}, format='json').data
        self.client.post('/api/services/', {'title': 'Apps', 'description': 'Web', 'display_order': 1}, format='json')
        self.assertEqual(self.client.patch(f"/api/services/{s['id']}/", {'title': 'GIS & remote sensing'}, format='json').status_code, 200)
        self.client.force_authenticate(None)
        self.assertEqual([x['title'] for x in self.client.get('/api/services/').data], ['Apps', 'GIS & remote sensing'])
        self.client.force_authenticate(emp)
        self.assertEqual(self.client.delete(f"/api/services/{s['id']}/").status_code, 403)
        self.client.force_authenticate(hr)
        self.assertEqual(self.client.delete(f"/api/services/{s['id']}/").status_code, 204)
        self.assertEqual(Service.objects.count(), 1)
