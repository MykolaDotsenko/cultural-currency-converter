from django.core.management.base import BaseCommand

from apps.culture.visitor_prices import load_visitor_prices


class Command(BaseCommand):
    help = "Load the museum, taxi and hotel prices that come with this release."

    def handle(self, *args, **options):
        created, existing = load_visitor_prices()
        self.stdout.write(
            self.style.SUCCESS(f"Visitor prices are ready: created={created}, existing={existing}.")
        )
