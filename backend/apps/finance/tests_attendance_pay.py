"""Salary from attendance: absent days and unpaid leave reduce pay; paid leave, weekends and holidays don't; late is shown only."""
import datetime
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.attendance.models import AttendanceRecord
from apps.calendar_app.models import Holiday
from apps.leave.models import LeaveRequest, LeaveType
from apps.org.models import Organization
from apps.users.models import User

from .models import Payslip, SalaryStructure
from .services import attendance_days

OCT = datetime.date(2026, 10, 1)  # Thursday; Saturdays 3, 10, 17, 24, 31


def mk(email, role):
    return User.objects.create_user(username=email.split('@')[0], email=email, password='x', role=role, first_name=email[:3])


def at(day, hour=9):
    return timezone.make_aware(datetime.datetime.combine(day, datetime.time(hour, 0)))


class AttendancePayTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.load()
        org.weekend_days = [5]
        org.save()
        cls.hr = mk('hr@att-pay.test', 'hr_admin')
        cls.emp = mk('emp@att-pay.test', 'employee')
        cls.paid_type = LeaveType.objects.create(name='Annual', code='annual', annual_quota=12, is_paid=True)
        cls.unpaid_type = LeaveType.objects.create(name='Unpaid', code='unpaid', annual_quota=0, is_paid=False)
        Holiday.objects.create(name='Test holiday', date=datetime.date(2026, 10, 21))
        cls.salary = SalaryStructure.objects.create(employee=cls.emp, basic=Decimal('25000'), allowances=Decimal('1000'),
                                                    effective_from=datetime.date(2026, 1, 1))
        # 31 days - 5 Saturdays - 1 holiday = 25 working days. Work all of them except the days set up below.
        skip = {datetime.date(2026, 10, d) for d in (5, 6, 7, 8, 9, 12, 13)}
        d = OCT
        while d.month == 10:
            if d.weekday() != 5 and d != datetime.date(2026, 10, 21) and d not in skip:
                late = d in (datetime.date(2026, 10, 14), datetime.date(2026, 10, 15))
                AttendanceRecord.objects.create(user=cls.emp, date=d, check_in=at(d, 11 if late else 9),
                                                status='late' if late else 'present')
            d += datetime.timedelta(days=1)
        AttendanceRecord.objects.create(user=cls.emp, date=datetime.date(2026, 10, 5), status='absent', source='system')
        # 6th: nothing recorded at all -> absent. 7th-8th: paid leave. 9th: unpaid leave. 12th: half-day unpaid, no check-in.
        # 13th: half-day paid leave and worked the other half.
        leave = lambda t, s, e, half=False: LeaveRequest.objects.create(  # noqa: E731
            user=cls.emp, leave_type=t, start_date=s, end_date=e, half_day=half, reason='x', status='approved')
        leave(cls.paid_type, datetime.date(2026, 10, 7), datetime.date(2026, 10, 8))
        leave(cls.unpaid_type, datetime.date(2026, 10, 9), datetime.date(2026, 10, 9))
        leave(cls.unpaid_type, datetime.date(2026, 10, 12), datetime.date(2026, 10, 12), half=True)
        leave(cls.paid_type, datetime.date(2026, 10, 13), datetime.date(2026, 10, 13), half=True)
        AttendanceRecord.objects.create(user=cls.emp, date=datetime.date(2026, 10, 13), check_in=at(datetime.date(2026, 10, 13), 14), status='present')

    def test_day_counts(self):
        d = attendance_days(self.emp, OCT)
        self.assertEqual(d['working_days'], 25)
        self.assertEqual(d['absent'], Decimal('2.5'))  # 5th, 6th, other half of the 12th
        self.assertEqual(d['unpaid_leave'], Decimal('1.5'))  # 9th + half of the 12th
        self.assertEqual(d['paid_leave'], Decimal('2.5'))
        self.assertEqual(d['late'], 2)
        self.assertEqual(d['days_worked'], Decimal('21'))

    def test_join_date_mid_month(self):
        self.emp.profile.join_date = datetime.date(2026, 10, 12)
        self.emp.profile.save()
        d = attendance_days(self.emp, OCT)
        # 1st-11th: 9 working days (Saturdays 3 and 10 off) before joining; the 5th-9th no longer count against pay.
        self.assertEqual((d['before_joining'], d['absent'], d['unpaid_leave']), (9, Decimal('0.5'), Decimal('0.5')))
        self.assertEqual(d['days_worked'], Decimal('15'))

    def test_generate_month_from_attendance_prorates_and_snapshots(self):
        self.client.force_authenticate(self.hr)
        r = self.client.post('/api/finance/payslips/generate-month/', {'period': '2026-10-01', 'from_attendance': True}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        slip = Payslip.objects.get(employee=self.emp, period=OCT)
        self.assertEqual((slip.working_days, slip.days_worked), (25, Decimal('21.0')))
        self.assertEqual(slip.earned, Decimal('21840.00'))  # 26,000 x 21 / 25
        self.assertEqual(slip.tds, Decimal('218.40'))  # 1% SST on what was earned
        self.assertEqual(slip.attendance['late'], 2)
        data = self.client.get(f'/api/finance/payslips/{slip.pk}/').data
        self.assertEqual(data['days_worked'], 21.0)
        self.assertEqual(data['attendance']['absent'], 2.5)

    def test_without_the_flag_nothing_changes(self):
        self.client.force_authenticate(self.hr)
        self.client.post('/api/finance/payslips/generate-month/', {'period': '2026-10-01'}, format='json')
        slip = Payslip.objects.get(employee=self.emp, period=OCT)
        self.assertEqual((slip.working_days, slip.days_worked, slip.attendance), (None, None, {}))

    def test_preview_and_recalculate_a_draft(self):
        self.client.force_authenticate(self.hr)
        rows = self.client.get('/api/finance/payslips/attendance/', {'period': '2026-10-01'}).data['rows']
        row = next(r for r in rows if r['employee'] == self.emp.pk)
        self.assertEqual((row['days_worked'], row['earned']), (21.0, '21840.00'))
        self.client.post('/api/finance/payslips/generate-month/', {'period': '2026-10-01'}, format='json')
        slip = Payslip.objects.get(employee=self.emp, period=OCT)
        r = self.client.post(f'/api/finance/payslips/{slip.pk}/recalculate-attendance/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['earned'], '21840.00')
        slip.status = 'issued'
        slip.save()
        self.assertEqual(self.client.post(f'/api/finance/payslips/{slip.pk}/recalculate-attendance/').status_code, 400)

    def test_preview_is_finance_only(self):
        self.client.force_authenticate(self.emp)
        self.assertEqual(self.client.get('/api/finance/payslips/attendance/', {'period': '2026-10-01'}).status_code, 403)


class ReopenTests(APITestCase):
    def test_reopen_issued_for_correction_only(self):
        hr, emp = mk('hr@reopen.test', 'hr_admin'), mk('emp@reopen.test', 'employee')
        slip = Payslip.objects.create(employee=emp, period=OCT, basic=Decimal('1000'), status='issued', created_by=hr)
        self.client.force_authenticate(hr)
        url = f'/api/finance/payslips/{slip.pk}/'
        r = self.client.post(url + 'reopen/')
        self.assertEqual((r.status_code, r.data['status']), (200, 'draft'))
        self.assertEqual(self.client.patch(url, {'bonus': '500.00'}, format='json').status_code, 200)
        self.assertEqual(self.client.post(url + 'reopen/').status_code, 400)
        Payslip.objects.filter(pk=slip.pk).update(status='paid')
        self.assertEqual(self.client.post(url + 'reopen/').status_code, 400)
        own = Payslip.objects.create(employee=hr, period=OCT, basic=Decimal('1000'), status='issued', created_by=emp)
        self.assertEqual(self.client.post(f'/api/finance/payslips/{own.pk}/reopen/').status_code, 403)
