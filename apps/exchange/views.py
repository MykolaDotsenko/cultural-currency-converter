from __future__ import annotations

from django.http import HttpRequest, HttpResponse

from apps.exchange.ai.contextual import build_contextual_explanation_service
from apps.exchange.ai.service import build_runtime_explanation_service
from apps.exchange.services import (
    compare_historical_to_latest,
    get_rate_series,
    quote_conversion,
)
from apps.exchange.web.ask import ask_view
from apps.exchange.web.bill import bill_to_show_view, bill_view
from apps.exchange.web.budget import budget_interpretation_view
from apps.exchange.web.comparison import destination_comparison_view
from apps.exchange.web.contextual_explanation import (
    budget_explanation_view,
    comparison_explanation_view,
)
from apps.exchange.web.converter import converter_view
from apps.exchange.web.culture_window import culture_window_view
from apps.exchange.web.destination import destination_mode_view
from apps.exchange.web.enough import enough_picture_view, enough_view
from apps.exchange.web.explanation import conversion_explanation_view
from apps.exchange.web.further import cash_view, further_view
from apps.exchange.web.gateways import (
    build_historical_quote_gateway,
    build_historical_series_gateway,
    build_latest_quote_gateway,
    build_rate_provider,
)
from apps.exchange.web.historical_rate import (
    historical_file_view,
    historical_rate_view,
    historical_table_view,
)
from apps.exchange.web.history import historical_series_view
from apps.exchange.web.how_it_works import how_it_works_view
from apps.exchange.web.live_rate import live_rate_view
from apps.exchange.web.money_feel import money_feel_picture_view, money_feel_view
from apps.exchange.web.pair import currency_pair_picture_view, currency_pair_view
from apps.exchange.web.payment_estimate import payment_estimate_view
from apps.exchange.web.picker import picker_options_view
from apps.exchange.web.place_preview import place_preview_view
from apps.exchange.web.places_share import (
    places_share_card_picture_view,
    places_share_card_view,
)
from apps.exchange.web.pocket_guide import pocket_guide_view
from apps.exchange.web.price_check import price_check_photo_view, price_check_view
from apps.exchange.web.quick_phrase import quick_phrase_view
from apps.exchange.web.same_amount import same_amount_destinations_view
from apps.exchange.web.share import (
    conversion_share_card_picture_view,
    conversion_share_card_view,
)
from apps.exchange.web.shopping import shopping_calculation_view
from apps.exchange.web.thing_prices import prices_view, thing_prices_view
from apps.exchange.web.usual_day import (
    save_usual_day_view,
    usual_day_picture_view,
    usual_day_view,
)
from apps.exchange.web.wallet import wallet_picture_view, wallet_view
from apps.exchange.web.working_time import working_time_view
from apps.travel.history import record_recent_conversion
from apps.travel.queries import is_user_favourite


def converter(request: HttpRequest, *, historical: bool = False) -> HttpResponse:
    """Compatibility façade for the main converter endpoint and its patch seams."""

    return converter_view(
        request,
        latest_gateway_factory=build_latest_quote_gateway,
        historical_gateway_factory=build_historical_quote_gateway,
        series_gateway_factory=build_historical_series_gateway,
        historical=historical,
        record_recent_conversion_fn=record_recent_conversion,
        is_user_favourite_fn=is_user_favourite,
    )


def live_rate(request: HttpRequest) -> HttpResponse:
    return live_rate_view(request, build_gateway=build_latest_quote_gateway)


def culture_window(request: HttpRequest) -> HttpResponse:
    return culture_window_view(request, build_gateway=build_latest_quote_gateway)


def historical_rates(request: HttpRequest) -> HttpResponse:
    """The same converter, opened at its second door."""

    return converter(request, historical=True)


def historical_rate(request: HttpRequest) -> HttpResponse:
    return historical_rate_view(
        request,
        build_series=build_historical_series_gateway,
        build_latest=build_latest_quote_gateway,
    )


def historical_rates_file(request: HttpRequest) -> HttpResponse:
    return historical_file_view(request, build_series=build_historical_series_gateway)


def historical_rates_table(request: HttpRequest) -> HttpResponse:
    return historical_table_view(request, build_provider=build_rate_provider)


def prices(request: HttpRequest) -> HttpResponse:
    return prices_view(request)


def thing_prices(request: HttpRequest, thing: str) -> HttpResponse:
    return thing_prices_view(request, thing, latest_gateway_factory=build_latest_quote_gateway)


def quick_phrase(request: HttpRequest) -> HttpResponse:
    return quick_phrase_view(request, latest_gateway_factory=build_latest_quote_gateway)


def place_preview(request: HttpRequest) -> HttpResponse:
    return place_preview_view(request)


def destination_mode(request: HttpRequest) -> HttpResponse:
    return destination_mode_view(request)


def destination_comparison(request: HttpRequest) -> HttpResponse:
    return destination_comparison_view(
        request,
        latest_gateway_factory=build_latest_quote_gateway,
    )


def same_amount_destinations(request: HttpRequest) -> HttpResponse:
    return same_amount_destinations_view(
        request,
        latest_gateway_factory=build_latest_quote_gateway,
    )


