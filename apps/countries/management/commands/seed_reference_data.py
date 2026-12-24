from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.countries.models import Country, CountryCurrency, Currency

SOURCE = "curated-demo-seed-v1"

_EURO_FINLAND_SOURCE = (
    "https://economy-finance.ec.europa.eu/euro/eu-countries-and-euro/finland-and-euro_en"
)
_EURO_GERMANY_SOURCE = (
    "https://economy-finance.ec.europa.eu/euro/eu-countries-and-euro/germany-and-euro_en"
)
_EURO_FRANCE_SOURCE = (
    "https://economy-finance.ec.europa.eu/euro/eu-countries-and-euro/france-and-euro_en"
)
_SWEDISH_KRONA_SOURCE = "https://www.riksbank.se/en-gb/payments--cash/what-is-money/"
_DANISH_KRONE_SOURCE = "https://www.nationalbanken.dk/en/what-we-do/stable-prices-monetary-policy-and-the-danish-economy/exchange-rates"
_NORWEGIAN_KRONE_SOURCE = "https://www.norges-bank.no/en/topics/Statistics/exchange_rates/"
_SINGAPORE_DOLLAR_SOURCE = (
    "https://www.mas.gov.sg/monetary-policy/Singapores-Monetary-Policy-Framework"
)
_CANADIAN_DOLLAR_SOURCE = "https://www.bankofcanada.ca/2026/02/what-is-money/"
_NEW_ZEALAND_DOLLAR_SOURCE = (
    "https://www.rbnz.govt.nz/en/statistics/series/reserve-bank/"
    "bank-notes-in-the-hands-of-the-public"
)
_UK_POUND_SOURCE = "https://www.bankofengland.co.uk/banknotes/current-banknotes"
_SWISS_FRANC_SOURCE = "https://www.snb.ch/en/the-snb/mandates-goals/cash"
_AUSTRALIAN_DOLLAR_SOURCE = "https://banknotes.rba.gov.au/"
_POLISH_ZLOTY_SOURCE = "https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-c/"
_UKRAINIAN_HRYVNIA_SOURCE = "https://bank.gov.ua/en/uah/obig-banknote"
_EURO_AREA_SOURCE = "https://economy-finance.ec.europa.eu/euro/eu-countries-and-euro_en"
_CZECH_KORUNA_SOURCE = "https://www.cnb.cz/en/banknotes-and-coins/coins/index.html"
_TURKISH_LIRA_SOURCE = (
    "https://www.tcmb.gov.tr/wps/wcm/connect/EN/TCMB+EN/Main+Menu/Banknotes/"
    "Banknotes+in+Circulation+and+Their+Security+Features"
)
_KOREAN_WON_SOURCE = "https://www.bok.or.kr/eng/main/contents.do?menuNo=400179"
_THAI_BAHT_SOURCE = "https://www.bot.or.th/en/our-roles/banknotes.html"
_UAE_DIRHAM_SOURCE = "https://rulebook.centralbank.ae/en/rulebook/article-56-currency-legal-tender"
_CHINESE_YUAN_SOURCE = "https://www.pbc.gov.cn/english/130721/2025080815065452537/index.html"
_INDIAN_RUPEE_SOURCE = "https://www.rbi.org.in/scripts/BS_CurrencyFAQView.aspx?Id=136"
_INDONESIAN_RUPIAH_SOURCE = (
    "https://www.bi.go.id/en/fungsi-utama/sistem-pembayaran/pengelolaan-rupiah/default.aspx"
)
_MEXICAN_PESO_SOURCE = (
    "https://www.banxico.org.mx/banknotes-and-coins/currently-banknotes-and-coins.html"
)
_BRAZILIAN_REAL_SOURCE = "https://www.bcb.gov.br/dinheirobrasileiro/en/segunda-familia-moedas.html"
_SOUTH_AFRICAN_RAND_SOURCE = "https://www.resbank.co.za/en/home/what-we-do/banknotes-and-coin"


