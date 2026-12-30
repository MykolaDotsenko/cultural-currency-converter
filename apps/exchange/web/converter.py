from __future__ import annotations

import logging
from collections.abc import Callable
from decimal import DecimalException
from functools import partial
from urllib.parse import urlencode

from django.conf import settings
from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse, QueryDict
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.countries.models import City, CountryCurrency, Currency, primary_currency_for
from apps.culture.currency_stories import SPOKEN_NAMES
from apps.culture.media import select_destination_media
from apps.culture.presentation import build_destination_context_component
from apps.culture.price_quality import MAX_PRICE_KINDS
from apps.culture.rate_teaser import build_rate_teaser, money_country
from apps.culture.services import build_destination_context
from apps.culture.trip_in_year_presentation import trip_in_year_link
from apps.exchange.application import (
    ConverterSubmissionCommand,
    ConverterSubmissionResult,
    run_converter_submission,
)
from apps.exchange.budget_presets import budget_presets_for_categories
from apps.exchange.cache import (
    HistoricalQuoteGateway,
    HistoricalSeriesGateway,
    LatestQuoteGateway,
)
from apps.exchange.domain import (
    HistoricalCoverageReason,
    HistoricalObservationUnavailable,
    HistoricalOutOfCoverage,
)
from apps.exchange.everyday_value import build_everyday_rows
from apps.exchange.fee_profiles import fee_profiles_for_pair
from apps.exchange.forms import BY_CURRENCY, RATE_MODE_HISTORICAL, CurrentConversionForm
from apps.exchange.pair_page import round_sum
from apps.exchange.presentation import build_converter_context
from apps.exchange.providers.base import (
    FxProviderError,
    FxProviderInvalidPayload,
    FxProviderUnavailable,
    FxProviderUnsupportedPair,
)
from apps.exchange.web.by_currency import (
    country_for_currency,
    with_countries,
    without_countries,
)
from apps.exchange.web.common import is_history_restore, is_htmx
from apps.exchange.web.culture_window import culture_links
from apps.exchange.web.enough import result_enough
from apps.exchange.web.historical_rate import opening_past, past_context
from apps.exchange.web.live_rate import (
    LiveRate,
    kept_rate,
    live_result,
    sum_size,
)
from apps.exchange.web.look_next import result_look_next
from apps.exchange.web.old_money import historical_way_out, old_money_notes
from apps.exchange.web.remembered import asked_here, read_last_pair, recall, remember_pair
from apps.exchange.web.usual_day import result_day
from apps.measurement.counting import note_conversion
from apps.travel.home import build_returning_trip_home

logger = logging.getLogger("cultural_currency.exchange")


def _loaded_pair_initial(query) -> dict[str, str]:
    initial = _default_initial()
    if choose := str(query.get("choose") or "")[:8]:
        initial["choose"] = choose

    for side in ("source", "destination"):
        currency_code = str(query.get(f"{side}_currency") or "").upper().strip()
        if not currency_code:
            continue
        if not Currency.objects.filter(code=currency_code, is_active=True).exists():
            continue

        initial[f"{side}_currency"] = currency_code
        country_code = str(query.get(f"{side}_country") or "").upper().strip()
        if not country_code:
            initial[f"{side}_country"] = ""
            continue

        associated = CountryCurrency.objects.current().filter(
            country__iso2=country_code,
            currency__code=currency_code,
        )
        initial[f"{side}_country"] = country_code if associated.exists() else ""

    # A link names a place, not a sum. An empty field would turn the first press into an error.
    if source_currency := initial.get("source_currency"):
        initial["amount"] = format(round_sum(source_currency), "f")

    destination_country = initial.get("destination_country", "")
    city_slug = str(query.get("destination_city_slug") or "").strip().lower()
    if destination_country and city_slug:
        city_exists = City.objects.filter(
            country__iso2=destination_country,
            country__is_active=True,
            slug=city_slug,
            is_active=True,
        ).exists()
        if city_exists:
            initial["destination_city_slug"] = city_slug

    return initial


