"""Project roles: head > lead developer > developer > viewer, set per project by its head."""
from rest_framework.test import APITestCase

from apps.ai.access import can_use_project, leads_any
from apps.audit.models import AuditLog
from apps.users.models import User

from .models import Project, ProjectMember


class ProjectRoleTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        def user(name, role='employee'):
            return User.objects.create_user(username=name, email=f'{name}@roles.test', password='test', role=role,
                                            first_name=name.title())
        cls.lead = user('lead', 'manager')
        cls.techlead = user('techlead')   # an employee company-wide, lead developer on this project
        cls.dev = user('dev')
        cls.viewer = user('viewer')
        cls.outsider = user('outsider')

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client

    def setUp(self):
        res = self.as_user(self.lead).post('/api/pm/projects/', {
            'name': 'Roles', 'key': 'ROLE', 'members': [self.techlead.pk, self.dev.pk, self.viewer.pk],
            'roles': {self.techlead.pk: 'lead_dev', self.viewer.pk: 'viewer'},
        }, format='json')
        self.assertEqual(res.status_code, 201, res.data)
        self.project = res.data
        self.pid = res.data['id']
        self.column = res.data['boards'][0]['columns'][0]['id']

    def roles(self, as_user=None):
        people = self.as_user(as_user or self.lead).get(f'/api/pm/projects/{self.pid}/').data['people']
        return {p['id']: p['role'] for p in people}

    def task(self, user, **extra):
        return self.as_user(user).post('/api/pm/tasks/', {'title': 'Ship it', 'column': self.column, **extra}, format='json')

    def test_roles_are_set_on_create_and_reported(self):
        self.assertEqual(self.roles(), {self.lead.pk: 'head', self.techlead.pk: 'lead_dev', self.dev.pk: 'developer',
                                        self.viewer.pk: 'viewer'})
        self.assertEqual(ProjectMember.objects.get(project_id=self.pid, user=self.lead).role, 'head')
        mine = self.as_user(self.techlead).get(f'/api/pm/projects/{self.pid}/').data
        self.assertEqual((mine['my_role'], mine['can_plan'], mine['can_manage']), ('lead_dev', True, False))
        mine = self.as_user(self.dev).get(f'/api/pm/projects/{self.pid}/').data
        self.assertEqual((mine['my_role'], mine['can_plan'], mine['can_manage']), ('developer', False, False))

    def test_lead_developer_runs_the_board(self):
        created = self.task(self.techlead, assignee=self.dev.pk)
        self.assertEqual(created.status_code, 201, created.data)
        url = f"/api/pm/tasks/{created.data['id']}/"
        self.assertEqual(self.client.patch(url, {'assignee': self.techlead.pk, 'priority': 'high'}, format='json').status_code, 200)
        other = self.task(self.techlead).data['id']
        self.assertEqual(self.client.post('/api/pm/tasks/reorder/', {'project': self.pid, 'ids': [other, created.data['id']]},
                                          format='json').status_code, 200)
        sprint = self.client.post('/api/pm/sprints/', {'project': self.pid, 'name': 'Sprint 1', 'start_date': '2026-12-07', 'end_date': '2026-12-20'}, format='json')
        self.assertEqual(sprint.status_code, 201, sprint.data)
        self.assertEqual(self.client.post(f"/api/pm/sprints/{sprint.data['id']}/start/").status_code, 200)
        self.assertEqual(self.client.post('/api/pm/milestones/', {'project': self.pid, 'title': 'Beta', 'due_date': '2026-12-31'}, format='json').status_code, 201)
        self.assertEqual(self.client.delete(f'/api/pm/tasks/{other}/').status_code, 204)
        # ...but not the project itself, its team or its workflow
        self.assertEqual(self.client.patch(f'/api/pm/projects/{self.pid}/', {'name': 'Mine now'}, format='json').status_code, 403)
        self.assertEqual(self.client.patch(f'/api/pm/projects/{self.pid}/', {'roles': {self.techlead.pk: 'head'}},
                                           format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/pm/boards/', {'project': self.pid, 'name': 'Ops'}, format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/pm/links/', {'project': self.pid, 'title': 'Site', 'url': 'https://x.test',
                                                             'public': True}, format='json').status_code, 400)

    def test_head_role_manages_the_project(self):
        res = self.as_user(self.lead).patch(f'/api/pm/projects/{self.pid}/', {'roles': {self.techlead.pk: 'head'}}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        res = self.as_user(self.techlead).patch(f'/api/pm/projects/{self.pid}/', {
            'name': 'Renamed', 'roles': {self.dev.pk: 'lead_dev'}}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.roles()[self.dev.pk], 'lead_dev')
        self.assertEqual(self.as_user(self.techlead).post('/api/pm/boards/', {'project': self.pid, 'name': 'Ops'},
                                                          format='json').status_code, 201)
        # a role change is audited with its value
        log = AuditLog.objects.filter(target_model='pm.projectmember', action='update').order_by('-id').first()
        self.assertIsNotNone(log)
        self.assertIn('lead_dev', str(log.diff['role']))

    def test_developer_moves_own_issues_only(self):
        mine = self.task(self.lead, assignee=self.dev.pk).data['id']
        theirs = self.task(self.lead, assignee=self.techlead.pk).data['id']
        done = self.project['boards'][0]['columns'][-1]['id']
        self.assertEqual(self.task(self.dev).status_code, 403)
        self.assertEqual(self.as_user(self.dev).patch(f'/api/pm/tasks/{mine}/', {'column': done}, format='json').status_code, 200)
        self.assertEqual(self.client.patch(f'/api/pm/tasks/{mine}/', {'title': 'x'}, format='json').status_code, 403)
        self.assertEqual(self.client.patch(f'/api/pm/tasks/{theirs}/', {'column': done}, format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/pm/notes/', {'project': self.pid, 'title': 'Plan', 'body': 'x'},
                                          format='json').status_code, 201)

    def test_viewer_reads_and_comments_only(self):
        self.assertEqual(self.task(self.lead, assignee=self.viewer.pk).status_code, 400)
        task = self.task(self.lead).data['id']
        self.as_user(self.viewer)
        self.assertEqual(self.client.get(f'/api/pm/tasks/?project={self.pid}').status_code, 200)
        self.assertEqual(self.client.post('/api/pm/comments/', {'task': task, 'body': 'Looks good'}, format='json').status_code, 201)
        self.assertEqual(self.client.post('/api/pm/notes/', {'project': self.pid, 'title': 'Mine', 'body': 'x'},
                                          format='json').status_code, 403)
        self.assertEqual(self.client.patch(f'/api/pm/tasks/{task}/', {'column': self.column}, format='json').status_code, 403)

    def test_role_rules(self):
        url = f'/api/pm/projects/{self.pid}/'
        self.as_user(self.lead)
        self.assertEqual(self.client.patch(url, {'roles': {self.lead.pk: 'developer'}}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'roles': {self.outsider.pk: 'head'}}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'roles': {self.dev.pk: 'owner'}}, format='json').status_code, 400)
        self.task(self.lead, assignee=self.dev.pk)
        self.assertEqual(self.client.patch(url, {'roles': {self.dev.pk: 'viewer'}}, format='json').status_code, 400)
        # adding a member and their role in one save; the lead stays even when left out of the list
        res = self.client.patch(url, {'members': [self.techlead.pk, self.dev.pk, self.viewer.pk, self.outsider.pk],
                                      'roles': {self.outsider.pk: 'lead_dev'}}, format='json')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.roles()[self.outsider.pk], 'lead_dev')
        self.assertIn(self.lead.pk, self.roles())

    def test_claude_access_follows_the_role(self):
        project = Project.objects.get(pk=self.pid)
        self.assertTrue(can_use_project(self.techlead, project))
        self.assertTrue(leads_any(self.techlead))
        self.assertFalse(can_use_project(self.dev, project))
        self.assertFalse(leads_any(self.dev))
