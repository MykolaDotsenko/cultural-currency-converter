"""URL configuration for Cultural Currency Converter."""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.decorators.cache import cache_page

from apps.common.appearance import set_appearance
from apps.common.health import health_live, health_ready, health_revision
from apps.common.public_pages import robots_txt
from apps.common.pwa import favicon, offline_shell, service_worker, web_app_manifest
from apps.common.security import csp_report
from apps.common.views import converter_preview, rate_series_preview, shell_preview
from apps.culture.atlas_views import money_atlas, money_atlas_picture
from apps.culture.country_history_views import country_history
from apps.culture.currency_story_views import currency_story
from apps.culture.daily_riddle_views import daily_riddle
from apps.culture.link_pictures import (
    city_picture,
    country_picture,
    currency_picture,
    landmark_picture,
)
from apps.culture.picture_views import picture, pictures
from apps.culture.rates_through_time_views import (
    rates_through_time,
    rates_through_time_picture,
)
from apps.culture.time_machine_views import time_machine
from apps.culture.time_story_views import (
    family_sum,
    family_sum_picture,
    life_in_money,
    life_in_money_picture,
    life_sheet,
    report_family_sum,
    share_family_sum,
    shared_family_sum,
    trip_in_year,
    trip_in_year_picture,
)
from apps.culture.turning_day_views import five_days
from apps.culture.views import (
    city_money_profile,
    country_money_profile,
    current_destination_context,
    explore,
    explore_explanation,
    money_culture_story,
)
from apps.exchange.api_v1 import (
    api_v1_conversion,
    api_v1_product_identity,
    api_v1_reference,
    api_v1_root,
)
from apps.exchange.api_v1_prices import api_v1_public_price_observations
from apps.exchange.api_v1_shopping import api_v1_shopping_estimate
from apps.exchange.views import (
    ask,
    bill,
    bill_to_show,
    budget_explanation,
    budget_interpretation,
    comparison_explanation,
    conversion_explanation,
    converter,
    culture_window,
    currency_pair,
    currency_pair_picture,
    destination_comparison,
    destination_mode,
    historical_rate,
    historical_rates,
    historical_rates_file,
    historical_rates_table,
    historical_series,
    how_it_works,
    is_it_enough,
    is_it_enough_picture,
    live_rate,
    money_feel,
    money_feel_picture,
    payment_estimate,
    picker_options,
    place_preview,
    pocket_guide,
    price_check,
    price_check_photo,
    prices,
    quick_phrase,
    same_amount_destinations,
    save_usual_day,
    share_conversion_card,
    share_conversion_card_picture,
    share_places_card,
    share_places_card_picture,
    shopping_calculation,
    thing_prices,
    usual_day,
    usual_day_picture,
    wallet,
    wallet_picture,
    where_cash,
    where_dearer,
    where_further,
    where_working_time,
)
from apps.measurement.views import measurement, privacy, set_counting
from apps.travel.camera_web import add_confirmed_camera_spend, camera_scan_saved_scenario
from apps.travel.cover_web import trip_cover, trip_cover_picture
from apps.travel.device_trip_web import (
    check_device_trip,
    create_device_trip,
    device_trip_cards,
    import_device_trips,
)
from apps.travel.notification_web import (
    configure_saved_scenario_notification,
    delete_saved_scenario_notification,
    mark_all_notifications_read,
    mark_notification_read,
    notification_inbox,
)
from apps.travel.offline_pack_web import download_offline_destination_pack, offline_trip_snapshot
from apps.travel.replanning_web import replan_saved_budget
from apps.travel.scenario_metadata import edit_saved_scenario
from apps.travel.scenario_web import (
    add_saved_scenario_spend,
    delete_saved_scenario,
    delete_saved_scenario_spend,
    recheck_saved_scenario,
    review_shopping_spend,
    save_budget_scenario,
    save_shopping_scenario,
    save_trip_scenario,
    saved_scenario_detail,
)
from apps.travel.share_web import (
    scenario_share_card,
    scenario_share_card_picture,
)
from apps.travel.trip_check_web import trip_check
from apps.travel.views import (
    clear_favourites,
    clear_recent_conversions,
    clear_saved_currencies,
    clear_saved_places,
    delete_favourite,
    delete_recent_conversion,
    delete_saved_comparison,
    delete_saved_currency,
    delete_saved_place,
    save_comparison,
    save_currency,
    save_place,
    saved_currencies_status,
    saved_places_status,
    saved_state,
    sync_favourites,
    sync_saved_currencies,
    sync_saved_places,
)
from config.sitemaps import SITEMAPS

