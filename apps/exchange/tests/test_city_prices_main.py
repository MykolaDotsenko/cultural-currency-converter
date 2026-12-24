"""A country chosen without a city opens on its main city, not on the first by name."""

from __future__ import annotations

from datetime import date
from io import StringIO

import pytest
from django.core.management import call_command

from apps.exchange.city_prices import city_for_country, priced_cities, resolve_city_token


@pytest.mark.django_db
def test_japan_opens_on_tokyo_and_every_city_can_be_chosen():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())

    cities = priced_cities(as_of=date(2026, 12, 24))

    assert {"JP:kyoto", "JP:osaka", "JP:tokyo"} <= set(cities)
    assert city_for_country(cities, "jp") == "JP:tokyo"
    assert resolve_city_token(cities, "JP") == "JP:tokyo"
    assert resolve_city_token(cities, "JP:kyoto") == "JP:kyoto"
    # Without the main city another one still opens.
    del cities["JP:tokyo"]
    assert city_for_country(cities, "JP") == "JP:fukuoka"
