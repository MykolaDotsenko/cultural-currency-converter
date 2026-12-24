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
_VERIFIED_DEC_23 = datetime(2026, 12, 23, 9, 30, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class _PaymentSpec:
    country_code: str
    summary: str
    source_name: str
    source_url: str
    # Set only where the reviewed page itself says how much a visitor needs cash.
    cash_level: str = ""
    payment_customs: str = ""
    cash_usage: str = ""
    tipping: str = ""
    atm_notes: str = ""
    supporting_sources: tuple[str, ...] = ()
    verified_at: datetime = _VERIFIED_AT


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
        cash_level="rare",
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
        cash_level="rare",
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
        cash_level="rare",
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
        cash_level="rare",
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
        cash_level="often",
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
        cash_level="some",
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
        cash_level="some",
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
        cash_level="rare",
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
        country_code="NZ",
        cash_level="rare",
        summary="Many New Zealanders hardly carry cash and pay for everything with a bank card.",
        payment_customs="You will hear bank card payments called EFTPOS.",
        tipping=(
            "Tipping is not part of the culture and is not expected in cafés, restaurants, bars, "
            "hairdressers or taxis. A tip for great service is welcome."
        ),
        source_name="Study with New Zealand",
        source_url=(
            "https://www.naumainz.studywithnewzealand.govt.nz/discover-new-zealand/"
            "living-in-nz/money-and-banking/money-in-nz"
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="PL",
        cash_level="some",
        summary="Most shops in Poland take cards, but smaller towns may be cash only.",
        cash_usage="Take some cash when you leave the larger cities.",
        atm_notes="The cash-machine network is dense.",
        source_name="Polish Tourism Organisation",
        source_url="https://www.poland.travel/en/money-in-poland-notes-and-coins/",
    ),
    _PaymentSpec(
        country_code="IT",
        summary="Cash and credit cards both work throughout Italy, and some places take phones.",
        payment_customs=(
            "Visa, Mastercard and American Express are among the main networks. Keep the receipt: "
            "you may be asked to show it."
        ),
        tipping="Tipping is not compulsory. Around 10% is customary when you are happy.",
        source_name="Italia.it",
        source_url=(
            "https://www.italia.it/en/italy/practical-information/"
            "money-payments-and-tipping-in-italy"
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="ES",
        summary=(
            "Most shops, restaurants, hotels and museums in Spain take cards and phones, "
            "especially Visa and Mastercard."
        ),
        payment_customs="A card payment may need a minimum spend of about 10 euros.",
        tipping="Service is included. A tip is optional and usually 5\u201310% of the bill.",
        atm_notes=(
            "Cash machines are easy to find in cities, airports and stations. "
            "Withdrawals often carry a fee."
        ),
        source_name="Spain.info",
        source_url="https://www.spain.info/en/travel-tips/coins-banknotes/",
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="PT",
        summary=(
            "Restaurant bills in Portugal include service, though a small extra tip is customary."
        ),
        payment_customs="Visa, Mastercard and American Express are among the usual cards.",
        tipping=(
            "About 5\u201310% on top in restaurants. In taxis, 5\u201310% or round up to the "
            "nearest euro."
        ),
        atm_notes=(
            "Look for the signs MB (Multibanco) or ATM. Both let you withdraw cash day and night."
        ),
        source_name="Visit Portugal",
        source_url="https://www.visitportugal.com/en/node/195717",
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="NL",
        cash_level="some",
        summary=(
            "Nearly every store in the Netherlands takes debit cards. "
            "Credit cards are less widely accepted."
        ),
        payment_customs=(
            "Terminals take contactless cards and phones. Bring a debit card if you can."
        ),
        cash_usage=(
            "Carry some cash for markets and small shops. Large notes may be refused, and cash "
            "totals are rounded to 5 cents."
        ),
        tipping="Tipping is optional. About 10% is common for good service.",
        source_name="Holland.com",
        source_url=(
            "https://www.holland.com/global/tourism/getting-around/information/tipping-and-cash"
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="CZ",
        cash_level="some",
        summary=(
            "Czechia uses the koruna, not the euro. Cards are widely accepted in Prague, while "
            "some smaller places want cash."
        ),
        cash_usage=(
            "Cash totals are rounded to whole korunas. Never change money with people on the "
            "street, and keep the exchange receipt."
        ),
        tipping="Tipping is customary in restaurants, bars and cafés.",
        atm_notes=(
            "A cash machine inside a bank is the safer choice. Some private ones give poor rates."
        ),
        source_name="Visit Czechia",
        source_url=(
            "https://www.visitczechia.com/en-us/travel-info/currency-payments-prices-and-tips"
        ),
        supporting_sources=(
            "Exchange and ATMs: https://www.visitczechia.com/en-us/news/2019/04/n-money-exchange",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="TR",
        cash_level="some",
        summary=(
            "Visa and Mastercard are widely accepted in Türkiye, but shops in small villages may "
            "take only cash."
        ),
        cash_usage="Bring some lira when you travel to remote or rural places.",
        tipping=(
            "A tip is voluntary. Restaurants and cafés may not add a service, table or cover charge "
            "to the bill."
        ),
        atm_notes="Banks and cash machines are plentiful, even in many small villages.",
        source_name="GoTürkiye",
        source_url="https://camping.goturkiye.com/planning-your-trip",
        supporting_sources=(
            "Tipping and service charges: https://ticaret.gov.tr/haberler/"
            "ticaret-bakanligi-tarafindan-fiyat-etiketi-yonetmeliginde-degisiklik-yapildi",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="KR",
        cash_level="some",
        summary=(
            "Larger shops, hotels and department stores in Korea take international cards. "
            "Traditional markets and street sellers often want cash."
        ),
        cash_usage="Keep some won for small shops, markets and street food.",
        tipping=(
            "Tipping is not expected. Major hotels and upscale restaurants may add a 10% service "
            "charge."
        ),
        atm_notes=(
            "Look for the “Global” sign to use a foreign card. Machines in convenience stores "
            "often charge more."
        ),
        source_name="Visit Seoul",
        source_url="https://english.visitseoul.net/money",
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="TH",
        cash_level="often",
        summary="Cash still matters in Thailand, and almost all shops accept only baht.",
        payment_customs="Tourists most often report that a card was not accepted.",
        atm_notes=(
            "Visa, Mastercard, UnionPay and JCB cards work in cash machines. "
            "The charge depends on the bank."
        ),
        source_name="Thailand.go.th",
        source_url="https://thailand.go.th/issue-focus-detail/009_024",
        supporting_sources=(
            "Cash and card use: https://www.bot.or.th/content/dam/bot/documents/en/"
            "research-and-publications/research/payment-research/"
            "whitepaper_tourist_payment_behaviours.pdf",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="AE",
        cash_level="some",
        summary="Most businesses in Dubai take cards and phones. A little cash is still useful.",
        payment_customs="Taxis take cards or dirhams, not US dollars.",
        tipping=(
            "Tips are appreciated but not always expected. Check first whether the bill already "
            "has a service charge."
        ),
        source_name="Visit Dubai",
        source_url="https://www.visitdubai.com/plan-your-trip/currency",
        supporting_sources=("Tipping: https://www.visitdubai.com/en/articles/tipping-in-dubai",),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="CN",
        summary=(
            "Phone payment leads in China. You can link a foreign Visa or Mastercard to Alipay or "
            "WeChat Pay."
        ),
        payment_customs=(
            "Set up the app before you travel. Some hotels and shops do not take foreign cards, "
            "so look for the logo at the till."
        ),
        cash_usage="Merchants must accept cash in yuan.",
        tipping="Tipping is not practised in mainland China, and almost no one asks for a tip.",
        atm_notes="Use a cash machine that shows the logo of your card network.",
        source_name="The State Council of China",
        source_url=(
            "https://english.www.gov.cn/news/202404/11/content_WS6617c858c6d0868f4e8e5f4d.html"
        ),
        supporting_sources=(
            "Beijing guide: https://english.beijing.gov.cn/latest/specials/"
            "essentialtipsfornewarrivals/paymentservices/202408/t20240830_3785647.html",
            "Tipping: https://www.gz.gov.cn/guangzhouinternational/visitors/traveltips/content/"
            "post_3012676.html",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="IN",
        summary=(
            "Foreign cards are widely accepted in India, and paying by phone through UPI is very "
            "popular."
        ),
        payment_customs=(
            "UPI One World is a wallet for foreign visitors. You load it with a card and scan a "
            "QR code to pay in shops."
        ),
        cash_usage=(
            "Change money at airports, hotels, selected banks or changers approved by the "
            "Reserve Bank of India."
        ),
        tipping=(
            "A restaurant service charge is optional. If one is on your bill, you can ask to have "
            "it removed."
        ),
        source_name="Incredible India",
        source_url="https://www.incredibleindia.gov.in/en/faqs",
        supporting_sources=(
            "UPI One World: https://www.npci.org.in/blog/"
            "upi-one-world-your-digital-passport-to-seamless-payments-in-india",
            "Service charge: https://www.pib.gov.in/PressReleasePage.aspx?PRID=1827608",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="ID",
        cash_level="often",
        summary=(
            "Hotels, large restaurants and large stores in Indonesia take cards. Elsewhere, "
            "plan to pay cash."
        ),
        payment_customs="Visa and Mastercard are the most widely accepted cards.",
        cash_usage="Local stores in small towns and remote areas may take only cash.",
        atm_notes=(
            "Cash machines are common in cities and tourist places. Withdraw before you head "
            "somewhere remote."
        ),
        source_name="Indonesia.travel",
        source_url="https://www.indonesia.travel/gb/en/general-information/payment-system",
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="MX",
        cash_level="often",
        summary=("In Mexico City, carry a card and only the cash you need for the day."),
        cash_usage="Cash is preferred for small purchases, especially outside the big cities.",
        tipping=(
            "About 10%, or 15% for exceptional service. Some restaurants add it to the bill, so "
            "check first."
        ),
        atm_notes="You can take out pesos at cash machines at any time.",
        source_name="Mexico City Government",
        source_url="https://mexicocity.cdmx.gob.mx/e/basics-for-mexico-city-travel/?lang=en",
        supporting_sources=(
            "Small purchases: https://embamex.sre.gob.mx/australia/images/pdf/2023/"
            "Handbook_interactive.pdf",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="BR",
        summary="Most tourist services in Brazil take international credit cards.",
        cash_usage="Change money at banks, exchange offices, travel agencies or authorised hotels.",
        tipping=(
            "A tip is welcome but not mandatory. In restaurants about 10% is usual, unless the "
            "bill already includes it."
        ),
        atm_notes=(
            "Use machines inside banks or shops during the day, and do not accept help from "
            "strangers."
        ),
        source_name="Visit Brasil",
        source_url="https://visitbrasil.com/en-gb/2027/travel-info/",
        supporting_sources=(
            "ATM safety: https://www.procon.sp.gov.br/wp-content/uploads/2022/07/"
            "consumidorturistainglesjulho-brasao-2022.pdf",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="ZA",
        cash_level="some",
        summary=(
            "Major credit cards are accepted across South Africa. Carry some cash for roadside "
            "stalls and villages."
        ),
        cash_usage="Small notes and coins help with tips, and some fuel stations take only cash.",
        tipping="In restaurants, 10\u201315% of the bill is customary.",
        atm_notes=(
            "Some small towns have no cash machine. Cover your PIN and do not accept help from "
            "strangers."
        ),
        source_name="South African Tourism",
        source_url="https://www.southafrica.net/gl/en/trade/welcome/tip/money-matters",
        supporting_sources=(
            "ATM safety: https://www.capetown.travel/travelwise/safety-in-cape-town/",
        ),
        verified_at=_VERIFIED_DEC_23,
    ),
    _PaymentSpec(
        country_code="UA",
        cash_level="some",
        summary=(
            "Bank cards are widely used in Ukrainian cities, but keep enough hryvnia in cash: "
            "during power cuts card terminals may not work."
        ),
        cash_usage=(
            "US dollars and euros are the easiest to exchange. Use an official exchange booth and "
            "keep the receipt: you need it to change money back when you leave."
        ),
        atm_notes=(
            "Cash machines may be empty or stop during a power cut, and some bank cards may not be "
            "accepted. Do not let your card out of your sight, because card copying is common."
        ),
        source_name="UK Foreign, Commonwealth & Development Office",
        source_url="https://www.gov.uk/foreign-travel-advice/ukraine/safety-and-security",
        verified_at=_VERIFIED_DEC_23,
    ),
)

PAYMENT_PROFILE_COUNTRIES = frozenset(spec.country_code for spec in _PAYMENT_PROFILES)


def seed_reviewed_payment_profiles() -> tuple[int, int]:
    """Create reviewed payment profiles without overwriting a newer editorial review."""

    created = existing = 0
    for spec in _PAYMENT_PROFILES:
        country = Country.objects.get(iso2=spec.country_code)
        profile = CulturalProfile.objects.filter(country=country).first()
        if profile is not None and profile.verified_at and profile.verified_at > spec.verified_at:
            existing += 1
            continue

        if profile is None:
            profile = CulturalProfile(country=country)
            created += 1
        else:
            existing += 1

        profile.summary = spec.summary
        profile.cash_level = spec.cash_level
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
                f"Reviewed {spec.verified_at:%Y-%m-%d} from indexed excerpts of these pages.",
            )
        )
        profile.verified_at = spec.verified_at
        profile.is_published = True
        profile.full_clean()
        profile.save()

    return created, existing
