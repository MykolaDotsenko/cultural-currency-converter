from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.countries.models import Country, Currency
from apps.culture.economic_seed import seed_official_figures
from apps.culture.everyday_prices import load_everyday_prices
from apps.culture.payment_seed import PAYMENT_PROFILE_COUNTRIES, seed_reviewed_payment_profiles
from apps.culture.public_holidays import load_public_holidays
from apps.culture.seed import seed_demo_destination_context
from apps.culture.visitor_prices import load_visitor_prices

_REQUIRED_COUNTRIES = PAYMENT_PROFILE_COUNTRIES | {"JP", "NZ"}
_REQUIRED_CURRENCIES = frozenset(
    {"JPY", "EUR", "SEK", "DKK", "NOK", "SGD", "CAD", "NZD", "CHF", "PLN", "USD", "GBP", "AUD"}
    | {"CZK", "TRY", "KRW", "THB", "AED", "CNY", "INR", "IDR", "MXN", "BRL", "ZAR", "UAH"}
)


class Command(BaseCommand):
    help = "Create sourced destination context and the reviewed city-price dataset."

    @transaction.atomic
    def handle(self, *args, **options):
        countries = set(
            Country.objects.filter(iso2__in=_REQUIRED_COUNTRIES).values_list("iso2", flat=True)
        )
        currencies = set(
            Currency.objects.filter(code__in=_REQUIRED_CURRENCIES).values_list("code", flat=True)
        )
        if countries != _REQUIRED_COUNTRIES or currencies != _REQUIRED_CURRENCIES:
            raise CommandError(
                "Required country/currency reference data is missing. "
                "Run seed_reference_data first."
            )

        context_created, context_existing = seed_demo_destination_context()
        everyday = load_everyday_prices()
        visitor_created, visitor_existing = load_visitor_prices()
        payment_created, payment_existing = seed_reviewed_payment_profiles()
        holidays = load_public_holidays()
        figures_created, figures_existing = seed_official_figures()
        self.stdout.write(
            self.style.SUCCESS(
                "Public holidays are ready: "
                f"created={holidays.created}, existing={holidays.updated}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Everyday prices are ready: "
                f"created={everyday.created}, existing={everyday.existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Museum, taxi and hotel prices are ready: "
                f"created={visitor_created}, existing={visitor_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Official figures are ready: "
                f"created={figures_created}, existing={figures_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Destination context is ready: "
                f"created={context_created}, existing={context_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Reviewed payment guidance is ready: "
                f"created={payment_created}, existing={payment_existing}."
            )
        )
