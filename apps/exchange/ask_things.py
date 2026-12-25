"""Things and services that people ask about by name and that have no checked price or fact here.

Knowing the word is what makes an honest answer possible: "no checked price for a beer yet" instead
of the price of something else. Everything is matched the way `ask.plain_text` leaves a question.
"""

from __future__ import annotations

from collections.abc import Mapping

from django.utils.translation import gettext_lazy

# Asked about, and not in the four words above it: the question itself names it.
SOMETHING_ELSE = "other"

# The name to show, then the words that mean it. The order settles which one a question means when
# two words start at the same place.
THINGS: Mapping[str, tuple[str, str]] = {
    "beer": (gettext_lazy("Beer"), r"beers?|pints?(?: of beer)?|lagers?|craft beer"),
    "wine": (
        gettext_lazy("Wine"),
        r"(?:(?:a )?(?:glass|bottle) of )?(?:wine|prosecco|champagne)s?",
    ),
    "drinks": (
        gettext_lazy("Drinks"),
        r"cocktails?|drinks?|alcohol|spritz|whisk(?:e)?y|vodka|a night out|juice|cola|coke|tea",
    ),
    "water": (
        gettext_lazy("Water"),
        r"(?:(?:a )?bottles? of )?(?:mineral |bottled )?(?<!tap )water",
    ),
    "sweets": (
        gettext_lazy("Ice cream and sweets"),
        r"ice ?creams?|gelato|pastr(?:y|ies)|croissants?|cakes?|desserts?|chocolates?|pastel de nata",
    ),
    "haircut": (gettext_lazy("A haircut"), r"haircuts?|hairdressers?|barbers?"),
    "beauty": (gettext_lazy("A beauty treatment"), r"manicures?|pedicures?|facials?|waxing"),
    "hostel": (gettext_lazy("A hostel bed"), r"hostels?(?: beds?)?|dorm(?: beds?|itory)?s?|bunks?"),
    "pass": (
        gettext_lazy("A travel pass"),
        r"(?:(?:day|week(?:ly)?|month(?:ly)?|metro|bus|transport|transit|travel|tourist|\d-day) )pass(?:es)?"
        r"|travelcards?|oyster(?: card)?|suica|navigo",
    ),
    "storage": (
        gettext_lazy("Luggage storage"),
        r"luggage storage|left luggage|(?:luggage )?lockers?",
    ),
    "rickshaw": (gettext_lazy("A rickshaw"), r"(?:auto.?)?rickshaws?|tuk.?tuks?"),
    "sim": (
        gettext_lazy("A SIM card and mobile data"),
        r"e-?sims?|sim(?: ?cards?)?|mobile (?:data|internet|plan)|roaming|local (?:number|sim)",
    ),
    "fuel": (gettext_lazy("Petrol"), r"petrol|gasoline|gas(?: station)?|fuel|diesel"),
    "rent": (
        gettext_lazy("Rent for a home"),
        r"(?:monthly )?rents?(?! a (?:car|bike|scooter))|(?:to )?rent(?:ing)? (?:an? )?(?:flat|apartment|studio|room)"
        r"|apartments?|flats?(?! white)|studio flat|buy(?:ing)? (?:an? )?(?:house|home)",
    ),
    "laundry": (
        gettext_lazy("Laundry"),
        r"laundr(?:y|ies|omats?|ettes?)|dry cleaning|wash(?:ing)? clothes",
    ),
    "parking": (gettext_lazy("Parking"), r"parking|car parks?|park (?:a|my|the) car"),
    "car": (
        gettext_lazy("Car hire"),
        r"car (?:hire|rental)s?|(?:rent(?:ing)?|hir(?:e|ing)|rental) (?:an? )?(?:car|cars)|rental car",
    ),
    "bike": (
        gettext_lazy("Bike or scooter hire"),
        r"(?:(?:rent(?:ing)?|hir(?:e|ing)) (?:an? )?)?(?:bikes?|bicycles?|scooters?|motorbikes?)(?: (?:hire|rental))?",
    ),
    "train": (
        gettext_lazy("A train between cities"),
        r"(?:high.speed )?trains?(?: (?:ticket|fare|ride|pass)s?)?|shinkansen|tgv|eurostar|railway|interrail"
        r"|(?:jr|rail) pass|intercity bus|coach ticket|flixbus",
    ),
    "flight": (
        gettext_lazy("Flights"),
        r"flights?|plane tickets?|airfares?|fly(?:ing)?|air tickets?|baggage|luggage",
    ),
    "transfer": (
        gettext_lazy("The way from the airport"),
        r"(?:(?:bus|metro|train|taxi|uber|cab|transfer|shuttle) )?(?:from |to )?(?:the )?airports?"
        r"(?: (?:transfer|shuttle|express|train|bus|taxi))?s?",
    ),
    "boat": (
        gettext_lazy("A boat trip"),
        r"ferr(?:y|ies)|boats?(?: trip)?|gondolas?|cruises?|vaporetto",
    ),
    "sights": (
        gettext_lazy("This attraction"),
        r"disneyland(?: paris)?|disney(?:sea)?|universal studios|alhambra|zoos?|aquariums?|theme parks?"
        r"|water ?parks?|temples?|castles?|palaces?|attractions?|entrance fees?|theat(?:re|er)s?|operas?"
        r"|concerts?|football (?:match(?:es)?|tickets?)",
    ),
    "tour": (
        gettext_lazy("Tours"),
        r"(?:guided |walking |city |day )?(?:tours?|excursions?)|tour guides?",
    ),
    "cinema": (gettext_lazy("The cinema"), r"cinemas?|movies?(?: tickets?)?|films?"),
    "ski": (gettext_lazy("A ski pass"), r"ski(?:ing)?(?: ?pass(?:es)?| lifts?)?|lift pass(?:es)?"),
    "massage": (gettext_lazy("A massage"), r"massages?|spas?|onsen|saunas?|hammams?"),
    "sunbed": (
        gettext_lazy("A sunbed"),
        r"(?:sun ?beds?|sun ?loungers?|beach (?:chair|umbrella)s?)",
    ),
    "dentist": (gettext_lazy("The dentist"), r"dentists?|dental(?: \w+)?|(?:tooth )?fillings?"),
    "gym": (gettext_lazy("A gym"), r"gyms?|fitness"),
    "clothes": (
        gettext_lazy("Clothes and shoes"),
        r"clothes|clothing|shoes?|sneakers|jeans|t-?shirts?|jackets?|dress(?:es)?|scar(?:f|ves)|bags?(?! of groc)",
    ),
    "souvenir": (
        gettext_lazy("Souvenirs"),
        r"souvenirs?|magnets?|gifts?|carpets?|rugs?|jewell?ery|perfumes?|umbrellas?|sunglasses",
    ),
    "tech": (
        gettext_lazy("Electronics"),
        r"i ?phones?|laptops?|macbooks?|electronics|playstation|cameras?",
    ),
    "smoking": (gettext_lazy("Cigarettes"), r"cigarettes?|tobacco|vapes?|marlboro"),
    "single_food": (
        gettext_lazy("This food"),
        r"fish and chips|meat|chicken|beef|fish|cheese|fruits?|vegetables|bananas?|apples?|potato(?:es)?|rice|butter|baguettes?",
    ),
    "school": (
        gettext_lazy("Studies and child care"),
        r"tuition|universit(?:y|ies)|kindergartens?|nurser(?:y|ies)|schools?|courses?",
    ),
    "bills": (
        gettext_lazy("Household bills"),
        r"electricity|utilit(?:y|ies)|bills|internet|wi-?fi",
    ),
}

