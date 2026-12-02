from rest_framework.test import APITestCase

from apps.users.models import User


class TodoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.me = User.objects.create_user(username='me', email='me@todo.test', password='x', role='employee')
        cls.you = User.objects.create_user(username='you', email='you@todo.test', password='x', role='employee')
        cls.guest = User.objects.create_user(username='g', email='g@todo.test', password='x', role='guest')

    def setUp(self):
        self.client.force_authenticate(self.me)

    def add(self, text):
        r = self.client.post('/api/todos/', {'text': text}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def test_newest_first_done_last_and_private(self):
        a, b = self.add('Call the bank'), self.add('  Renew   domain ')
        self.assertEqual(b['text'], 'Renew domain')
        r = self.client.patch(f"/api/todos/{b['id']}/", {'done': True}, format='json')
        self.assertIsNotNone(r.data['done_at'])
        self.assertEqual([t['id'] for t in self.client.get('/api/todos/').data], [a['id'], b['id']])
        self.assertEqual(self.client.get('/api/dashboard/').data['todos'][0]['id'], a['id'])
        self.assertEqual(self.client.get('/api/nav-counts/').data['open_todos'], 1)
        self.client.force_authenticate(self.you)
        self.assertEqual(self.client.get('/api/todos/').data, [])
        self.assertEqual(self.client.patch(f"/api/todos/{a['id']}/", {'done': True}, format='json').status_code, 404)

    def test_reorder_and_clear_done(self):
        a, b, c = self.add('a'), self.add('b'), self.add('c')
        self.client.post('/api/todos/reorder/', {'ids': [a['id'], b['id'], c['id'], 99999]}, format='json')
        self.assertEqual([t['text'] for t in self.client.get('/api/todos/').data], ['a', 'b', 'c'])
        self.client.patch(f"/api/todos/{b['id']}/", {'done': True}, format='json')
        self.assertEqual(self.client.post('/api/todos/clear-done/').data, {'deleted': 1})
        self.assertIn('text', self.client.post('/api/todos/', {'text': '   '}, format='json').data)

    def test_staff_only(self):
        self.client.force_authenticate(self.guest)
        self.assertEqual(self.client.get('/api/todos/').status_code, 403)