def _default_initial(*, preferred_source_currency: str = "") -> dict[str, str]:
    currency_codes = list(
        Currency.objects.filter(is_active=True).order_by("code").values_list("code", flat=True)
    )
    if not currency_codes:
        return {"amount": "100"}

    source_currency = (
        preferred_source_currency
        if preferred_source_currency in currency_codes
        else "EUR"
        if "EUR" in currency_codes
        else currency_codes[0]
    )
    # Somebody whose own money is the yen is not going to Japan.
    destination_currency = next(
        (
            code
            for code in ("JPY", "EUR", *currency_codes)
            if code in currency_codes and code != source_currency
        ),
        source_currency,
    )
    return {
        "amount": "100",
        "source_country": country_for_currency(source_currency, preferred="FI"),
        "source_currency": source_currency,
        "destination_country": country_for_currency(destination_currency, preferred="JP"),
        "destination_currency": destination_currency,
    }


def _money_of(country_code: str) -> str:
    links = CountryCurrency.objects.current().primary().filter(country__iso2=country_code)
    return links.values_list("currency__code", flat=True).first() or "" if country_code else ""


def _historical_initial(query: QueryDict, opening: dict[str, str]) -> dict[str, str]:
    """The question of an address of the historical converter; without one, the usual places."""

    names = ("amount", "choose", "places", "year", "month", "day", "requested_date")
    given = {name: str(query.get(name) or "")[:64] for name in names if query.get(name)}
    pair = {
        f"{side}_{part}": str(query.get(f"{side}_{part}") or "").upper()[:3]
        for side in ("source", "destination")
        for part in ("country", "currency")
    }
    for side in ("source", "destination"):
        # Two countries without their money are still a whole question.
        pair[f"{side}_currency"] = pair[f"{side}_currency"] or _money_of(pair[f"{side}_country"])
    if pair["source_currency"] and pair["destination_currency"]:
        given |= pair
    return opening | given | {"rate_mode": RATE_MODE_HISTORICAL}


def _canonical_conversion_url(form: CurrentConversionForm) -> str:
    cleaned = form.cleaned_data
    params = {
        "convert": "1",
        "amount": format(cleaned["amount_decimal"], "f"),
        "source_country": cleaned.get("source_country", ""),
        "source_currency": cleaned["source_currency"],
        "destination_country": cleaned.get("destination_country", ""),
        "destination_currency": cleaned["destination_currency"],
    }
    destination_city_slug = str(cleaned.get("destination_city_slug") or "")
    if destination_city_slug:
        params["destination_city_slug"] = destination_city_slug
    if cleaned.get("choose"):
        params["choose"] = cleaned["choose"]
    if cleaned.get("rate_mode") == RATE_MODE_HISTORICAL:
        params["rate_mode"] = RATE_MODE_HISTORICAL
        params["requested_date"] = cleaned["requested_date"].isoformat()
    return f"{reverse('converter')}?{urlencode(params)}"


def _converter_submission_command(form: CurrentConversionForm) -> ConverterSubmissionCommand:
    cleaned = form.cleaned_data
    return ConverterSubmissionCommand(
        amount=cleaned["amount_decimal"],
        source_country=cleaned.get("source_country", ""),
        source_currency=cleaned["source_currency"],
        destination_country=cleaned.get("destination_country", ""),
        destination_currency=cleaned["destination_currency"],
        destination_city_slug=str(cleaned.get("destination_city_slug") or ""),
        historical=cleaned.get("rate_mode") == RATE_MODE_HISTORICAL,
        requested_date=cleaned.get("requested_date"),
        for_planning=True,
    )


def _with_currencies(data: QueryDict, changes: str) -> QueryDict:
    payload = data.copy()
    # One change may touch both sides: "source:FIM,destination:DEM".
    for change in changes.split(",")[:2]:
        side, _separator, currency_code = change.partition(":")
        if side in {"source", "destination"} and currency_code:
            payload[f"{side}_currency"] = currency_code.upper()
    return payload