def is_it_enough(request: HttpRequest) -> HttpResponse:
    return enough_view(request, latest_gateway_factory=build_latest_quote_gateway)


def is_it_enough_picture(request: HttpRequest) -> HttpResponse:
    return enough_picture_view(request, latest_gateway_factory=build_latest_quote_gateway)


def ask(request: HttpRequest) -> HttpResponse:
    return ask_view(request, latest_gateway_factory=build_latest_quote_gateway)


def where_further(request: HttpRequest) -> HttpResponse:
    return further_view(request, latest_gateway_factory=build_latest_quote_gateway)


def where_dearer(request: HttpRequest) -> HttpResponse:
    return further_view(request, latest_gateway_factory=build_latest_quote_gateway, dearer=True)


def where_cash(request: HttpRequest) -> HttpResponse:
    return cash_view(request)


def where_working_time(request: HttpRequest) -> HttpResponse:
    return working_time_view(request)


def price_check(request: HttpRequest) -> HttpResponse:
    return price_check_view(request, latest_gateway_factory=build_latest_quote_gateway)


def price_check_photo(request: HttpRequest) -> HttpResponse:
    return price_check_photo_view(request)


def usual_day(request: HttpRequest) -> HttpResponse:
    return usual_day_view(request, latest_gateway_factory=build_latest_quote_gateway)


def usual_day_picture(request: HttpRequest) -> HttpResponse:
    return usual_day_picture_view(request, latest_gateway_factory=build_latest_quote_gateway)


def save_usual_day(request: HttpRequest) -> HttpResponse:
    return save_usual_day_view(request)


def how_it_works(request: HttpRequest) -> HttpResponse:
    return how_it_works_view(request, latest_gateway_factory=build_latest_quote_gateway)


def bill(request: HttpRequest) -> HttpResponse:
    return bill_view(request, latest_gateway_factory=build_latest_quote_gateway)


def bill_to_show(request: HttpRequest) -> HttpResponse:
    return bill_to_show_view(request, latest_gateway_factory=build_latest_quote_gateway)


def wallet(request: HttpRequest) -> HttpResponse:
    return wallet_view(request, latest_gateway_factory=build_latest_quote_gateway)


def wallet_picture(request: HttpRequest) -> HttpResponse:
    return wallet_picture_view(request, latest_gateway_factory=build_latest_quote_gateway)


def money_feel(request: HttpRequest) -> HttpResponse:
    return money_feel_view(request, latest_gateway_factory=build_latest_quote_gateway)


def money_feel_picture(request: HttpRequest) -> HttpResponse:
    return money_feel_picture_view(request, latest_gateway_factory=build_latest_quote_gateway)


def pocket_guide(request: HttpRequest, country_code: str, city_slug: str) -> HttpResponse:
    return pocket_guide_view(
        request, country_code, city_slug, latest_gateway_factory=build_latest_quote_gateway
    )


def currency_pair(request: HttpRequest, base: str, quote: str) -> HttpResponse:
    return currency_pair_view(
        request, base, quote, latest_gateway_factory=build_latest_quote_gateway
    )


def currency_pair_picture(request: HttpRequest, base: str, quote: str) -> HttpResponse:
    return currency_pair_picture_view(
        request, base, quote, latest_gateway_factory=build_latest_quote_gateway
    )


def picker_options(request: HttpRequest) -> HttpResponse:
    return picker_options_view(request)


def historical_series(request: HttpRequest) -> HttpResponse:
    """Compatibility façade for historical-series dependencies used by tests/tools."""

    return historical_series_view(
        request,
        series_gateway_factory=build_historical_series_gateway,
        latest_gateway_factory=build_latest_quote_gateway,
        historical_gateway_factory=build_historical_quote_gateway,
        get_rate_series_fn=get_rate_series,
        quote_conversion_fn=quote_conversion,
        compare_historical_to_latest_fn=compare_historical_to_latest,
    )


def shopping_calculation(request: HttpRequest) -> HttpResponse:
    return shopping_calculation_view(
        request,
        latest_gateway_factory=build_latest_quote_gateway,
    )


def payment_estimate(request: HttpRequest) -> HttpResponse:
    return payment_estimate_view(request)


def budget_interpretation(request: HttpRequest) -> HttpResponse:
    return budget_interpretation_view(request)


def budget_explanation(request: HttpRequest) -> HttpResponse:
    return budget_explanation_view(
        request,
        explanation_service_factory=build_contextual_explanation_service,
    )


def comparison_explanation(request: HttpRequest) -> HttpResponse:
    return comparison_explanation_view(
        request,
        explanation_service_factory=build_contextual_explanation_service,
    )


def conversion_explanation(request: HttpRequest) -> HttpResponse:
    return conversion_explanation_view(
        request,
        explanation_service_factory=build_runtime_explanation_service,
    )


def share_conversion_card(request: HttpRequest) -> HttpResponse:
    return conversion_share_card_view(request)


def share_places_card(request: HttpRequest) -> HttpResponse:
    return places_share_card_view(request)


def share_places_card_picture(request: HttpRequest) -> HttpResponse:
    return places_share_card_picture_view(request)


def share_conversion_card_picture(request: HttpRequest) -> HttpResponse:
    return conversion_share_card_picture_view(request)
