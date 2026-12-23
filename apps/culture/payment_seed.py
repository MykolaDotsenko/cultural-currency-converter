"""Reviewed national payment guidance from official tourism and public-service pages.

Every field is a restrained paraphrase of the listed page. A blank field means that the
reviewed pages did not support a claim; it must never be filled by analogy with a neighbour.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from apps.countries.models import Country
from apps.culture.models import CulturalProfile

_VERIFIED_AT = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _PaymentSpec:
    country_code: str
    summary: str
    source_name: str
    source_url: str
    payment_customs: str = ""
    cash_usage: str = ""
    tipping: str = ""
    atm_notes: str = ""
    supporting_sources: tuple[str, ...] = ()


_PAYMENT_PROFILES: tuple[_PaymentSpec, ...] = (
    _PaymentSpec(
        country_code="FR",
        summary=(
            "Restaurant and café bills in France already include service, so a tip is a thank-you "
            "rather than part of the price."
        ),
        payment_customs=(
            "A merchant may refuse cards or set a minimum card amount when this is displayed. "
            "Look for the notice before a small purchase."
        ),
        tipping=(
            "Service is included in the bill. Leaving something extra for good service is "
            "appreciated but not expected."
        ),
        atm_notes=(
            "Cash machines in Paris are available around the clock. Your own bank may charge for "
            "the withdrawal."
        ),
        source_name="Paris je t'aime – Tourist Office",
        source_url="https://parisjetaime.com/eng/article/prices-spending-tipping-a524",
        supporting_sources=(
            "Tipping: https://www.france.fr/en/article/money-france/",
            "Card acceptance: https://entreprendre.service-public.gouv.fr/vosdroits/F22929?lang=en",
            "ATMs: https://parisjetaime.com/eng/article/banks-and-currency-exchange-a526",
        ),
    ),
    _PaymentSpec(
        country_code="FI",
        summary="Cards and mobile payments work almost everywhere in Finland; cash is rarely needed.",
        payment_customs="Visa and Mastercard are the most widely accepted cards.",
        cash_usage=(
            "A few rural places prefer cash, while a sign reading “Ei käteistä” means that cash is "
            "not accepted."
        ),
        tipping="Tipping is not customary; service is included in the price.",
        source_name="Visit Finland",
        source_url=(
            "https://www.visitfinland.com/en/practical-tips/currency-tipping-and-paying-in-finland/"
        ),
    ),
    _PaymentSpec(
        country_code="SE",
        summary=(
            "Sweden is among the most cashless countries, and many places take only card or mobile "
            "payment."
        ),
        payment_customs=(
            "Bring a chip-and-PIN card. American Express is not accepted everywhere, and the local "
            "Swish app needs a Swedish bank account."
        ),
        cash_usage="Do not rely on cash alone: many places do not accept it.",
        tipping=(
            "Tips are welcome but not expected. Rounding up, or about 10% in a restaurant, is a "
            "common gesture."
        ),
        atm_notes="Cash machines are found in cities and towns.",
        source_name="Visit Sweden",
        source_url="https://visitsweden.com/about-sweden/currency-prices/",
        supporting_sources=("Tipping: https://visitsweden.com/about-sweden/tipping/",),
    ),
    _PaymentSpec(
        country_code="NO",
        summary="Cards and phone payments are accepted nearly everywhere in Norway.",
        payment_customs=(
            "American Express and Diners Club are accepted less often. Some grocery shops and post "
            "offices do not take foreign credit cards."
        ),
        cash_usage="A small amount of cash can still be a useful fallback.",
        tipping=(
            "Tipping is not customary. In restaurants, 5–15% is an optional thank-you for good "
            "service."
        ),
        atm_notes="Cash machines are common.",
        source_name="Visit Norway",
        source_url=(
            "https://www.visitnorway.com/plan-your-trip/travel-tips-a-z/currency-and-prices/"
        ),
    ),
    _PaymentSpec(
        country_code="DK",
        summary="Denmark is largely cashless and cards are widely accepted.",
        payment_customs=(
            "Some smaller shops do not take foreign cards. A card surcharge is possible, but you "
            "should be told about it first."
        ),
        tipping="Service is included in hotel, restaurant and taxi bills.",
        atm_notes="Most banks have a cash machine outside that works around the clock.",
        source_name="VisitDenmark",
        source_url="https://www.visitdenmark.com/denmark/plan-your-trip/plan-your-trip-faq",
        supporting_sources=(
            "Cards and ATMs: https://www.visitcopenhagen.com/copenhagen/planning/travel-info/"
            "basic-need-to-know-information",
        ),
    ),
    _PaymentSpec(
        country_code="DE",
        summary="Keep some cash in Germany: some small shops and cafés do not take cards.",
        payment_customs=(
            "Some card terminals reject foreign or prepaid cards, so ask before you order when a "
            "card is your only option."
        ),
        cash_usage="Cash is still used for more everyday purchases than any other payment method.",
        tipping=(
            "Tipping is voluntary. About 5–10% is common, and Berlin's visitor guide suggests "
            "10–15% in restaurants."
        ),
        atm_notes="Cash machines are found at banks and railway stations.",
        source_name="visitBerlin",
        source_url="https://www.visitberlin.de/en/money-currency",
        supporting_sources=(
            "Tipping: https://www.visitberlin.de/en/etiquette-tipping",
            "Cash use: Deutsche Bundesbank, Payment behaviour in Germany (2025)",
        ),
    ),
    _PaymentSpec(
        country_code="SG",
        summary=(
            "Menu prices in Singapore may not be final: a 10% service charge and 9% GST are often "
            "added unless stated otherwise."
        ),
        payment_customs=(
            "Major credit cards are accepted, and most shops and restaurants take Apple Pay or "
            "Google Pay."
        ),
        tipping="Tipping is not expected.",
        atm_notes="Cash machines accept major international cards.",
        source_name="Singapore Tourism Board",
        source_url="https://www.visitsingapore.com/mice/en/tools-and-resources/plan-your-trip/",
    ),
    _PaymentSpec(
        country_code="CA",
        summary=(
            "Plan for a tip on top of the menu price in Canada: 15–20% of the pre-tax bill is usual "
            "in restaurants."
        ),
        payment_customs="Major credit cards are widely accepted.",
        cash_usage="Carry a little cash for small purchases.",
        tipping=(
            "15–20% before tax is usual in restaurants. A gratuity may already be added for large "
            "groups, so check the bill first."
        ),
        atm_notes="A credit-card withdrawal is treated as a cash advance; ask your bank about its cost.",
        source_name="Destination Toronto",
        source_url="https://www.destinationtoronto.com/plan-your-trip/facts-and-info/",
        supporting_sources=(
            "Tipping: https://www.destinationontario.com/en-ca/travel-resources/about-ontario",
        ),
    ),
    _PaymentSpec(
        country_code="US",
        summary=(
            "Cards work almost everywhere in the United States, and restaurant prices do not "
            "include the tip: 15–20% is usual for a sit-down meal."
        ),
        payment_customs=(
            "Some independent businesses do not take cards, and a few places add a surcharge for "
            "paying by card. Your own bank may charge for foreign use."
        ),
        cash_usage="Carry a little cash for tips and small businesses.",
        tipping=(
            "About 15–20% in sit-down restaurants and 10% at a buffet. Check the bill first: a "
            "service charge may already be added, most often for larger groups."
        ),
        atm_notes=(
            "A cash machine that does not belong to a bank can add its own fee. Check your bank's "
            "fees as well."
        ),
        source_name="Visit The USA",
        source_url="https://www.visittheusa.com/info/shopping-spending-money",
        supporting_sources=(
            "Card surcharges and cash tips: https://www.nyctourism.com/tipping-sales-tax/",
        ),
    ),
    _PaymentSpec(
        country_code="GB",
        summary="Contactless cards and phone payments are widely used in the United Kingdom.",
        payment_customs=(
            "Visa and Mastercard are the most accepted. Some places set a minimum card spend, and "
            "your own bank may charge for foreign use."
        ),
        cash_usage="Cash is less common, and some places do not accept it at all.",
        tipping=(
            "Restaurants often add a service charge of around 12.5%. Nothing extra is needed then, "
            "and you can ask to have it removed."
        ),
        source_name="VisitBritain",
        source_url="https://www.visitbritain.com/en/plan-your-trip/useful-information",
        supporting_sources=(
            "Tipping: https://www.visitlondon.com/traveller-information/essential-information/"
            "money/tipping",
        ),
    ),
    _PaymentSpec(
        country_code="CH",
        summary=(
            "Cards work almost everywhere in Switzerland. If you pay in euros, expect your change in "
            "Swiss francs."
        ),
        cash_usage="Many places accept euro cash, but change is given in Swiss francs.",
        tipping=(
            "A tip is not required. Rounding up or adding about 10% is customary in restaurants."
        ),
        source_name="Switzerland Tourism",
        source_url=(
            "https://www.myswitzerland.com/en-us/planning/about-switzerland/general-facts/"
            "money-and-shopping/"
        ),
    ),
    _PaymentSpec(
        country_code="AU",
        summary="Card payment is widespread in Australia, sometimes with a surcharge.",
        payment_customs=(
            "Check for a card surcharge at the till. Your own bank may add a fee for foreign use."
        ),
        tipping=(
            "Tipping is not obligatory. In upmarket restaurants, 10% for good service is usual."
        ),
        atm_notes="Cash machines are common in towns but limited in remote areas.",
        source_name="Tourism Australia",
        source_url=(
            "https://www.australia.com/en-us/facts-and-planning/about-australia/useful-tips.html"
        ),
    ),
    _PaymentSpec(
        country_code="PL",
        summary="Most shops in Poland take cards, but smaller towns may be cash only.",
        cash_usage="Take some cash when you leave the larger cities.",
        atm_notes="The cash-machine network is dense.",
        source_name="Polish Tourism Organisation",
        source_url="https://www.poland.travel/en/money-in-poland-notes-and-coins/",
    ),
)

PAYMENT_PROFILE_COUNTRIES = frozenset(spec.country_code for spec in _PAYMENT_PROFILES)


def seed_reviewed_payment_profiles() -> tuple[int, int]:
    """Create reviewed payment profiles without overwriting a newer editorial review."""

    created = existing = 0
    for spec in _PAYMENT_PROFILES:
        country = Country.objects.get(iso2=spec.country_code)
        profile = CulturalProfile.objects.filter(country=country).first()
        if profile is not None and profile.verified_at and profile.verified_at > _VERIFIED_AT:
            existing += 1
            continue

        if profile is None:
            profile = CulturalProfile(country=country)
            created += 1
        else:
            existing += 1

        profile.summary = spec.summary
        profile.payment_customs = spec.payment_customs
        profile.cash_usage = spec.cash_usage
        profile.tipping = spec.tipping
        profile.atm_notes = spec.atm_notes
        profile.dcc_warning = ""
        profile.source_name = spec.source_name
        profile.source_url = spec.source_url
        profile.source_notes = "\n".join(
            (
                f"Primary: {spec.source_url}",
                *spec.supporting_sources,
                "Reviewed 2026-12-22 from indexed excerpts of these pages.",
            )
        )
        profile.verified_at = _VERIFIED_AT
        profile.is_published = True
        profile.full_clean()
        profile.save()

    return created, existing