def _in_present_money(data: QueryDict) -> QueryDict:
    """Back from a past day to today: the marks of the last answer become euros again."""

    if data.get("rate_mode") == RATE_MODE_HISTORICAL:
        return data
    retired = set(
        Currency.objects.filter(
            code__in=[data.get("source_currency", ""), data.get("destination_currency", "")],
            is_active=False,
        ).values_list("code", flat=True)
    )
    changes = []
    for side in ("source", "destination") if retired else ():
        if data.get(f"{side}_currency") in retired:
            present = primary_currency_for(data.get(f"{side}_country", ""))
            if present is not None:
                changes.append(f"{side}:{present.code}")
    return _with_currencies(data, ",".join(changes)) if changes else data


def _answer_in_old_money(
    data: QueryDict,
    asked: ConverterSubmissionCommand,
    submission: ConverterSubmissionResult,
    *,
    amount_text: str,
    run: Callable[[ConverterSubmissionCommand], ConverterSubmissionResult],
) -> tuple[CurrentConversionForm, ConverterSubmissionResult, dict[str, object]] | None:
    """Ask again in the money of that day, when that money is known and has a rate."""

    if not asked.historical or not isinstance(submission.error, HistoricalOutOfCoverage):
        return None
    suggestions = submission.historical_suggestions
    switch = historical_way_out(asked, suggestions, amount_text=amount_text)["switch"]
    if not isinstance(switch, dict):
        return None
    form = CurrentConversionForm(_with_currencies(data, str(switch["value"])))
    if not form.is_valid():
        return None
    answer = run(_converter_submission_command(form))
    if answer.error is not None:
        return None
    return form, answer, old_money_notes(asked, suggestions, amount_text=amount_text)


def _swap_payload(request: HttpRequest):
    payload = request.POST.copy()
    payload["source_country"], payload["destination_country"] = (
        payload.get("destination_country", ""),
        payload.get("source_country", ""),
    )
    payload["source_currency"], payload["destination_currency"] = (
        payload.get("destination_currency", ""),
        payload.get("source_currency", ""),
    )
    payload["destination_city_slug"] = ""
    return payload


def _conversion_error(
    exc: FxProviderError | HistoricalObservationUnavailable | HistoricalOutOfCoverage,
    *,
    historical: bool = False,
) -> dict[str, object]:
    if isinstance(exc, HistoricalOutOfCoverage):
        words = {
            "currency_code": exc.currency_code,
            "boundary": date_format(exc.boundary, "SHORT_DATE_FORMAT"),
        }
        no_money = _("There was no %(currency_code)s on that day.") % words
        no_rate = _("There is no rate for that day.")
        title, detail = {
            HistoricalCoverageReason.CURRENCY_NOT_YET_ACTIVE: (
                no_money,
                _("%(currency_code)s began on %(boundary)s."),
            ),
            HistoricalCoverageReason.CURRENCY_RETIRED: (
                no_money,
                _("%(currency_code)s was in use until %(boundary)s."),
            ),
            HistoricalCoverageReason.PROVIDER_COVERAGE_NOT_STARTED: (
                no_rate,
                _("Our %(currency_code)s rates start on %(boundary)s."),
            ),
            HistoricalCoverageReason.PROVIDER_COVERAGE_ENDED: (
                no_rate,
                _("Our %(currency_code)s rates end on %(boundary)s."),
            ),
        }[exc.reason]
        return {"title": title, "detail": detail % words}
    if isinstance(exc, HistoricalObservationUnavailable):
        return {
            "title": _("No rate was published near that date."),
            "detail": (_("No rate was published close enough to that date. Choose another date.")),
        }
    if isinstance(exc, FxProviderUnsupportedPair):
        if historical:
            return {
                "title": _("There is no rate for these two currencies on that date."),
                "detail": (
                    _("Try another date or another currency. Some currencies have no old rates.")
                ),
            }
        return {
            "title": _("This currency pair is not available."),
            "detail": _("Choose another supported currency pair and try again."),
        }
    if isinstance(exc, FxProviderInvalidPayload):
        return {
            "title": _("The rate source returned unusable data."),
            "detail": _("No conversion was shown. Try again in a moment."),
        }
    if isinstance(exc, FxProviderUnavailable):
        return {
            "title": _("Reference rates are temporarily unavailable."),
            "detail": _("Your selections are preserved. Try the conversion again shortly."),
        }
    return {
        "title": _("The conversion could not be completed."),
        "detail": _("Your selections are preserved. Try again."),
    }


