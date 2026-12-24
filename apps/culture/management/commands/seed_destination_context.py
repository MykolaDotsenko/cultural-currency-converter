from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.countries.models import Country, Currency
from apps.culture.city_seed import (
    seed_curated_city_prices_wave1,
    seed_curated_city_prices_wave2,
    seed_curated_city_prices_wave3,
    seed_curated_city_prices_wave4,
    seed_curated_city_prices_wave5,
    seed_curated_city_prices_wave6,
    seed_curated_city_prices_wave7,
)
from apps.culture.economic_seed import seed_official_figures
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
        wave_one_created, wave_one_existing = seed_curated_city_prices_wave1()
        wave_two_created, wave_two_existing = seed_curated_city_prices_wave2()
        wave_three_created, wave_three_existing = seed_curated_city_prices_wave3()
        wave_four_created, wave_four_existing = seed_curated_city_prices_wave4()
        wave_five_created, wave_five_existing = seed_curated_city_prices_wave5()
        wave_six_created, wave_six_existing = seed_curated_city_prices_wave6()
        wave_seven_created, wave_seven_existing = seed_curated_city_prices_wave7()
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
                "City price wave 1 is ready: "
                f"created={wave_one_created}, existing={wave_one_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 2 is ready: "
                f"created={wave_two_created}, existing={wave_two_existing}."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 3 (official transit only) is ready: "
                f"created={wave_three_created}, existing={wave_three_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 4 (Paris) is ready: "
                f"created={wave_four_created}, existing={wave_four_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 5 is ready: "
                f"created={wave_five_created}, existing={wave_five_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 6 is ready: "
                f"created={wave_six_created}, existing={wave_six_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "City price wave 7 (Kyiv) is ready: "
                f"created={wave_seven_created}, existing={wave_seven_existing}."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Reviewed payment guidance is ready: "
                f"created={payment_created}, existing={payment_existing}."
            )
        )
