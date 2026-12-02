from django.core.management.base import BaseCommand

from apps.ai import runner


class Command(BaseCommand):
    help = 'Run one chat turn or agent session with the claude CLI (started by apps.ai.runner.launch).'

    def add_arguments(self, parser):
        parser.add_argument('kind', choices=['chat', 'agent'])
        parser.add_argument('pk', type=int)

    def handle(self, *args, kind, pk, **options):
        (runner.run_chat if kind == 'chat' else runner.run_agent)(pk)