# Wallets, banks and cards. We know how people pay in a place, never whether one brand works.
SERVICES: Mapping[str, tuple[str, str]] = {
    "apple-pay": ("Apple Pay", r"apple ?pay"),
    "google-pay": ("Google Pay", r"google ?pay|g ?pay"),
    "samsung-pay": ("Samsung Pay", r"samsung ?pay"),
    "alipay": ("Alipay", r"ali ?pay"),
    "wechat-pay": ("WeChat Pay", r"we ?chat(?: ?pay)?"),
    "paypal": ("PayPal", r"pay ?pal"),
    "revolut": ("Revolut", r"revolut"),
    "wise": ("Wise", r"wise(?: card)?"),
    "n26": ("N26", r"n26"),
    "monobank": ("monobank", r"monobank|mono bank"),
    "monzo": ("Monzo", r"monzo"),
    "unionpay": ("UnionPay", r"union ?pay"),
    "pumb": ("PUMB", r"pumb"),
    "oschadbank": ("Oschadbank", r"oschad ?bank"),
    "privatbank": ("PrivatBank", r"privat ?bank|privat ?24"),
    "american-express": ("American Express", r"amex|american express"),
    "mastercard": ("Mastercard", r"master ?card"),
    "visa": ("Visa", r"visa(?= (?:card|debit|credit))|visa(?= (?:or|and) master)"),
    "blik": ("BLIK", r"blik"),
}


def thing_name(key: str) -> str:
    """How a thing is written in the reader's language, or an empty string for any other text."""

    return str(THINGS[key][0]) if key in THINGS else ""


def service_name(key: str) -> str:
    return SERVICES[key][0] if key in SERVICES else ""
