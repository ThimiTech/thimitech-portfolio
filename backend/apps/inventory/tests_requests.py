"""Resource requests (monitor, desk, water...) and asset photos."""
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.users.models import User

from .models import Asset, Category, ResourceRequest

def png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (4, 4), 'teal').save(buf, 'PNG')
    return buf.getvalue()


def mk(email, role):
    return User.objects.create_user(username=email.split('@')[0], email=email, password='x', role=role, first_name=email[:3])


@override_settings(MEDIA_ROOT='/tmp/thimi-test-media-inventory')
class ResourceRequestTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = mk('hr@req.test', 'hr_admin')
        cls.emp = mk('emp@req.test', 'employee')
        cls.other = mk('oth@req.test', 'employee')
        cls.cat = Category.objects.create(name='Displays')
        cls.monitor = Asset.objects.create(tag='MON-1', name='27" monitor', category=cls.cat, created_by=cls.hr)

    def ask(self, user=None, **extra):
        self.client.force_authenticate(user or self.emp)
        return self.client.post('/api/inventory/my-requests/', {'item': 'Monitor', 'reason': 'Second screen', 'urgency': 'high', **extra}, format='json')

    def test_request_notifies_hr_and_stays_private(self):
        r = self.ask()
        self.assertEqual((r.status_code, r.data['status']), (201, 'pending'))
        self.assertTrue(Notification.objects.filter(recipient=self.hr, kind='resource_requested', title__startswith='Urgent').exists())
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/inventory/my-requests/').data, [])
        self.assertEqual(self.client.get('/api/inventory/requests/').status_code, 403)
        self.assertIn('quantity', self.ask(quantity=0).data)

    def test_fulfil_with_an_asset_assigns_it(self):
        req = self.ask().data
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get('/api/nav-counts/').data['resource_requests'], 1)
        self.assertEqual(self.client.post(f"/api/inventory/requests/{req['id']}/approve/", {}, format='json').data['status'], 'approved')
        r = self.client.post(f"/api/inventory/requests/{req['id']}/fulfil/", {'asset': self.monitor.pk}, format='json')
        self.assertEqual((r.status_code, r.data['status'], r.data['asset']['tag']), (200, 'fulfilled', 'MON-1'))
        self.monitor.refresh_from_db()
        self.assertEqual(self.monitor.status, 'assigned')
        self.assertEqual(self.monitor.assignments.get().employee, self.emp)
        self.assertTrue(Notification.objects.filter(recipient=self.emp, kind='resource_decided').exists())
        # the asset is taken now, so a second request cannot get it
        other = self.ask(item='Another monitor').data
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f"/api/inventory/requests/{other['id']}/fulfil/", {'asset': self.monitor.pk}, format='json').status_code, 400)

    def test_consumables_fulfil_without_an_asset_and_reject_needs_a_reason(self):
        water = self.ask(item='Drinking water jar', quantity=2).data
        desk = self.ask(item='Standing desk').data
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f"/api/inventory/requests/{water['id']}/fulfil/", {'note': 'On its way'}, format='json').data['status'], 'fulfilled')
        self.assertEqual(self.client.post(f"/api/inventory/requests/{desk['id']}/reject/", {}, format='json').status_code, 400)
        self.assertEqual(self.client.post(f"/api/inventory/requests/{desk['id']}/reject/", {'note': 'No budget this quarter'}, format='json').data['status'], 'rejected')

    def test_cancel_only_while_open(self):
        req = self.ask().data
        self.assertEqual(self.client.post(f"/api/inventory/my-requests/{req['id']}/cancel/").data['status'], 'cancelled')
        self.assertEqual(self.client.post(f"/api/inventory/my-requests/{req['id']}/cancel/").status_code, 400)
        self.assertEqual(ResourceRequest.objects.get(pk=req['id']).status, 'cancelled')

    def test_asset_photo_upload_replace_and_remove(self):
        self.client.force_authenticate(self.hr)
        url = f'/api/inventory/assets/{self.monitor.pk}/'
        r = self.client.patch(url, {'photo': SimpleUploadedFile('mon.png', png(), content_type='image/png')}, format='multipart')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn('/media/inventory/assets/', r.data['photo_url'])
        self.assertIn('photo', self.client.patch(url, {'photo': SimpleUploadedFile('x.png', b'not an image')}, format='multipart').data)
        self.assertIsNone(self.client.patch(url, {'remove_photo': True}, format='json').data['photo_url'])
