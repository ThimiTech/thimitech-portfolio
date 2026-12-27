import datetime
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.org.models import EmployeeProfile

from .models import AttendanceRecord
from .services import add_months, countdown

D = datetime.date


class CountdownTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='i', email='i@t.com', password='x-Pass-123', role='employee')

    def profile(self, **kw):
        EmployeeProfile.objects.filter(user=self.user).update(**kw)
        self.user = get_user_model().objects.get(pk=self.user.pk)

    def at(self, day):
        with mock.patch('apps.attendance.services.timezone.localdate', return_value=day):
            return countdown(self.user)

    def mark(self, status, *days):
        for d in days:
            AttendanceRecord.objects.create(user=self.user, date=d, status=status)

    def test_salary_counts_to_the_first_of_next_month(self):
        self.assertEqual(self.at(D(2026, 12, 27)), {'kind': 'salary', 'days': 5, 'date': D(2027, 1, 1)})
        self.assertEqual(self.at(D(2026, 12, 31))['days'], 1)
        self.assertEqual(self.at(D(2027, 1, 1))['days'], 31)

    def test_intern_counts_attended_days_without_saturdays(self):
        self.profile(employment_type='intern', join_date=D(2026, 9, 7))
        c = self.at(D(2026, 9, 7))
        self.assertEqual((c['total'], c['done'], c['days'], c['date']), (78, 0, 78, D(2026, 12, 6)))
        self.mark('present', D(2026, 9, 7), D(2026, 9, 12))  # the 12th is a Saturday: not counted
        self.mark('late', D(2026, 9, 8))
        self.mark('absent', D(2026, 9, 9))
        c = self.at(D(2026, 9, 9))
        self.assertEqual((c['done'], c['days'], c['date']), (2, 76, D(2026, 12, 7)))  # one absence, one day later

    def test_intern_finished_or_without_a_start_date(self):
        self.profile(employment_type='intern', join_date=None)
        self.assertIsNone(self.at(D(2026, 12, 27))['days'])
        self.profile(join_date=D(2026, 9, 7))
        days = [D(2026, 9, 7) + datetime.timedelta(days=i) for i in range(100)]
        self.mark('present', *[d for d in days if d.weekday() != 5])
        c = self.at(D(2026, 12, 27))
        self.assertEqual((c['days'], c['done'], c['date']), (0, 78, None))

    def test_add_months_clamps(self):
        self.assertEqual(add_months(D(2026, 11, 30), 3), D(2027, 2, 28))