handler404 = "apps.common.error_pages.page_not_found"
handler500 = "apps.common.error_pages.server_error"

# One address in every language: programs read these, or they hold no words.
urlpatterns = [
    path("api/v1/", api_v1_root, name="api_v1_root"),
    path("api/v1/reference/", api_v1_reference, name="api_v1_reference"),
    path("api/v1/conversions/", api_v1_conversion, name="api_v1_conversion"),
    path("api/v1/shopping/estimate/", api_v1_shopping_estimate, name="api_v1_shopping_estimate"),
    path(
        "api/v1/products/<str:barcode>/prices/",
        api_v1_public_price_observations,
        name="api_v1_public_price_observations",
    ),
    path(
        "api/v1/products/<str:barcode>/",
        api_v1_product_identity,
        name="api_v1_product_identity",
    ),
    # An hour old at most: the list is long and changes only when prices are reviewed.
    path("sitemap.xml", cache_page(3600)(sitemap), {"sitemaps": SITEMAPS}, name="sitemap"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("favicon.ico", favicon, name="favicon"),
    path("manifest.webmanifest", web_app_manifest, name="web_app_manifest"),
    path("service-worker.js", service_worker, name="service_worker"),
    path("health/live/", health_live, name="health_live"),
    path("health/ready/", health_ready, name="health_ready"),
    path("health/revision/", health_revision, name="health_revision"),
    path("appearance/", set_appearance, name="appearance"),
    path("security/csp-report/", csp_report, name="csp_report"),
    path("admin/", admin.site.urls),
    path("_design/shell/", shell_preview, name="shell_preview"),
    path("_design/converter/", converter_preview, name="converter_preview"),
    path("_design/rate-series/", rate_series_preview, name="rate_series_preview"),
]

# Pages for people. The default language keeps the short address.
urlpatterns += i18n_patterns(
    path("", converter, name="converter"),
    path("offline/", offline_shell, name="offline_shell"),
    path("rate/", live_rate, name="live_rate"),
    path("culture/", culture_window, name="culture_window"),
    path("historical-rates/", historical_rates, name="historical_rates"),
    path("historical-rates/answer/", historical_rate, name="historical_rate"),
    path("historical-rates/table.csv", historical_rates_file, name="historical_rates_file"),
    path("historical-rates/all/", historical_rates_table, name="historical_rates_table"),
    path("say/", quick_phrase, name="quick_phrase"),
    path("destination/", destination_mode, name="destination_mode"),
    path("destination/place/", place_preview, name="place_preview"),
    path("convert/<slug:base>/<slug:quote>/", currency_pair, name="currency_pair"),
    path(
        "convert/<slug:base>/<slug:quote>/picture.jpg",
        currency_pair_picture,
        name="currency_pair_picture",
    ),
    path("compare/", destination_comparison, name="destination_comparison"),
    path("compare/explain/", comparison_explanation, name="comparison_explanation"),
    path(
        "explore/same-amount/",
        same_amount_destinations,
        name="same_amount_destinations",
    ),
    path("how-it-works/", how_it_works, name="how_it_works"),
    path("privacy/", privacy, name="privacy"),
    path("privacy/counting/", set_counting, name="set_counting"),
    path("measurement/", measurement, name="measurement"),
    path("pocket/<str:country_code>/<slug:city_slug>/", pocket_guide, name="pocket_guide"),
    path("bill/", bill, name="bill"),
    path("bill/show/", bill_to_show, name="bill_to_show"),
    path("wallet/", wallet, name="wallet"),
    path("wallet/picture.jpg", wallet_picture, name="wallet_picture"),
    path("money-feel/", money_feel, name="money_feel"),
    path("money-feel/picture.jpg", money_feel_picture, name="money_feel_picture"),
    path("enough/", is_it_enough, name="is_it_enough"),
    path("enough/picture.jpg", is_it_enough_picture, name="is_it_enough_picture"),
    path("ask/", ask, name="ask"),
    path("where/further/", where_further, name="where_further"),
    path("where/more/", where_dearer, name="where_dearer"),
    path("where/working-time/", where_working_time, name="where_working_time"),
    path("where/cash/", where_cash, name="where_cash"),
    path("prices/", prices, name="prices"),
    path("prices/<slug:thing>/", thing_prices, name="thing_prices"),
    path("price-check/", price_check, name="price_check"),
    path("price-check/photo/", price_check_photo, name="price_check_photo"),
    path("my-day/", usual_day, name="usual_day"),
    path("my-day/picture.jpg", usual_day_picture, name="usual_day_picture"),
    path("my-day/save/", save_usual_day, name="save_usual_day"),
    path("explore/", explore, name="explore"),
    path("explore/explain/", explore_explanation, name="explore_explanation"),
    path(
        "country/<str:country_code>/",
        country_money_profile,
        name="country_money_profile",
    ),
    path(
        "city/<str:country_code>/<slug:city_slug>/",
        city_money_profile,
        name="city_money_profile",
    ),
    path("country/<str:country_code>/picture.jpg", country_picture, name="country_picture"),
    path(
        "country/<str:country_code>/landmark.jpg",
        landmark_picture,
        name="landmark_picture",
    ),
    path(
        "city/<str:country_code>/<slug:city_slug>/picture.jpg",
        city_picture,
        name="city_picture",
    ),
    path("picker/options/", picker_options, name="picker_options"),
    path("conversion/explain/", conversion_explanation, name="conversion_explanation"),
    path("share/conversion/", share_conversion_card, name="share_conversion_card"),
    path("share/places/", share_places_card, name="share_places_card"),
    path("share/places/card.jpg", share_places_card_picture, name="share_places_card_picture"),
    path("share/travel/", scenario_share_card, name="share_scenario_card"),
    path(
        "share/travel/card.jpg",
        scenario_share_card_picture,
        name="share_scenario_card_picture",
    ),
    path(
        "share/conversion/card.jpg",
        share_conversion_card_picture,
        name="share_conversion_card_picture",
    ),
    path("shopping/", shopping_calculation, name="shopping_calculation"),
    path("payment/estimate/", payment_estimate, name="payment_estimate"),
    path("budget/interpret/", budget_interpretation, name="budget_interpretation"),
    path("budget/explain/", budget_explanation, name="budget_explanation"),
    path("riddle/", daily_riddle, name="daily_riddle"),
    path("atlas/", money_atlas, name="money_atlas"),
    path("atlas/picture.jpg", money_atlas_picture, name="money_atlas_picture"),
    path("five-days/", five_days, name="five_days"),
    path("rates/", rates_through_time, name="rates_through_time"),
    path("rates/picture.jpg", rates_through_time_picture, name="rates_through_time_picture"),
    path("time-machine/", time_machine, name="time_machine"),
    path("time-machine/trip/", trip_in_year, name="trip_in_year"),
    path("time-machine/trip/picture.jpg", trip_in_year_picture, name="trip_in_year_picture"),
    path("time-machine/life/", life_in_money, name="life_in_money"),
    path("time-machine/life/sheet/", life_sheet, name="life_sheet"),
    path("time-machine/life/picture.jpg", life_in_money_picture, name="life_in_money_picture"),
    path("time-machine/family/", family_sum, name="family_sum"),
    path("time-machine/family/share/", share_family_sum, name="share_family_sum"),
    path("time-machine/family/kept/", shared_family_sum, name="shared_family_sum"),
    path("time-machine/family/picture.jpg", family_sum_picture, name="family_sum_picture"),
    path("time-machine/family/report/", report_family_sum, name="report_family_sum"),
    # Last, so that a country never hides one of the pages above.
    path("time-machine/<slug:country_code>/", country_history, name="country_history"),
    path("story/", money_culture_story, name="money_culture_story"),
    path("pictures/", pictures, name="pictures"),
    path("pictures/<slug:slug>/", picture, name="picture"),
    path("currency/<str:currency_code>/", currency_story, name="currency_story"),
    path("currency/<str:currency_code>/picture.jpg", currency_picture, name="currency_picture"),
    path(
        "destination/current-context/",
        current_destination_context,
        name="current_destination_context",
    ),
    path("historical/series/", historical_series, name="historical_series"),
    path("saved/", saved_state, name="saved_state"),
    path("saved/notifications/", notification_inbox, name="notification_inbox"),
    path(
        "saved/notifications/read-all/",
        mark_all_notifications_read,
        name="mark_all_notifications_read",
    ),
    path(
        "saved/notifications/<int:delivery_id>/read/",
        mark_notification_read,
        name="mark_notification_read",
    ),
    path("saved/device-trips/", device_trip_cards, name="device_trip_cards"),
    path("saved/device-trips/create/", create_device_trip, name="create_device_trip"),
    path("saved/device-trips/check/", check_device_trip, name="check_device_trip"),
    path("saved/device-trips/import/", import_device_trips, name="import_device_trips"),
    path(
        "saved/scenarios/trip/create/",
        save_trip_scenario,
        name="save_trip_scenario",
    ),
    path(
        "saved/scenarios/budget/create/",
        save_budget_scenario,
        name="save_budget_scenario",
    ),
    path(
        "saved/scenarios/shopping/create/",
        save_shopping_scenario,
        name="save_shopping_scenario",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/",
        saved_scenario_detail,
        name="saved_scenario_detail",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/edit/",
        edit_saved_scenario,
        name="edit_saved_scenario",
    ),
    path("saved/scenarios/<int:scenario_id>/check/", trip_check, name="trip_check"),
    path("saved/scenarios/<int:scenario_id>/cover/", trip_cover, name="trip_cover"),
    path(
        "saved/scenarios/<int:scenario_id>/cover/picture.jpg",
        trip_cover_picture,
        name="trip_cover_picture",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/replan/",
        replan_saved_budget,
        name="replan_saved_budget",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/recheck/",
        recheck_saved_scenario,
        name="recheck_saved_scenario",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/notifications/configure/",
        configure_saved_scenario_notification,
        name="configure_saved_scenario_notification",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/notifications/<str:notification_type>/delete/",
        delete_saved_scenario_notification,
        name="delete_saved_scenario_notification",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/offline-pack/",
        download_offline_destination_pack,
        name="download_offline_destination_pack",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/offline-snapshot/",
        offline_trip_snapshot,
        name="offline_trip_snapshot",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/camera/",
        camera_scan_saved_scenario,
        name="camera_scan_saved_scenario",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/camera/spend/add/",
        add_confirmed_camera_spend,
        name="add_confirmed_camera_spend",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/shopping/spend/review/",
        review_shopping_spend,
        name="review_shopping_spend",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/spend/add/",
        add_saved_scenario_spend,
        name="add_saved_scenario_spend",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/spend/<int:entry_id>/delete/",
        delete_saved_scenario_spend,
        name="delete_saved_scenario_spend",
    ),
    path(
        "saved/scenarios/<int:scenario_id>/delete/",
        delete_saved_scenario,
        name="delete_saved_scenario",
    ),
    path("saved/currencies/state/", saved_currencies_status, name="saved_currencies_status"),
    path("saved/currencies/sync/", sync_saved_currencies, name="sync_saved_currencies"),
    path("saved/currencies/create/", save_currency, name="save_currency"),
    path(
        "saved/currencies/<int:currency_id>/delete/",
        delete_saved_currency,
        name="delete_saved_currency",
    ),
    path("saved/currencies/clear/", clear_saved_currencies, name="clear_saved_currencies"),
    path("saved/favourites/sync/", sync_favourites, name="sync_favourites"),
    path("saved/places/sync/", sync_saved_places, name="sync_saved_places"),
    path("saved/places/create/", save_place, name="save_place"),
    path("saved/places/state/", saved_places_status, name="saved_places_status"),
    path(
        "saved/places/<int:place_id>/delete/",
        delete_saved_place,
        name="delete_saved_place",
    ),
    path("saved/places/clear/", clear_saved_places, name="clear_saved_places"),
    path("saved/comparisons/create/", save_comparison, name="save_comparison"),
    path(
        "saved/comparisons/<int:comparison_id>/delete/",
        delete_saved_comparison,
        name="delete_saved_comparison",
    ),
    path(
        "saved/favourites/<int:favourite_id>/delete/",
        delete_favourite,
        name="delete_favourite",
    ),
    path("saved/favourites/clear/", clear_favourites, name="clear_favourites"),
    path(
        "saved/history/<int:recent_id>/delete/",
        delete_recent_conversion,
        name="delete_recent_conversion",
    ),
    path(
        "saved/history/clear/",
        clear_recent_conversions,
        name="clear_recent_conversions",
    ),
    path("accounts/", include("apps.accounts.urls")),
    prefix_default_language=False,
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
