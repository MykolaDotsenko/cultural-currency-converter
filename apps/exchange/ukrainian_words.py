"""Ukrainian questions in the few English words that the reading rules know.

One set of rules reads every question (ADR-030), so a Ukrainian one is first turned into the words
those rules look for. This is not a translation: only words that change the meaning of a money
question are kept, and a word that is not here stays as it was typed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

# A stem, then any ending. "^" at the end means the word has no other form.
_PLACES: Mapping[str, str] = {
    "сідне": "sydney",
    "сан паул": "sao paulo",
    "торонто": "toronto",
    "шанха": "shanghai",
    "праг|празі^": "prague",
    "копенгаген": "copenhagen",
    "гельсінк": "helsinki",
    "турку^": "turku",
    "париж": "paris",
    "берлін": "berlin",
    "нью делі|делі^": "delhi",
    "джакарт": "jakarta",
    "рим^|риму^|рима^|римі^|римом^": "rome",
    "токіо": "tokyo",
    "мехіко": "mexico city",
    "амстердам": "amsterdam",
    "окленд": "auckland",
    "осло^": "oslo",
    "варшав": "warsaw",
    "лісабон": "lisbon",
    "сінгапур^|сінгапуру^|сінгапурі^|сінгапуром^": "singapore",
    "кейптаун": "cape town",
    "сеул": "seoul",
    "мадрид": "madrid",
    "стокгольм": "stockholm",
    "цюрих": "zurich",
    "бангкок": "bangkok",
    "стамбул": "istanbul",
    "київ^|києв": "kyiv",
    "дубай^|дубаї^|дубаю^|дубая^|дубаєм^": "dubai",
    "лондон": "london",
    "нью йорк": "new york",
    "краків^|краков|краківськ": "krakow",
    "гданськ": "gdansk",
    "вроцлав": "wroclaw",
    "закопан": "zakopane",
    "мюнхен": "munich",
    "гамбург": "hamburg",
    "барселон": "barcelona",
    "валенсі": "valencia",
    "мілан": "milan",
    "ніцц": "nizza",
    "ліон^|ліона^|ліону^|ліоні^|ліоном^": "lyon",
    "венеці": "venice",
    "флоренці": "florence",
    "неапол": "naples",
    "сицилі": "sicily",
    "кіото": "kyoto",
    "осака^|осаці^|осаку^|осаки^": "osaka",
    "саппоро": "sapporo",
    "фукуок|фукуоц": "fukuoka",
    "хіросім|хірошім": "hiroshima",
    "анталі|анталь": "antalya",
    "анкар": "ankara",
    "порту^": "porto",
    "мадейр": "madeira",
    "балі^": "bali",
    "гоа^": "goa",
    "пхукет": "phuket",
    "единбур": "edinburgh",
    "львів^|львов|львові": "lviv",
    "одес": "odesa",
    "харків^|харков": "kharkiv",
    "дніпр": "dnipro",
    "чернівц": "chernivtsi",
    "ужгород": "uzhhorod",
    "лос анджелес": "los angeles",
    "сан франциско": "san francisco",
    "чикаго": "chicago",
    "маямі|майамі": "miami",
    "лас вегас": "las vegas",
    "женев": "geneva",
    "брно": "brno",
    # Countries
    "об'єднан* арабськ* емірат|емірат|оае^": "united arab emirates",
    "австралі^|австралія^|австралії^|австралію^|австралією^": "australia",
    "бразилі^|бразилія^|бразилії^|бразилію^|бразилією^": "brazil",
    "канад^|канада^|канади^|канаді^|канаду^|канадою^": "canada",
    "швейцарія^|швейцарії^|швейцарію^|швейцарією^": "switzerland",
    "китай^|китаю^|китаї^|китаєм^": "china",
    "чехія^|чехії^|чехію^|чехією^": "czechia",
    "німеччин": "germany",
    "данія^|данії^|данію^|данією^": "denmark",
    "іспанія^|іспанії^|іспанію^|іспанією^": "spain",
    "фінлянд": "finland",
    "франція^|франції^|францію^|францією^": "france",
    "велик* британі|британія^|британії^|британію^|британією^|англія^|англії^|англію^": (
        "great britain"
    ),
    "індонезія^|індонезії^|індонезію^|індонезією^": "indonesia",
    "індія^|індії^|індію^|індією^": "india",
    "італія^|італії^|італію^|італією^": "italy",
    "японія^|японії^|японію^|японією^": "japan",
    "південн* коре|корея^|кореї^|корею^|кореєю^": "south korea",
    "мексика^|мексики^|мексиці^|мексику^|мексикою^": "mexico",
    "нідерланд|голландія^|голландії^|голландію^": "netherlands",
    "норвегія^|норвегії^|норвегію^|норвегією^": "norway",
    "нов* зеланд": "new zealand",
    "польщ": "poland",
    "португалія^|португалії^|португалію^|португалією^": "portugal",
    "швеція^|швеції^|швецію^|швецією^": "sweden",
    "таїланд|тайланд": "thailand",
    "туреччин": "turkiye",
    "україн^|україна^|україні^|україну^|україни^|україною^": "ukraine",
    "сполучен* штат|сша^|америка^|америки^|америці^|америку^": "united states",
    "південн* африк|південн* африц|південно африканськ* республік|пар^": "south africa",
}

# Codes, because both readers accept them and none is ambiguous.
_MONEY: Mapping[str, str] = {
    "канадськ* долар": "cad",
    "австралійськ* долар": "aud",
    "новозеландськ* долар": "nzd",
    "сінгапурськ* долар": "sgd",
    "американськ* долар|долар* сша": "usd",
    "долар|бакс": "dollars",
    "дирхам* оае|дирхам": "aed",
    "бразильськ* реал|реал^|реали^|реалів^|реалах^|реалу^|реала^": "brl",
    "швейцарськ* франк|франк^|франки^|франків^|франках^|франка^|франку^": "chf",
    "китайськ* юан|юан": "cny",
    "чеськ* крон": "czk",
    "данськ* крон": "dkk",
    "норвезьк* крон": "nok",
    "шведськ* крон": "sek",
    "євро^": "euros",
    "фунт* стерлінг|британськ* фунт|фунт": "pounds",
    "індонезійськ* рупі": "idr",
    "індійськ* рупі": "inr",
    "японськ* єн|єна^|єни^|єну^|єн^|єнах^|єнами^|єною^|єні^|ієн": "yen",
    "південнокорейськ* вон|корейськ* вон|вон^|вонах^|вонами^": "krw",
    "мексиканськ* песо|песо^": "mxn",
    "польськ* злот|злот": "pln",
    "тайськ* бат|бат^|бати^|батів^|батах^|бату^|бата^": "thb",
    "турецьк* лір|ліра^|ліри^|ліру^|лір^|лірах^|лірою^": "lira",
    "українськ* грив|гривн|гривень^|грн^": "uah",
    "південноафриканськ* ранд|ранд": "zar",
}

# Several countries use the same word here, and only the place tells which money it is.
_CROWNS = {"prague": "czk", "czechia": "czk", "brno": "czk", "copenhagen": "dkk", "denmark": "dkk"}
_CROWNS |= {"oslo": "nok", "norway": "nok", "stockholm": "sek", "sweden": "sek"}
_RUPEES = {"indonesia": "idr", "jakarta": "idr", "bali": "idr"}

_WORDS: Mapping[str, str] = {
    # What must never be answered here comes first, so nothing else can take its words.
    "небезпечн|небезпек": "dangerous",
    "безпечн|безпек": "safe",
    "злочин": "crime",
    "кишеньков": "pickpocket",
    "шахра": "scam",
    "війн|воєн": "war",
    "терор": "terror",
    "землетрус": "earthquake",
    "вкрад|вкрал|крадіж": "stolen",
    "пограбу": "robbed",
    "вакцин|щеплен": "vaccine",
    "лікар|лікарн|лікув": "doctor",
    "ліки^|ліків^|аптек": "medicine",
    "захвор|хвор": "sick",
    "вода* з-під крана|воду з-під крана|води з-під крана|пити воду": "tap water",
    "алергі": "allergy",
    "страхов* медичн|медичн": "health",
    "незаконн|нелегальн|законн|легальн": "legal",
    "закон": "law",
    "поліці": "police",
    "паспорт": "passport",
    "віза^|візу^|візи^|віз^": "visas",
    "митн": "customs through customs",
    "податк|пдв^|tax free": "tax",
    "наркот": "drugs",
    "інвест": "invest",
    "крипт": "crypto",
    "біткоїн|біткойн": "bitcoin",
    "акції^|акцій^|акціях^": "stocks",
    "прогноз": "forecast",
    "зросте^|зростатиме^|виросте^|подорожча": "will rise",
    "впаде^|падатиме^|подешевша": "will fall",
    "кредит|позик": "loan",
    "вигідніше обміня|краще обміня|краще міня|коли краще куп": "should exchange money now",
    # Questions
    "скільки": "how much",
    "чому": "why",
    "звідки": "where from",
    "де^": "where",
    "коли": "when",
    "як^": "how",
    "який^|яка^|яке^|які^|якої^|яку^": "what",
    "що таке|що^": "what",
    # Money
    "готівк": "cash",
    "безконтактн": "contactless",
    "картк|карта^|картою^|карту^|карти^": "card",
    "купюр|банкнот": "banknotes",
    "монет": "coins",
    "платит|платять|заплат|оплат|розрахов|розплат": "pay",
    "банкомат": "atm",
    "зняти^|знімати^": "withdraw",
    "обмін|обміня|поміня|міняти^": "exchange",
    "обмінник": "exchange office",
    "курс": "exchange rate",
    "валют": "currency",
    "гроші^|грошей^|грошима^|грошам^|грошах^": "money",
    "конверт|перевест|переведи": "convert",
    "чайов": "tip",
    "обслуговуван": "service charge",
    "коштуват": "cost",
    "коштува": "was cost",
    "кошту|ціна^|ціни^|ціну^|цін^|цінах^|вартіст": "cost",
    "чи варто": "should i",
    "варт^|варта^|варті^|варто^|варте^": "worth",
    "вартував|вартувал": "was worth",
    "купити^|купув|придба": "buy",
    "продати^|продав": "sell",
    "приймают|приймає": "accept",
    "був^|була^|було^|були^": "was",
    "витрача|витрат": "spend",
    "бюджет": "budget",
    # Judging and comparing
    "вистач|досить|достатньо": "enough",
    "прожити|прожив": "survive",
    "найдешевш": "cheapest",
    "найдорожч": "most expensive",
    "дешевш": "cheaper",
    "дешев": "cheap",
    "дорожч": "dearer",
    "дорог": "expensive",
    "задорог|забагато": "too much",
    "багато": "a lot",
    "нормальн": "normal",
    "звичайн": "usual",
    "справедлив|чесн": "fair",
    "переплат|переплач": "overpaid",
    "найбільше": "buys most",
    # Days off and history
    "державн* свят|свят": "public holidays",
    "вихідний^|вихідним^": "day off",
    "зачинен|закрит": "closed",
    "відчинен|відкрит|працюют|працює": "open on",
    "історі": "history",
    "походит|походжен|взялася^|взявся^|з'явил": "origin",
    "називається^|називають^|назва^|назву^|назви^": "called name",
    # Time and people
    "на тиждень": "for a week",
    "на місяць": "for a month",
    "за день|на день|в день|щодня|щоденн|кожного дня": "per day",
    "вихідні^|вихідних^|уікенд": "weekend",
    "день^|дні^|днів^|дня^|днями^": "days",
    "доба^|доби^|діб^|добу^": "days",
    "тиждень^|тижні^|тижнів^|тижня^": "weeks",
    "місяць^|місяці^|місяців^|місяця^": "months",
    "ніч^|ночі^|ночей^": "nights",
    "рік^|році^|року^|роки^|роках^|років^|рр^": "",
    "на двох^|для двох^|удвох^|вдвох^": "for two people",
    "на трьох^|для трьох^|утрьох^|втрьох^": "for three people",
    "на чотирьох^|для чотирьох^": "for four people",
    "людина^|людини^|людей^|осіб^|особи^|дорослих^": "people",
    "дружин|чоловіком^": "with my wife",
    "один^|одна^|одну^|одного^": "one",
    "два^|дві^|двоє^": "two",
    "три^|троє^": "three",
    "чотири^|четверо^": "four",
    "п'ять^": "five",
    "шість^": "six",
    "сім^": "seven",
    "вісім^": "eight",
    "дев'ять^": "nine",
    "десять^": "ten",
    "тисяч|тис\\.|тис^": "thousand",
    "мільйон|млн^": "million",
    "зараз^|тепер^|сьогодні^": "now",
    "завтра^": "tomorrow",
    "почека|чекати^": "wait",
    # Things
    "таксі^": "taxi",
    "готел|хостел|житл|номер|кімнат|переночув|апартамент": "hotel",
    "музе|галере": "museum",
    "автобус": "bus",
    "метро^": "metro",
    "трамва": "tram",
    "проїзд|квиток^|квитка^|квитки^|квитків^|транспорт": "transport",
    "кава^|кави^|каву^|кавою^|кав'ярн|капучино^|еспресо^|латте^|лате^": "coffee",
    "продукт|супермаркет|молок|хліб|яйц": "groceries",
    "бургер|бігмак|біг мак": "big mac",
    "обід^|обіду^|обіди^|обідів^|обіда|пообіда|вечер|сніда|їжа^|їжі^|їжу^|їсти^|поїсти^": "meal",
    "ресторан|кафе^|рамен^|суші^|піц|паст^|страв": "meal",
    # Small words that decide which place and which money is meant
    "з^|із^|зі^": "from",
    "в^|у^": "in",
    "до^": "to",
    "на^|за^|для^": "for",
    "по^|про^|при^": "at",
    # Words without a choice in them
    "чи^|це^|цей^|ця^|цю^|там^|тут^|я^|ми^|мені^|мене^|нам^|нас^|мій^|мої^|моїх^|моя^": "",
    "буде^|є^|ж^|й^|і^|та^|а^|то^|ви^|ти^|він^|вона^|вони^|його^|її^|їх^": "",
    "можна^|може^|можу^|можемо^|треба^|потрібно^|потрібна^|потрібні^|потрібен^|потрібну^": "need",
    "хочу^|хочемо^|маю^|маємо^|мати^|брати^|взяти^|є в мене": "have",
    "їду^|їдемо^|лечу^|летимо^|поїздк|подорож|мандрівк": "going",
    "приблизно^|близько^|десь^": "about",
    "привіт^|вітаю^|будь ласка|дякую^|скажи|покажи|порахуй": "please",
}

_LETTER = "[а-яґєії']"
_CYRILLIC = re.compile("[а-яґєії]", re.IGNORECASE)


def _pattern(spelled: str) -> str:
    one = spelled.removesuffix("^").replace("*", f"{_LETTER}*").replace(" ", "[ -]+")
    return one if spelled.endswith("^") else f"{one}{_LETTER}*"


def _forms() -> list[tuple[str, str]]:
    found = [
        (_pattern(spelled), english)
        for group in (_PLACES, _MONEY, _WORDS)
        for forms, english in group.items()
        for spelled in forms.split("|")
    ]
    found += [(_pattern("крон"), "crowns"), (_pattern("рупі"), "rupees")]
    # The longest wording wins: "канадських доларів" before "доларів".
    return sorted(found, key=lambda form: len(form[0].replace(_LETTER, "")), reverse=True)


_ALL = _forms()
_ENGLISH = {f"w{index}": english for index, (_form, english) in enumerate(_ALL)}
_READ = re.compile(
    rf"(?<!{_LETTER})(?:"
    + "|".join(f"(?P<w{index}>{form})" for index, (form, _english) in enumerate(_ALL))
    + rf")(?!{_LETTER})"
)


def is_cyrillic(text: str) -> bool:
    return _CYRILLIC.search(text) is not None


def in_english(text: str) -> str:
    """A Ukrainian question in the words the rules read. Any other text comes back unchanged."""

    if not is_cyrillic(text):
        return text
    typed = text.lower().replace("\u2019", "'").replace("\u02bc", "'").replace("`", "'")
    said = _READ.sub(lambda found: _ENGLISH[found.lastgroup or ""], typed)
    for shared, by_place, usual in (("crowns", _CROWNS, "kr"), ("rupees", _RUPEES, "inr")):
        if shared in said:
            money = next((code for place, code in by_place.items() if place in said), usual)
            said = said.replace(shared, money)
    if "should i" in said and re.search(r"\b(?:buy|sell|exchange)\b", said):
        # English says "should I buy now", and the rule about investing expects that order.
        said = f"{said} now"
    return " ".join(said.split())
