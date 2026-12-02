from django.core.management.base import BaseCommand

from apps.ai import deploys


class Command(BaseCommand):
    help = 'Run one ship/deploy/restart through proj (started by apps.ai.deploys.launch).'

    def add_arguments(self, parser):
        parser.add_argument('pk', type=int)

    def handle(self, *args, pk, **options):
        deploys.execute(pk)