@require_http_methods(["GET", "POST"])
def converter_view(
    request: HttpRequest,
    *,
    latest_gateway_factory: Callable[[], LatestQuoteGateway],
    historical_gateway_factory: Callable[[], HistoricalQuoteGateway],
    series_gateway_factory: Callable[[], HistoricalSeriesGateway],
    historical: bool = False,
    record_recent_conversion_fn: Callable[..., object | None],
    is_user_favourite_fn: Callable[..., bool],
) -> HttpResponse:
    convert_requested = False
    load_pair_requested = False
    conversion_active = False
    switching = False
    data = request.POST

    if request.method == "POST":
        action = request.POST.get("action")
        swapping = action == "swap"
        # Another way to choose asks nothing new, so only an open answer for a day comes along.
        switching = action in {"by-country", "by-currency"}
        using_historical_currency = bool(request.POST.get("historical_currency_action"))
        conversion_active = request.POST.get("conversion_active") == "1"
        if using_historical_currency:
            data = _with_currencies(
                request.POST, request.POST.get("historical_currency_action", "")
            )
        elif swapping:
            data = _swap_payload(request)
        elif action in {"by-country", "what-it-buys"}:
            data = with_countries(request.POST)
        elif action == "by-currency":
            data = without_countries(request.POST)
        data = _in_present_money(data)
        form = CurrentConversionForm(data)
        if switching:
            conversion_active = conversion_active and form.historical_mode
        convert_requested = (
            using_historical_currency or not (swapping or switching) or conversion_active
        )
    else:
        convert_requested = request.GET.get("convert") == "1"
        load_pair_requested = request.GET.get("load") == "1"
        if convert_requested:
            data = request.GET
            form = CurrentConversionForm(data)
        elif load_pair_requested:
            form = CurrentConversionForm(initial=_loaded_pair_initial(request.GET))
        else:
            known = recall(request)
            last_pair = read_last_pair(request)
            initial = (
                _loaded_pair_initial(last_pair)
                if last_pair
                else _default_initial(preferred_source_currency=known.currency)
            )
            if kept_sum := known.sum_in(initial.get("source_currency", "")):
                initial["amount"] = kept_sum
            if request.GET.get("choose") == BY_CURRENCY:
                initial["choose"] = BY_CURRENCY
            if historical:
                initial = _historical_initial(request.GET, initial)
            form = CurrentConversionForm(initial=initial)

    if form.past_period:
        # The average of a month or a year stands beside the sum and needs no conversion (ADR-055).
        convert_requested = conversion_active = False

    result = None
    error = None
    historical_suggestions = []
    destination_context_component = None
    source_prices = []
    enough = None
    usual_day = None
    look_next: list[dict[str, object]] = []
    year_trip = None
    money_context = None
    planning_context = None
    old_money: dict[str, object] | None = None
    response_status = 200
    form_valid = form.is_valid() if convert_requested else False
    if form_valid:
        command = _converter_submission_command(form)
        run = partial(
            run_converter_submission,
            latest_gateway_factory=latest_gateway_factory,
            historical_gateway_factory=historical_gateway_factory,
        )
        submission = run(command)
        in_old_money = _answer_in_old_money(
            data,
            command,
            submission,
            amount_text=str(form.cleaned_data["amount"]).strip(),
            run=run,
        )
        if in_old_money is not None:
            form, submission, old_money = in_old_money
            command = _converter_submission_command(form)
        historical_suggestions = [
            (item.side, item.suggestion) for item in submission.historical_suggestions
        ]

        if submission.error is not None:
            exc = submission.error
            if isinstance(
                exc,
                (
                    FxProviderUnsupportedPair,
                    HistoricalObservationUnavailable,
                    HistoricalOutOfCoverage,
                ),
            ):
                response_status = 422
            elif isinstance(exc, FxProviderInvalidPayload):
                response_status = 502
            else:
                response_status = 503

            logger.warning(
                "FX conversion provider failure",
                extra={
                    "provider": "frankfurter",
                    "error_code": exc.__class__.__name__,
                },
            )
            error = _conversion_error(exc, historical=command.historical)
            # The same question gets the same answer when no rate exists, so nothing to retry.
            error["can_retry"] = response_status != 422
            if command.historical and response_status == 422:
                error.update(
                    historical_way_out(
                        command,
                        submission.historical_suggestions,
                        amount_text=str(form.cleaned_data["amount"]).strip(),
                    )
                )
                historical_suggestions = []
        else:
            result = submission.conversion
            if result is None:
                raise RuntimeError("Successful converter submission returned no conversion.")
            money_context = submission.money_context
            planning_context = submission.planning_context
            destination_context = (
                money_context.destination_context if money_context is not None else None
            )
            if destination_context is not None:
                destination_media = select_destination_media(destination_context.country_code)
                destination_context_component = build_destination_context_component(
                    destination_context,
                    historical=False,
                    hero_image=destination_media.hero,
                    everyday_value_image=destination_media.everyday_value,
                    payment_culture_image=destination_media.payment_culture,
                    local_detail_image=destination_media.local_detail,
                )

            # Bilateral value is optional, reviewed local evidence, not another FX engine.
            # Never backdate today's typical prices to a historical exchange rate.
            source_country = str(form.cleaned_data.get("source_country") or "")
            destination_country = str(form.cleaned_data.get("destination_country") or "")
            if (
                not result.quote.historical
                and destination_country
                and source_country != destination_country
                and money_context is not None
            ):
                # What the sum is worth there needs no home country, only its currency.
                try:
                    enough = result_enough(
                        result,
                        destination_country=destination_country,
                        destination_city_slug=command.destination_city_slug,
                        as_of=money_context.as_of,
                        gateway_factory=latest_gateway_factory,
                    )
                except (DatabaseError, DecimalException, ValueError) as exc:
                    logger.warning(
                        "converter_enough_unavailable",
                        extra={"error_code": exc.__class__.__name__},
                    )

            if (
                not result.quote.historical
                and source_country
                and destination_country
                and source_country != destination_country
                and money_context is not None
            ):
                try:
                    source_context = build_destination_context(
                        country_code=source_country,
                        converted_amount=result.input_amount,
                        quote_currency=result.quote.base_currency,
                        as_of=money_context.as_of,
                        price_limit=MAX_PRICE_KINDS,
                    )
                    if source_context is not None and source_context.prices:
                        source_prices = build_destination_context_component(
                            source_context,
                            historical=False,
                            show_explore_nav=False,
                        )["prices"]
                except (DatabaseError, DecimalException, ValueError) as exc:
                    logger.warning(
                        "converter_source_value_lens_unavailable",
                        extra={
                            "source_country": source_country,
                            "error_code": exc.__class__.__name__,
                        },
                    )

                if not result.quote.historical:
                    year_trip = trip_in_year_link(
                        home=source_country,
                        there=destination_country,
                        currency_code=result.quote.base_currency,
                        amount=result.input_amount,
                    )
                try:
                    usual_day = result_day(
                        result,
                        source_country=source_country,
                        destination_country=destination_country,
                        destination_city_slug=command.destination_city_slug,
                        as_of=money_context.as_of,
                    )
                except (DatabaseError, DecimalException, ValueError) as exc:
                    logger.warning(
                        "converter_usual_day_unavailable",
                        extra={"error_code": exc.__class__.__name__},
                    )

            if money_context is not None:
                try:
                    look_next = result_look_next(
                        result,
                        source_country=source_country,
                        destination_country=destination_country,
                        destination_city_slug=command.destination_city_slug,
                        as_of=money_context.as_of,
                    )
                except (DatabaseError, DecimalException, ValueError) as exc:
                    logger.warning(
                        "converter_look_next_unavailable",
                        extra={"error_code": exc.__class__.__name__},
                    )

    if convert_requested and not form_valid and request.method == "POST":
        response_status = 422

    account_recent_history_recorded = False
    if result is not None and request.user.is_authenticated and not is_history_restore(request):
        try:
            account_recent_history_recorded = (
                record_recent_conversion_fn(
                    request.user,
                    source_currency_code=result.quote.base_currency,
                    destination_currency_code=result.quote.quote_currency,
                    source_country_code=form.cleaned_data.get("source_country", ""),
                    destination_country_code=form.cleaned_data.get("destination_country", ""),
                    input_amount=result.input_amount,
                    output_amount=result.output_amount,
                    historical=result.quote.historical,
                    requested_date=result.quote.requested_date,
                    effective_date=result.quote.effective_date,
                )
                is not None
            )
        except DatabaseError as exc:
            logger.warning(
                "Account recent-history write failed",
                extra={"error_code": exc.__class__.__name__},
            )

    if request.method == "POST" and not is_htmx(request) and result is not None:
        return redirect(_canonical_conversion_url(form))
    if result is not None:
        note_conversion(request)

    preserve_previous_result = (
        is_htmx(request)
        and conversion_active
        and result is None
        and response_status in {422, 502, 503}
    )
    account_favourite_saved = False
    if result is not None and request.user.is_authenticated:
        try:
            account_favourite_saved = is_user_favourite_fn(
                request.user,
                source_currency=form.cleaned_data["source_currency"],
                destination_currency=form.cleaned_data["destination_currency"],
                source_country=form.cleaned_data.get("source_country", ""),
                destination_country=form.cleaned_data.get("destination_country", ""),
            )
        except DatabaseError as exc:
            logger.warning(
                "Account favourite lookup failed",
                extra={"error_code": exc.__class__.__name__},
            )

    context = build_converter_context(
        form,
        result=result,
        conversion_error=error,
        validation_attempted=convert_requested,
        conversion_active=conversion_active,
        preserve_previous_result=preserve_previous_result,
        historical_currency_suggestions=historical_suggestions,
        destination_context_component=destination_context_component,
        money_context=money_context,
        planning_context=planning_context,
    )
    context["everyday_rows"] = (
        build_everyday_rows(source_prices, destination_context_component["prices"])
        if destination_context_component is not None
        else ()
    )
    context["everyday_has_source"] = any(row.source for row in context["everyday_rows"])
    context["usual_day"] = usual_day
    # Where the money without a country came from. None while countries are chosen.
    places = str(form["places"].value() or "") if form.by_currency else None
    if result is not None:
        there = form.currency_for_code(result.quote.quote_currency)
        context["live"] = live_result(result, there, places=places)
    elif form.historical_mode:
        # The rate of that time takes its place further down.
        context["live"] = LiveRate()
    else:
        # A sum with a mistake is named beside its field, so here it only leaves the answer empty.
        context["live"] = kept_rate(
            "" if convert_requested else str(form["amount"].value() or ""),
            form.currency_for_code(str(form["source_currency"].value() or "")),
            form.currency_for_code(str(form["destination_currency"].value() or "")),
            build_gateway=latest_gateway_factory,
            ask=not convert_requested,
            places=places,
        )
    context["culture_links"] = culture_links(form)
    context["culture_money"] = " ".join(SPOKEN_NAMES)
    context["amount_size"] = sum_size(str(form["amount"].value() or ""))
    if form.historical_mode:
        chosen = {name: str(form[name].value() or "") for name in form.fields}
        given = chosen | {name: str(part) for name, part in form.when.chosen.fields.items()}
        asked = request.POST if request.method == "POST" else request.GET
        given |= {name: str(asked.get(name) or "") for name in ("span", "from", "to", "step")}
        past = opening_past(
            request, given, latest=latest_gateway_factory, series=series_gateway_factory
        )
        context |= past_context(past, request)
        if result is None:
            context["live"] = LiveRate(
                code=past.got.code if past.got else "", sign=past.sign, answer=past.answer
            )
    context["historical_page"] = historical
    context["old_money"] = old_money
    if result is not None:
        quote = result.quote
        context["rate_teaser"] = build_rate_teaser(
            home=money_country(quote.base_currency, prefer=[command.source_country]),
            there=money_country(quote.quote_currency, prefer=[command.destination_country]),
            amount=result.input_amount,
            money=quote.base_currency,
            year=quote.effective_date.year if quote.historical else 0,
        )
    context["enough"] = enough
    context["year_trip"] = year_trip
    context["look_next"] = look_next
    context["account_favourite_saved"] = account_favourite_saved
    context["account_recent_history_recorded"] = account_recent_history_recorded

    if result is not None and request.user.is_authenticated and not result.quote.historical:
        result_component = context.get("result_component")
        payment_component = (
            result_component.get("payment_estimate") if isinstance(result_component, dict) else None
        )
        if isinstance(payment_component, dict):
            try:
                payment_component["fee_profiles"] = fee_profiles_for_pair(
                    request.user,
                    source_currency_code=result.quote.base_currency,
                    destination_currency_code=result.quote.quote_currency,
                )
            except DatabaseError as exc:
                logger.warning(
                    "Payment fee profile lookup failed",
                    extra={"error_code": exc.__class__.__name__},
                )
                payment_component["fee_profiles"] = ()

        budget_component = (
            result_component.get("budget_interpretation")
            if isinstance(result_component, dict)
            else None
        )
        if isinstance(budget_component, dict):
            available_categories = {
                str(item.get("category") or "")
                for item in budget_component.get("fields", ())
                if isinstance(item, dict) and item.get("category")
            }
            try:
                budget_component["budget_presets"] = (
                    budget_presets_for_categories(
                        request.user,
                        available_categories=frozenset(available_categories),
                    )
                    if available_categories
                    else ()
                )
            except DatabaseError as exc:
                logger.warning(
                    "Budget preset lookup failed",
                    extra={"error_code": exc.__class__.__name__},
                )
                budget_component["budget_presets"] = ()

    returning_trip_home = None
    if (
        request.method == "GET"
        and not convert_requested
        and not load_pair_requested
        and request.user.is_authenticated
        and not is_htmx(request)
    ):
        try:
            returning_trip_home = build_returning_trip_home(
                request.user,
                camera_enabled=bool(settings.AI_CAMERA_EXTRACTION_ENABLED),
            )
        except DatabaseError as exc:
            logger.warning(
                "Returning-trip home composition failed",
                extra={"error_code": exc.__class__.__name__},
            )
    context["returning_trip_home"] = returning_trip_home
    # No provider calls are added on the initial home. Keep converter results primary.
    context["home_doors_visible"] = (
        not historical
        and request.method == "GET"
        and not convert_requested
        and not load_pair_requested
    )

    fragment = is_htmx(request) and not is_history_restore(request)
    template = "components/converter/current_panel.html" if fragment else "pages/converter.html"
    response = render(request, template, context, status=response_status)
    patch_vary_headers(response, ["HX-Request", "HX-History-Restore-Request"])

    if fragment and switching and result is None:
        # The address still named the last answer, which had been asked for in the other way.
        response["HX-Replace-Url"] = reverse("converter")
    if fragment and result is not None:
        response["HX-Push-Url"] = _canonical_conversion_url(form)
    turned_round = request.method == "POST" and not convert_requested
    answered = result is not None and not result.quote.historical and asked_here(request)
    if turned_round or answered:
        remember_pair(
            request,
            response,
            form.data,
            amount_text=str(form.data.get("amount") or "")[:64],
            city_slug=str(form.data.get("destination_city_slug") or "")[:60],
        )
    return response
