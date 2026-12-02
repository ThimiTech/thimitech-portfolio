"""VAT and sales bills: staff submit bills made out to the company, finance reviews them, the register totals VAT."""
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.notifications.models import Notification
from apps.users.models import User

from .models import Bill

PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
       b'\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82')


def mk(email, role):
    return User.objects.create_user(username=email.split('@')[0], email=email, password='x', role=role, first_name=email[:3])


def photo(name='bill.png'):
    return SimpleUploadedFile(name, PNG, content_type='image/png')


@override_settings(MEDIA_ROOT='/tmp/thimi-test-media-bills')
class BillTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hr = mk('hr@bills.test', 'hr_admin')
        cls.ca = mk('ca@bills.test', 'accountant')
        cls.emp = mk('emp@bills.test', 'employee')
        cls.other = mk('oth@bills.test', 'employee')

    def submit(self, user=None, **extra):
        self.client.force_authenticate(user or self.emp)
        body = {'bill_number': 'B-101', 'bill_date': '2026-11-20', 'party_name': 'Test Stationers', 'party_pan': '600000001',
                'taxable_amount': '1000.00', 'in_company_name': 'true', 'file': photo(), **extra}
        return self.client.post('/api/finance/my-bills/', body, format='multipart')

    def test_staff_submit_with_photo_and_finance_is_told(self):
        r = self.submit()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['status'], r.data['vat_amount'], r.data['total']), ('submitted', '130.00', '1130.00'))
        self.assertTrue(r.data['has_file'])
        self.assertNotIn('file', r.data)
        self.assertEqual(set(Notification.objects.filter(kind='bill_submitted').values_list('recipient', flat=True)), {self.hr.pk, self.ca.pk})

    def test_needs_a_picture_and_the_company_name(self):
        self.assertIn('file', self.submit(file='').data)
        self.assertIn('in_company_name', self.submit(in_company_name='false').data)
        self.assertIn('file', self.submit(file=SimpleUploadedFile('bill.exe', b'MZ')).data)

    def test_duplicate_bill_is_refused_until_rejected(self):
        first = self.submit().data
        self.assertIn('bill_number', self.submit(user=self.other).data)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f"/api/finance/bills/{first['id']}/reject/", {}, format='json').status_code, 400)  # needs a reason
        r = self.client.post(f"/api/finance/bills/{first['id']}/reject/", {'note': 'Bill is in a personal name'}, format='json')
        self.assertEqual(r.data['status'], 'rejected')
        self.assertTrue(Notification.objects.filter(recipient=self.emp, kind='bill_decided').exists())
        self.assertEqual(self.submit(user=self.other).status_code, 201)

    def test_staff_only_see_and_open_their_own(self):
        bill = self.submit().data
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get('/api/finance/my-bills/').data, [])
        self.assertEqual(self.client.get(f"/api/finance/my-bills/{bill['id']}/file/").status_code, 404)
        self.assertEqual(self.client.get('/api/finance/bills/').status_code, 403)
        self.client.force_authenticate(self.emp)
        r = self.client.get(f"/api/finance/my-bills/{bill['id']}/file/")
        self.assertEqual((r.status_code, r['Content-Security-Policy']), (200, 'sandbox'))

    def test_accepted_bills_are_locked_for_staff_and_fill_the_register(self):
        bill = self.submit().data
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f"/api/finance/bills/{bill['id']}/accept/", {}, format='json').data['status'], 'accepted')
        r = self.client.post('/api/finance/bills/', {'kind': 'sales', 'bill_number': 'S-1', 'bill_date': '2026-11-22',
                                                     'party_name': 'Client', 'taxable_amount': '5000.00'}, format='multipart')
        self.assertEqual((r.status_code, r.data['status']), (201, 'accepted'))
        reg = self.client.get('/api/finance/bills/register/', {'fy': '2083/84'}).data
        self.assertEqual(reg['totals']['purchase']['vat'], '130.00')
        self.assertEqual(reg['totals']['sales']['vat'], '650.00')
        self.assertEqual(reg['totals']['vat_payable'], '520.00')
        csv = self.client.get('/api/finance/export/', {'what': 'purchase_register', 'type': 'csv', 'fy': '2083/84'}).content.decode()
        self.assertIn('B-101', csv)
        self.assertIn('600000001', csv)
        import io
        import zipfile
        pack = self.client.get('/api/finance/export/audit-pack/', {'fy': '2083/84'})
        names = zipfile.ZipFile(io.BytesIO(b''.join(pack.streaming_content))).namelist()
        self.assertIn('bills/purchase/2026-11-20 purchase-bill-B-101.png', names)
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.patch(f"/api/finance/my-bills/{bill['id']}/", {'party_name': 'x'}, format='multipart').status_code, 400)
        self.assertEqual(self.client.delete(f"/api/finance/my-bills/{bill['id']}/").status_code, 400)

    def test_resubmitting_a_rejected_bill_reopens_it(self):
        bill = self.submit().data
        Bill.objects.filter(pk=bill['id']).update(status='rejected', review_note='blurry')
        r = self.client.patch(f"/api/finance/my-bills/{bill['id']}/", {'file': photo('sharper.png')}, format='multipart')
        self.assertEqual((r.data['status'], r.data['review_note']), ('submitted', ''))

    def test_no_self_review_and_vat_cannot_exceed_taxable(self):
        self.client.force_authenticate(self.hr)
        r = self.client.post('/api/finance/my-bills/', {'bill_number': 'H-1', 'bill_date': '2026-11-20', 'party_name': 'Shop',
                                                         'taxable_amount': '100', 'in_company_name': 'true', 'file': photo()}, format='multipart')
        self.assertEqual(self.client.post(f"/api/finance/bills/{r.data['id']}/accept/", {}, format='json').status_code, 403)
        r = self.client.post('/api/finance/bills/', {'bill_number': 'X', 'bill_date': '2026-11-20', 'party_name': 'Shop',
                                                     'taxable_amount': '100', 'vat_amount': '200'}, format='multipart')
        self.assertIn('vat_amount', r.data)
        self.assertEqual(Decimal(Bill.objects.get(bill_number='H-1').vat_amount), Decimal('13.00'))
