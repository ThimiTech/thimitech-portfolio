from django.core.management.base import BaseCommand

from apps.ai.mcp import serve


class Command(BaseCommand):
    help = "Serve Claude's workspace tools over MCP on stdio (started by the claude CLI, not by hand)."

    def add_arguments(self, parser):
        parser.add_argument('token')

    def handle(self, *args, token, **options):
        serve(token)
