"""Per-person month sheet: attendance edits by HR, the pay preview, and the salary payment log."""
import datetime
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.attendance.models import AttendanceRecord
from apps.org.models import Organization
from apps.users.models import User

from .models import Account, Payslip, SalaryPayment, SalaryStructure, Transaction

NOV = datetime.date(2025, 11, 1)  # a past month: every working day without a record counts as absent


def mk(email, role):
    return User.objects.create_user(username=email.split('@')[0], email=email, password='x', role=role, first_name=email[:3])


class MonthSheetTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.load()
        org.weekend_days = [5]
        org.save()
        cls.hr = mk('hr@sheet.test', 'hr_admin')
        cls.acct = mk('acct@sheet.test', 'accountant')
        cls.mgr = mk('mgr@sheet.test', 'manager')
        cls.emp = mk('emp@sheet.test', 'employee')
        cls.salary = SalaryStructure.objects.create(employee=cls.emp, basic=Decimal('30000'), allowances=Decimal('0'),
                                                    effective_from=datetime.date(2025, 1, 1))
        d = NOV
        while d.month == 11:  # present every working day
            if d.weekday() != 5:
                AttendanceRecord.objects.create(user=cls.emp, date=d, status='present', source='hr')
            d += datetime.timedelta(days=1)

    def month(self, who=None):
        self.client.force_authenticate(who or self.hr)
        r = self.client.get('/api/finance/payslips/month/', {'employee': self.emp.pk, 'period': NOV.isoformat()})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    # ---- attendance

    def test_person_month_and_edit_cycle(self):
        self.client.force_authenticate(self.hr)
        r = self.client.get('/api/attendance/person/', {'user': self.emp.pk, 'month': '2025-11'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data['can_edit'])
        self.assertEqual(r.data['summary']['present'], 25)  # 30 days - 5 Saturdays
        rec = AttendanceRecord.objects.get(user=self.emp, date=datetime.date(2025, 11, 3))
        self.assertEqual(self.client.patch(f'/api/attendance/records/{rec.pk}/', {'status': 'absent'}).status_code, 200)
        self.assertEqual(self.month()['preview']['absent'], 1.0)
        # Clearing a past working day hands it back to the rules: still absent (nothing recorded).
        self.assertEqual(self.client.delete(f'/api/attendance/records/{rec.pk}/').status_code, 204)
        r = self.client.get('/api/attendance/person/', {'user': self.emp.pk, 'month': '2025-11'})
        self.assertEqual(next(d for d in r.data['days'] if d['date'] == rec.date)['status'], 'absent')

    def test_person_scope(self):
        self.client.force_authenticate(self.mgr)  # manages no department
        self.assertEqual(self.client.get('/api/attendance/person/', {'user': self.emp.pk}).status_code, 404)
        self.client.force_authenticate(self.acct)  # finance reads everyone, edits nothing
        r = self.client.get('/api/attendance/person/', {'user': self.emp.pk})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data['can_edit'])
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.get('/api/attendance/person/', {'user': self.emp.pk}).status_code, 403)

    def test_cannot_clear_own_record(self):
        rec = AttendanceRecord.objects.create(user=self.hr, date=NOV, status='present')
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.delete(f'/api/attendance/records/{rec.pk}/').status_code, 403)

    # ---- pay

    def test_preview_follows_attendance(self):
        data = self.month()
        self.assertTrue(data['salary_effective'])
        self.assertIsNone(data['payslip'])
        self.assertEqual(data['preview']['earned'], '30000.00')
        self.assertEqual(data['preview']['net'], '29700.00')  # 1% SST
        AttendanceRecord.objects.filter(user=self.emp, date__in=[datetime.date(2025, 11, 3), datetime.date(2025, 11, 4)]).update(status='absent')
        self.assertEqual(self.month()['preview']['earned'], '27600.00')  # 23 of 25 days

    def test_payments_partial_then_full(self):
        self.client.force_authenticate(self.hr)
        slip = self.client.post('/api/finance/payslips/generate/', {'salary': self.salary.pk, 'period': NOV, 'from_attendance': True}).data
        self.assertEqual(slip['status'], 'draft')
        url = '/api/finance/salary-payments/'
        r = self.client.post(url, {'payslip': slip['id'], 'amount': '10000', 'paid_on': '2025-11-20', 'method': 'cash'})
        self.assertEqual(r.status_code, 201, r.data)
        s = self.month()['payslip']
        self.assertEqual((s['status'], s['paid_amount'], s['balance']), ('issued', '10000.00', '19700.00'))  # issued by the payment
        self.assertEqual(self.client.post(url, {'payslip': slip['id'], 'amount': '20000', 'paid_on': '2025-12-01'}).status_code, 400)
        self.assertEqual(self.client.post(url, {'payslip': slip['id'], 'amount': '100', 'paid_on': '2999-01-01'}).status_code, 400)
        self.assertEqual(self.client.post(f'/api/finance/payslips/{slip["id"]}/reopen/').status_code, 400)
        self.assertEqual(self.client.post(f'/api/finance/payslips/{slip["id"]}/void/').status_code, 400)
        r = self.client.post(url, {'payslip': slip['id'], 'amount': '19700', 'paid_on': '2025-12-01', 'reference': 'NIC-123'})
        self.assertEqual(r.status_code, 201)
        s = self.month()['payslip']
        self.assertEqual((s['status'], s['balance'], len(s['payments'])), ('paid', '0.00', 2))
        self.assertEqual(s['payment_reference'], 'NIC-123')
        # Removing a payment (a mistake) re-opens the balance.
        self.assertEqual(self.client.delete(f'{url}{r.data["id"]}/').status_code, 204)
        s = self.month()['payslip']
        self.assertEqual((s['status'], s['balance']), ('issued', '19700.00'))
        # The employee sees the payments on their own slip.
        self.client.force_authenticate(self.emp)
        mine = self.client.get(f'/api/finance/my-payslips/{slip["id"]}/').data
        self.assertEqual((mine['paid_amount'], mine['payments'][0]['method']), ('10000.00', 'Cash'))

    def test_mark_paid_logs_the_rest(self):
        self.client.force_authenticate(self.hr)
        slip = self.client.post('/api/finance/payslips/generate/', {'salary': self.salary.pk, 'period': NOV}).data
        self.client.post(f'/api/finance/payslips/{slip["id"]}/issue/')
        self.client.post('/api/finance/salary-payments/', {'payslip': slip['id'], 'amount': '5000', 'paid_on': '2025-11-15'})
        r = self.client.post(f'/api/finance/payslips/{slip["id"]}/mark-paid/', {'payment_reference': 'bank'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(sorted(SalaryPayment.objects.filter(payslip_id=slip['id']).values_list('amount', flat=True)),
                         [Decimal('5000'), Decimal('24700')])

    def test_payment_links_bank_line(self):
        acc = Account.objects.create(name='Bank', opening_date=datetime.date(2025, 1, 1))
        txn = Transaction.objects.create(account=acc, date=datetime.date(2025, 12, 1), description='Salary', debit=Decimal('29700'),
                                         created_by=self.hr)
        self.client.force_authenticate(self.hr)
        slip = self.client.post('/api/finance/payslips/generate/', {'salary': self.salary.pk, 'period': NOV}).data
        r = self.client.post('/api/finance/salary-payments/', {'payslip': slip['id'], 'amount': '29700', 'paid_on': '2025-12-01',
                                                               'transaction': txn.pk})
        self.assertEqual(r.status_code, 201, r.data)
        txn.refresh_from_db()
        self.assertEqual((txn.payslip_id, txn.employee_id), (slip['id'], self.emp.pk))
        self.assertEqual(Payslip.objects.get(pk=slip['id']).status, 'paid')

    def test_no_paying_yourself(self):
        sal = SalaryStructure.objects.create(employee=self.hr, basic=Decimal('50000'), effective_from=datetime.date(2025, 1, 1))
        slip = Payslip.objects.create(employee=self.hr, period=NOV, basic=sal.basic, created_by=self.acct)
        self.client.force_authenticate(self.hr)
        r = self.client.post('/api/finance/salary-payments/', {'payslip': slip.pk, 'amount': '100', 'paid_on': timezone.localdate()})
        self.assertEqual(r.status_code, 403)
        r = self.client.get('/api/finance/payslips/month/', {'employee': self.hr.pk, 'period': NOV.isoformat()})
        self.assertFalse(r.data['can_manage'])
        self.assertTrue(self.month()['can_manage'])