class Command(BaseCommand):
    help = "Create the deterministic country/currency slice used by product seed data."

    @transaction.atomic
    def handle(self, *args, **options):
        countries = {
            "FI": ("FIN", "Finland", "Europe", "Northern Europe"),
            "JP": ("JPN", "Japan", "Asia", "Eastern Asia"),
            "US": ("USA", "United States", "Americas", "North America"),
            "SE": ("SWE", "Sweden", "Europe", "Northern Europe"),
            "DK": ("DNK", "Denmark", "Europe", "Northern Europe"),
            "NO": ("NOR", "Norway", "Europe", "Northern Europe"),
            "DE": ("DEU", "Germany", "Europe", "Western Europe"),
            "FR": ("FRA", "France", "Europe", "Western Europe"),
            "SG": ("SGP", "Singapore", "Asia", "South-Eastern Asia"),
            "CA": ("CAN", "Canada", "Americas", "North America"),
            "NZ": ("NZL", "New Zealand", "Oceania", "Australia and New Zealand"),
            "GB": ("GBR", "United Kingdom", "Europe", "Northern Europe"),
            "CH": ("CHE", "Switzerland", "Europe", "Western Europe"),
            "AU": ("AUS", "Australia", "Oceania", "Australia and New Zealand"),
            "PL": ("POL", "Poland", "Europe", "Eastern Europe"),
            "IT": ("ITA", "Italy", "Europe", "Southern Europe"),
            "ES": ("ESP", "Spain", "Europe", "Southern Europe"),
            "PT": ("PRT", "Portugal", "Europe", "Southern Europe"),
            "NL": ("NLD", "Netherlands", "Europe", "Western Europe"),
            "CZ": ("CZE", "Czechia", "Europe", "Central Europe"),
            "TR": ("TUR", "Türkiye", "Asia", "Western Asia"),
            "KR": ("KOR", "South Korea", "Asia", "Eastern Asia"),
            "TH": ("THA", "Thailand", "Asia", "South-Eastern Asia"),
            "AE": ("ARE", "United Arab Emirates", "Asia", "Western Asia"),
            "CN": ("CHN", "China", "Asia", "Eastern Asia"),
            "IN": ("IND", "India", "Asia", "Southern Asia"),
            "ID": ("IDN", "Indonesia", "Asia", "South-Eastern Asia"),
            "MX": ("MEX", "Mexico", "Americas", "North America"),
            "BR": ("BRA", "Brazil", "Americas", "South America"),
            "ZA": ("ZAF", "South Africa", "Africa", "Southern Africa"),
            "UA": ("UKR", "Ukraine", "Europe", "Eastern Europe"),
        }
        currencies = {
            "EUR": ("Euro", "€", 2, True, None, None),
            "JPY": ("Japanese yen", "¥", 0, True, None, None),
            "USD": ("US dollar", "$", 2, True, None, None),
            "SEK": ("Swedish krona", "kr", 2, True, None, None),
            "DKK": ("Danish krone", "kr", 2, True, None, None),
            "NOK": ("Norwegian krone", "kr", 2, True, None, None),
            "SGD": ("Singapore dollar", "S$", 2, True, None, None),
            "CAD": ("Canadian dollar", "$", 2, True, None, None),
            "NZD": ("New Zealand dollar", "$", 2, True, None, None),
            "GBP": ("Pound sterling", "£", 2, True, None, None),
            "CHF": ("Swiss franc", "CHF", 2, True, None, None),
            "AUD": ("Australian dollar", "A$", 2, True, None, None),
            "PLN": ("Polish złoty", "zł", 2, True, None, None),
            "CZK": ("Czech koruna", "Kč", 2, True, None, None),
            "TRY": ("Turkish lira", "₺", 2, True, None, None),
            "KRW": ("South Korean won", "₩", 0, True, None, None),
            "THB": ("Thai baht", "฿", 2, True, None, None),
            "AED": ("UAE dirham", "AED", 2, True, None, None),
            "CNY": ("Chinese yuan", "CN¥", 2, True, None, None),
            "INR": ("Indian rupee", "₹", 2, True, None, None),
            "IDR": ("Indonesian rupiah", "Rp", 2, True, None, None),
            "MXN": ("Mexican peso", "MX$", 2, True, None, None),
            "BRL": ("Brazilian real", "R$", 2, True, None, None),
            "ZAR": ("South African rand", "R", 2, True, None, None),
            "UAH": ("Ukrainian hryvnia", "₴", 2, True, None, None),
            "FIM": ("Finnish markka", "mk", 2, False, None, date(2001, 12, 31)),
            "FRF": ("French franc", "F", 2, False, None, date(2001, 12, 31)),
        }

        country_rows = {}
        for iso2, (iso3, name, region, subregion) in countries.items():
            country_rows[iso2], _ = Country.objects.update_or_create(
                iso2=iso2,
                defaults={
                    "iso3": iso3,
                    "name": name,
                    "official_name": name,
                    "region": region,
                    "subregion": subregion,
                    "is_active": True,
                },
            )

        currency_rows = {}
        for code, (name, symbol, minor_units, active, active_from, active_to) in currencies.items():
            currency_rows[code], _ = Currency.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "symbol": symbol,
                    "minor_units": minor_units,
                    "is_active": active,
                    "active_from": active_from,
                    "active_to": active_to,
                },
            )

        relationships = [
            (
                "FI",
                "FIM",
                True,
                None,
                date(2001, 12, 31),
                "historical_primary",
                _EURO_FINLAND_SOURCE,
            ),
            (
                "FI",
                "EUR",
                True,
                date(2002, 1, 1),
                None,
                "current_primary",
                _EURO_FINLAND_SOURCE,
            ),
            (
                "JP",
                "JPY",
                True,
                None,
                None,
                "current_primary",
                "https://www.boj.or.jp/en/about/education/oshiete/money/c02.htm",
            ),
            ("US", "USD", True, None, None, "current_primary", SOURCE),
            ("SE", "SEK", True, None, None, "current_primary", _SWEDISH_KRONA_SOURCE),
            ("DK", "DKK", True, None, None, "current_primary", _DANISH_KRONE_SOURCE),
            ("NO", "NOK", True, None, None, "current_primary", _NORWEGIAN_KRONE_SOURCE),
            ("DE", "EUR", True, None, None, "current_primary", _EURO_GERMANY_SOURCE),
            (
                "FR",
                "FRF",
                True,
                None,
                date(2001, 12, 31),
                "historical_primary",
                _EURO_FRANCE_SOURCE,
            ),
            (
                "FR",
                "EUR",
                True,
                date(2002, 1, 1),
                None,
                "current_primary",
                _EURO_FRANCE_SOURCE,
            ),
            ("SG", "SGD", True, None, None, "current_primary", _SINGAPORE_DOLLAR_SOURCE),
            ("CA", "CAD", True, None, None, "current_primary", _CANADIAN_DOLLAR_SOURCE),
            ("NZ", "NZD", True, None, None, "current_primary", _NEW_ZEALAND_DOLLAR_SOURCE),
            ("GB", "GBP", True, None, None, "current_primary", _UK_POUND_SOURCE),
            ("CH", "CHF", True, None, None, "current_primary", _SWISS_FRANC_SOURCE),
            ("AU", "AUD", True, None, None, "current_primary", _AUSTRALIAN_DOLLAR_SOURCE),
            ("PL", "PLN", True, None, None, "current_primary", _POLISH_ZLOTY_SOURCE),
            ("IT", "EUR", True, None, None, "current_primary", _EURO_AREA_SOURCE),
            ("ES", "EUR", True, None, None, "current_primary", _EURO_AREA_SOURCE),
            ("PT", "EUR", True, None, None, "current_primary", _EURO_AREA_SOURCE),
            ("NL", "EUR", True, None, None, "current_primary", _EURO_AREA_SOURCE),
            ("CZ", "CZK", True, None, None, "current_primary", _CZECH_KORUNA_SOURCE),
            ("TR", "TRY", True, None, None, "current_primary", _TURKISH_LIRA_SOURCE),
            ("KR", "KRW", True, None, None, "current_primary", _KOREAN_WON_SOURCE),
            ("TH", "THB", True, None, None, "current_primary", _THAI_BAHT_SOURCE),
            ("AE", "AED", True, None, None, "current_primary", _UAE_DIRHAM_SOURCE),
            ("CN", "CNY", True, None, None, "current_primary", _CHINESE_YUAN_SOURCE),
            ("IN", "INR", True, None, None, "current_primary", _INDIAN_RUPEE_SOURCE),
            ("ID", "IDR", True, None, None, "current_primary", _INDONESIAN_RUPIAH_SOURCE),
            ("MX", "MXN", True, None, None, "current_primary", _MEXICAN_PESO_SOURCE),
            ("BR", "BRL", True, None, None, "current_primary", _BRAZILIAN_REAL_SOURCE),
            ("ZA", "ZAR", True, None, None, "current_primary", _SOUTH_AFRICAN_RAND_SOURCE),
            ("UA", "UAH", True, None, None, "current_primary", _UKRAINIAN_HRYVNIA_SOURCE),
        ]
        for iso2, code, primary, valid_from, valid_to, role, source in relationships:
            CountryCurrency.objects.update_or_create(
                country=country_rows[iso2],
                currency=currency_rows[code],
                valid_from=valid_from,
                valid_to=valid_to,
                defaults={"is_primary": primary, "usage_role": role, "source": source},
            )

        self.stdout.write(self.style.SUCCESS("Deterministic reference data is ready."))
