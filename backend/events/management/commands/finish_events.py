from django.core.management.base import BaseCommand

from events.services import finish_ended


class Command(BaseCommand):
    help = "Kończy opublikowane akcje, których termin minął."

    def handle(self, *args, **options):
        self.stdout.write(f"Zakończone akcje: {finish_ended()}")
