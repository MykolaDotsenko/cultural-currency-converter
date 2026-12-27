"""Build the everyday prices that come with the release from open official statistics.

The script never downloads anything. A maintainer reads the terms of each source, fetches the files
named in ``RAW_FILES`` into one folder, reviews them, then runs::

    python scripts/build_everyday_prices.py --raw folder --retrieved 2026-12-24

``openpyxl`` and ``xlrd`` are needed for the Swiss and the Japanese workbook. The application itself
does not use them. ``us.csv`` is the exception: the four rows copied by hand from the page, because
that office refuses scripts. Every source allows commercial reuse when it is named; ``LICENCES`` says how.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
from calendar import monthrange
from collections.abc import Callable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

OUTPUT = Path(__file__).resolve().parent.parent / "apps/culture/data/everyday_prices.json"

RAW_FILES = {
    "avgprice.csv": "https://github.com/ONSdigital/cpi-items-actions",
    "metadata.csv": "https://github.com/ONSdigital/cpi-items-actions",
    "gb_quotes.csv": (
        "https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/"
        "consumerpriceindicescpiandretailpricesindexrpiitemindicesandpricequotes"
    ),
    "jp.xls": "https://www.e-stat.go.jp/en/stat-search/file-download?statInfId=000040545258&fileKind=4",
    "ca.json": "https://www150.statcan.gc.ca/t1/wds/rest/getDataFromCubePidCoordAndLatestNPeriods",
    "sg.json": (
        "https://data.gov.sg/api/action/datastore_search"
        "?resource_id=d_e9ef18f5c10191a1798c49b7ae88d37f&limit=200"
    ),
    "ua.json": (
        "https://stat.gov.ua/sdmx/workspaces/default:integration/registry/sdmx/3.0/data/dataflow/"
        "SSSU/DF_PRICE_CHANGE_CONSUMER_GOODS_SERVICE/~/AVG_CONS_PRCS._Z.*.*.M"
        "?lastNObservations=1"
    ),
    "mx.csv": "https://www.inegi.org.mx/app/preciospromedio/?bs=18A",
    "mx_cancun.csv": "https://www.inegi.org.mx/app/preciospromedio/?bs=18A",
    "cz.csv": "https://data.csu.gov.cz/api/dotaz/v1/data/vybery/CEN0101NT01?format=CSV",
    "ch.xlsx": "https://dam-api.bfs.admin.ch/hub/api/dam/assets/37071026/master",
    "nz.csv": "https://www.stats.govt.nz/information-releases/selected-price-indexes-november-2026/",
    "us.csv": (
        "https://www.bls.gov/regions/mid-atlantic/data/"
        "averageretailfoodandenergyprices_usandnortheast_table.htm"
    ),
    "tr.csv": (
        "https://data.humdata.org/dataset/7d7224ed-eff6-421f-9f96-9c8d43905f3c/resource/"
        "1e2fc8c9-a192-4019-96fa-9280554d6488/download/wfp_food_prices_tur.csv"
    ),
    "bigmac.csv": (
        "https://raw.githubusercontent.com/TheEconomist/big-mac-data/master/source-data/"
        "big-mac-source-data-v2.csv"
    ),
}
SOURCES = {
    "GB": (
        "Office for National Statistics",
        "https://www.ons.gov.uk/economy/inflationandpriceindices/articles/"
        "shoppingpricescomparisontool/latest",
    ),
    "QUOTES": ("Office for National Statistics, price quotes", RAW_FILES["gb_quotes.csv"]),
    "JP": ("Statistics Bureau of Japan, Retail Price Survey", RAW_FILES["jp.xls"]),
    "CA": (
        "Statistics Canada",
        "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1810024501",
    ),
    "SG": (
        "Singapore Department of Statistics",
        "https://data.gov.sg/datasets/d_e9ef18f5c10191a1798c49b7ae88d37f/view",
    ),
    "UA": (
        "State Statistics Service of Ukraine",
        "https://stat.gov.ua/en/datasets/changes-prices-tariffs-consumer-goods-services",
    ),
    "MX": ("INEGI, average consumer prices", RAW_FILES["mx.csv"]),
    "CZ": ("Czech Statistical Office", RAW_FILES["cz.csv"]),
    "CH": ("Swiss Federal Statistical Office", RAW_FILES["ch.xlsx"]),
    "NZ": ("Stats NZ", RAW_FILES["nz.csv"]),
    "US": ("U.S. Bureau of Labor Statistics", RAW_FILES["us.csv"]),
    "TR": (
        "World Food Programme, data of the Turkish Statistical Institute",
        "https://data.humdata.org/dataset/wfp-food-prices-for-turkiye",
    ),
    "BURGER": ("The Economist, Big Mac index", "https://github.com/TheEconomist/big-mac-data"),
}
LICENCES = {
    "GB": "Open Government Licence v3.0",
    "QUOTES": "Open Government Licence v3.0; the middle half is worked out here",
    "JP": "Government of Japan Standard Terms of Use 2.0 (compatible with CC BY 4.0)",
    "CA": "Statistics Canada Open Licence",
    "SG": "Singapore Open Data Licence v1.0",
    "UA": "CC BY 4.0",
    "MX": "INEGI free-use terms (commercial use allowed, source named)",
    "CZ": "CC BY 4.0; the basket is derived from the published averages",
    "CH": "OPEN-BY: open use, source named",
    "NZ": "CC BY 4.0",
    "US": "Public domain",
    "TR": "CC BY 3.0 IGO; the basket is derived from the published averages",
    "BURGER": "CC BY 4.0",
}
BURGER_COUNTRIES = {
    "JPN": "JP", "FIN": "FI", "SWE": "SE", "DNK": "DK", "NOR": "NO", "DEU": "DE", "FRA": "FR",
    "NLD": "NL", "ITA": "IT", "ESP": "ES", "PRT": "PT", "CHE": "CH", "GBR": "GB", "POL": "PL",
    "CZE": "CZ", "UKR": "UA", "TUR": "TR", "USA": "US", "CAN": "CA", "MEX": "MX", "BRA": "BR",
    "AUS": "AU", "NZL": "NZ", "SGP": "SG", "KOR": "KR", "THA": "TH", "CHN": "CN", "IND": "IN",
    "IDN": "ID", "ARE": "AE", "ZAF": "ZA",
}  # fmt: skip
CENT, WHOLE = Decimal("0.01"), Decimal(1)
# What one bag holds, in litres, kilograms and pieces.
BASKET = {"milk": Decimal(1), "bread": Decimal("0.5"), "rice": Decimal(1), "eggs": Decimal(12)}
BASKET_DETAIL = "1 litre of milk, 500 g of bread, 1 kg of rice and 12 eggs"
Row = dict[str, Any]


def month_end(year: int, month: int) -> str:
    return date(year, month, monthrange(year, month)[1]).isoformat()


def rounded(value: Decimal, step: Decimal = CENT) -> str:
    return format(value.quantize(step, rounding=ROUND_HALF_UP), "f")


def price(
    source: str,
    category: str,
    label: str,
    low: Decimal,
    high: Decimal | None = None,
    *,
    observed: str,
    detail: str,
    city: str = "",
    step: Decimal = CENT,
    **more: Any,
) -> Row:
    name, url = SOURCES[source]
    row = {
        "country": more.pop("country", source),
        "city": city,
        "category": category,
        "label": label,
        "detail": detail,
        "amount_low": rounded(low, step),
        "observed_at": observed,
        "source_name": name,
        "source_url": url,
        "licence": LICENCES[source],
    } | more
    if high is not None and rounded(high, step) != row["amount_low"]:
        row["amount_high"] = rounded(high, step)
    return row


def basket(source: str, packs: dict[str, tuple[Decimal, Decimal]], **more: Any) -> Row:
    """Price one bag from averages. A pack is its price and how much of the thing it holds."""

    if packs.keys() != BASKET.keys():
        raise ValueError(f"{source}: the basket needs {', '.join(BASKET)}.")
    total = sum((cost / held * BASKET[thing] for thing, (cost, held) in packs.items()), Decimal(0))
    return price(
        source,
        "groceries",
        "Bag of basic groceries",
        total,
        detail=BASKET_DETAIL,
        parts={
            thing: {"price": str(cost), "holds": str(held)} for thing, (cost, held) in packs.items()
        },
        **more,
    )


def table(path: Path, encoding: str = "utf-8-sig") -> list[list[str]]:
    with path.open(encoding=encoding, newline="") as file:
        return list(csv.reader(file))


def united_kingdom(raw: Path) -> list[Row]:
    rows = table(raw / "avgprice.csv")
    year, month, _day = map(int, rows[0][-1].split("-"))
    found = {row[0]: Decimal(row[-1]) for row in rows[1:] if row[-1]}
    sizes = {row[1]: row[10] for row in table(raw / "metadata.csv")}
    expected = {
        "Milk - cow's (semi-skimmed, fresh)": "1136 ml",
        "Bread - sliced white": "800 g",
        "Rice - basmati or jasmine": "750 g",
        "Eggs - free-range": "12 pack",
    }
    if any(sizes[name] != size for name, size in expected.items()):
        raise ValueError("GB: a pack changed its size.")
    milk, bread, rice, eggs = (found[name] for name in expected)
    observed = month_end(year, month)
    return [
        price(
            "GB", "coffee", "Coffee, takeaway or in a café",
            found["Hot drink (takeaway)"], found["Restaurant coffee"],
            observed=observed, detail="Average price of a takeaway hot drink and of a café coffee",
        ),
        price(
            "GB", "casual_meal", "Main course in a pub or restaurant",
            found["Pub meal - main course"], found["Restaurant meal - main course"],
            observed=observed, detail="Average price of a main course, without a drink",
        ),
        basket(
            "GB",
            {
                "milk": (milk, Decimal("1.136")),
                "bread": (bread, Decimal("0.8")),
                "rice": (rice, Decimal("0.75")),
                "eggs": (eggs, Decimal(12)),
            },
            observed=observed,
        ),
    ]  # fmt: skip


def middle_half(prices: list[Decimal]) -> tuple[Decimal, Decimal]:
    """From the first quarter to the third, so that one odd place moves neither end."""

    first, _middle, third = statistics.quantiles(prices, n=4, method="inclusive")
    return Decimal(first), Decimal(third)


# The index knows regions, not cities. London is a region of its own; the other two are named as such.
QUOTE_REGIONS = (("2", "london", "in London"), ("12", "edinburgh", "across Scotland"),
                 ("9", "manchester", "across North West England"))  # fmt: skip


def price_quotes(raw: Path) -> list[Row]:
    """The prices that the collectors of the consumer price index wrote down in three regions."""

    with (raw / "gb_quotes.csv").open(encoding="latin-1", newline="") as file:
        quotes = [
            row
            for row in csv.DictReader(file)
            if row["VALIDITY"] == "True" and Decimal(row["PRICE"]) > 0
        ]
    (month,) = {row["QUOTE_DATE"] for row in quotes}

    def seen(region: str, *items: str) -> list[Decimal]:
        found = [
            Decimal(row["PRICE"])
            for row in quotes
            if row["REGION"] == region and row["CS_ID"] in items
        ]
        if len(found) < 40:  # Fewer would say little about a whole city.
            raise ValueError(f"GB: too few prices from region {region}.")
        return found

    rows: list[Row] = []
    for region, city, place in QUOTE_REGIONS:
        coffee = seen(region, "220121", "220329")
        meals = seen(region, "220107", "220128")
        common = {
            "country": "GB",
            "city": city,
            "observed": month_end(int(month[:4]), int(month[4:])),
        }
        rows += [
            price(
                "QUOTES", "coffee", "Coffee, takeaway or in a café", *middle_half(coffee),
                detail=f"Half of {len(coffee)} prices seen {place} are in this range", **common,
            ),
            price(
                "QUOTES", "casual_meal", "Main course in a pub or restaurant", *middle_half(meals),
                detail=f"Without a drink; half of {len(meals)} prices seen {place} are in this range", **common,
            ),
        ]  # fmt: skip
    return rows


def japan(raw: Path) -> list[Row]:
    import xlrd  # type: ignore[import-untyped]

    sheet = xlrd.open_workbook(raw / "jp.xls").sheet_by_index(0)
    names = [str(name).strip() for name in sheet.row_values(11)]
    rows: list[Row] = []
    for city, heading, place in (
        ("tokyo", "Ku-area of", "central Tokyo"),
        ("kyoto", "Kyoto", "Kyoto"),
        ("nara", "Nara", "Nara"),
        ("osaka", "Osaka", "Osaka"),
        ("sapporo", "Sapporo", "Sapporo"),
        ("fukuoka", "Fukuoka", "Fukuoka"),
        ("hiroshima", "Hiroshima", "Hiroshima"),
    ):
        column = names.index(heading)
        found = {
            int(row[7]): Decimal(str(row[column]))
            for row in (sheet.row_values(at) for at in range(12, sheet.nrows))
            if isinstance(row[7], float) and isinstance(row[column], float)
        }
        common: dict[str, Any] = {"city": city, "observed": month_end(2026, 11), "step": WHOLE}
        rows += [
            price(
                "JP", "coffee", "Coffee in a self-service or a classic café",
                found[2165], found[2162], detail=f"Average price of one cup in {place}", **common,
            ),
            price(
                "JP", "casual_meal", "Ramen to a fried pork set meal", found[2102], found[2142],
                detail=f"Average prices of the two dishes in {place}", **common,
            ),
            basket(
                "JP",
                {
                    "milk": (found[1303], Decimal(1)),
                    "bread": (found[1021], Decimal(1)),
                    "rice": (found[1002], Decimal(5)),
                    "eggs": (found[1341], Decimal(10)),
                },
                **common,
            ),
        ]  # fmt: skip
    return rows


def canada(raw: Path) -> list[Row]:
    members = {"13": "milk", "20": "eggs", "56": "bread", "94": "rice"}
    found, periods = {}, set()
    for answer in json.loads((raw / "ca.json").read_text()):
        point = answer["object"]["vectorDataPoint"][-1]
        area, member = answer["object"]["coordinate"].split(".")[:2]
        if area != "11":
            raise ValueError("CA: expected the average for Canada.")
        found[members[member]] = Decimal(str(point["value"]))
        periods.add(point["refPer"])
    (period,) = periods
    year, month, _day = map(int, period.split("-"))
    holds = {"milk": "1", "bread": "0.675", "rice": "2", "eggs": "12"}
    return [
        basket(
            "CA",
            {thing: (found[thing], Decimal(held)) for thing, held in holds.items()},
            observed=month_end(year, month),
        )
    ]


def singapore(raw: Path) -> list[Row]:
    records = json.loads((raw / "sg.json").read_text())["result"]["records"]
    found = {
        row["DataSeries"].strip(): Decimal(row["2026Nov"])
        for row in records
        if row["2026Nov"] != "na"
    }
    common = {"city": "singapore", "observed": month_end(2026, 11)}
    return [
        price(
            "SG", "coffee", "Coffee at a food stall",
            found["Coffee/Tea Without Milk (Per Cup)"],
            found["Coffee/Tea With Condensed Milk (Per Cup)"],
            detail="Average price of a cup without milk and with condensed milk", **common,
        ),
        price(
            "SG", "casual_meal", "Meal at a food stall",
            found["Economical Rice (1 Meat & 2 Vegetables) (Per Plate)"],
            found["Prawn Noodles (Per Bowl)"],
            detail="Average prices from rice with meat and vegetables to prawn noodles", **common,
        ),
        basket(
            "SG",
            {
                "milk": (found["Fresh Milk (Per Litre)"], Decimal(1)),
                "bread": (found["Wholemeal Bread (Per 400 Gram)"], Decimal("0.4")),
                "rice": (found["Premium Thai Rice (Per 5 Kilogram)"], Decimal(5)),
                "eggs": (found["Hen Eggs (Per 10)"], Decimal(10)),
            },
            **common,
        ),
    ]  # fmt: skip


# The office publishes averages by region. Kyiv is a region of its own; Lviv and Odesa stand in
# wider ones, so their prices say that they are the average of the region.
UKRAINIAN_REGIONS = (
    ("kyiv", "UA80000000000093317", "in Kyiv"),
    ("lviv", "UA46000000000026241", "in the Lviv region"),
    ("odesa", "UA51000000000030770", "in the Odesa region"),
)


def ukraine(raw: Path) -> list[Row]:
    data = json.loads((raw / "ua.json").read_text(encoding="utf-8"))["data"]
    structure = data["structures"][0] if "structures" in data else data["structure"]
    dimensions = structure["dimensions"]["series"]
    place = {one["id"]: index for index, one in enumerate(dimensions)}
    values = {name: [one["id"] for one in dimensions[at]["values"]] for name, at in place.items()}
    periods = [
        one.get("value") or one["id"] for one in structure["dimensions"]["observation"][0]["values"]
    ]
    found = {}
    for key, series in data["dataSets"][0]["series"].items():
        part = [int(index) for index in key.split(":")]
        region = values["REGION"][part[place["REGION"]]]
        goods = values["GOODS_SERVICES_TYPE"][part[place["GOODS_SERVICES_TYPE"]]]
        when, seen = max(series["observations"].items(), key=lambda pair: periods[int(pair[0])])
        found[region, goods] = (periods[int(when)], Decimal(seen[0] or 0))
    # Milk is published by weight; a litre weighs about 1.03 kg.
    wanted = {
        "milk": ("01_1_4_1_59", "0.971"),
        "bread": ("01_1_1_2_6", "0.5"),
        "rice": ("01_1_1_1_1", "1"),
        "eggs": ("01_1_4_7_73", "10"),
    }
    rows = []
    for city, region, where in UKRAINIAN_REGIONS:
        (period,) = {found[region, code][0] for code, _held in wanted.values()}
        year, month = period.split("-M")
        common = {"city": city, "observed": month_end(int(year), int(month))}
        bag = basket(
            "UA",
            {
                thing: (found[region, code][1], Decimal(held))
                for thing, (code, held) in wanted.items()
            },
            **common,
        )
        if city != "kyiv":
            bag["detail"] = f"{bag['detail']}. Average prices {where}"
        ride = price(
            "UA", "transit", "Ride on city transport", found[region, "07_3_2_281"][1],
            detail=f"Average fare {where}", **common,
        )  # fmt: skip
        rows += [bag, ride]
    return rows


def mexico(raw: Path) -> list[Row]:
    return [
        *mexican_city(raw / "mx.csv", "01", "mexico-city"),
        *mexican_city(raw / "mx_cancun.csv", "48", "cancun"),
    ]


def mexican_city(file: Path, code: str, city: str) -> list[Row]:
    rows = [row for row in table(file, "latin-1")[7:] if len(row) > 15]
    if {row[3] for row in rows} != {code}:
        raise ValueError(f"MX: expected only prices of {city}.")

    def seen(kind: str, *units: str) -> list[Decimal]:
        return [Decimal(row[13]) for row in rows if row[10] == kind and row[15].strip() in units]

    # A combined order is written down as a pack in some places and as an order in others.
    meals = seen("Loncherías, fondas, torterías y taquerías", "ORDEN", "PAQ")
    first, third = middle_half(meals)
    eggs = []
    for row in rows:
        if row[10] == "Huevo" and row[15].strip() in {"PAQ", "DOCENA"}:
            pieces = [
                int(word)
                for word in row[12].replace("C/", " ").replace("PZAS", " ").split()
                if word.isdigit()
            ]
            eggs.append(Decimal(row[13]) / (pieces[-1] if pieces else 12))
    common = {"city": city, "observed": month_end(int(rows[0][0]), int(rows[0][1]))}
    return [
        price(
            "MX", "casual_meal", "Lunch at a fonda, taco or torta place",
            first, third, step=WHOLE,
            detail=f"One order with a drink; half of {len(meals)} places are in this range", **common,
        ),
        basket(
            "MX",
            {
                "milk": (statistics.median(seen("Leche pasteurizada y fresca", "LT")), Decimal(1)),
                "bread": (statistics.median(seen("Pan de caja", "KG")), Decimal(1)),
                "rice": (statistics.median(seen("Arroz", "KG")), Decimal(1)),
                "eggs": (rounded_money(statistics.median(eggs)), Decimal(1)),
            },
            step=WHOLE, **common,
        ),
    ]  # fmt: skip


def rounded_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def czechia(raw: Path) -> list[Row]:
    rows = table(raw / "cz.csv")[1:]
    if {row[3] for row in rows if row[4]} < {"listopad 2026"}:
        raise ValueError("CZ: November 2026 is missing.")
    found = {row[2]: Decimal(row[4]) for row in rows if row[3] == "listopad 2026" and row[4]}
    return [
        basket(
            "CZ",
            {
                "milk": (found["Mléko polotučné pasterované [1 l]"], Decimal(1)),
                "bread": (found["Chléb konzumní kmínový [1 kg]"], Decimal(1)),
                "rice": (found["Rýže loupaná dlouhozrnná [1 kg]"], Decimal(1)),
                "eggs": (found["Vejce slepičí čerstvá [10 ks]"], Decimal(10)),
            },
            observed=month_end(2026, 11),
            step=WHOLE,
        )
    ]


def switzerland(raw: Path) -> list[Row]:
    import openpyxl  # type: ignore[import-untyped]

    sheet = openpyxl.load_workbook(raw / "ch.xlsx", data_only=True).worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    found = {str(row[0]).strip(): row[3] for row in rows if row[0] and len(row) > 3}
    period = next(row[0] for row in rows if hasattr(row[0], "year"))
    observed = month_end(period.year, period.month)
    return [
        price(
            "CH", "coffee", "Espresso in a café", Decimal(str(found["Espresso"])),
            observed=observed, detail="Average price of one cup",
        ),
        price(
            "CH", "casual_meal", "Dish of the day in a restaurant",
            Decimal(str(found["Tagesteller"])),
            observed=observed, detail="Average price, without a drink",
        ),
    ]  # fmt: skip


def new_zealand(raw: Path) -> list[Row]:
    found = {
        row[7]: Decimal(row[2])
        for row in table(raw / "nz.csv")
        if row[1] == "2026.11" and "Selected Monthly Weighted Average Prices" in row[6]
    }
    observed = month_end(2026, 11)
    return [
        price(
            "NZ", "coffee", "Takeaway coffee", found["Coffee, takeway, each"],
            observed=observed, detail="Average price of one cup",
        ),
        price(
            "NZ", "casual_meal", "Takeaway lunch",
            found["Bread rolls, filled, hot, each"],
            found["Fish and chips, One fish/chips"],
            observed=observed, detail="Average prices of a hot filled roll and of fish and chips",
        ),
        basket(
            "NZ",
            {
                "milk": (found["Milk - standard homogenised, 2 litres"], Decimal(2)),
                "bread": (found["Bread - white sliced loaf, 600g"], Decimal("0.6")),
                "rice": (found["Rice - long grain, white (supermarket only), 1kg"], Decimal(1)),
                "eggs": (found["Eggs, dozen"], Decimal(12)),
            },
            observed=observed,
        ),
    ]  # fmt: skip


def united_states(raw: Path) -> list[Row]:
    head, *rows = table(raw / "us.csv")
    found = {(row[0], row[1]): Decimal(row[-1]) for row in rows}
    year, month = map(int, head[-1].split("-"))
    # One pound is 0.4536 kg and one gallon 3.785 litres.
    return [
        basket(
            "US",
            {
                "milk": (found["Milk, fresh, whole, fortified", "gal"], Decimal("3.785")),
                "bread": (found["Bread, white, pan", "lb"], Decimal("0.4536")),
                "rice": (found["Rice, white, long grain, uncooked", "lb"], Decimal("0.4536")),
                "eggs": (found["Eggs, grade A, large", "doz"], Decimal(12)),
            },
            observed=month_end(year, month),
        )
    ]


def turkiye(raw: Path) -> list[Row]:
    with (raw / "tr.csv").open(encoding="utf-8", newline="") as file:
        rows = [row for row in csv.DictReader(file) if "national average" in row["market"]]
    newest = max(row["date"] for row in rows)
    found = {
        (row["commodity"], row["unit"]): Decimal(row["price"])
        for row in rows
        if row["date"] == newest and row["pricetype"] == "Retail" and row["priceflag"] == "actual"
    }
    year, month, _day = map(int, newest.split("-"))
    return [
        basket(
            "TR",
            {
                "milk": (found["Milk (pasteurized)", "L"], Decimal(1)),
                "bread": (found["Bread (common)", "KG"], Decimal(1)),
                "rice": (found["Rice", "KG"], Decimal(1)),
                "eggs": (found["Eggs", "Unit"], Decimal(1)),
            },
            observed=month_end(year, month),
        )
    ]


def burgers(raw: Path) -> list[Row]:
    newest: dict[str, tuple[str, Decimal]] = {}
    with (raw / "bigmac.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            code = BURGER_COUNTRIES.get(row["iso_a3"])
            if code and row["date"] > newest.get(code, ("",))[0]:
                newest[code] = row["date"], Decimal(row["local_price"])
    if newest.keys() != set(BURGER_COUNTRIES.values()):
        raise ValueError("A country has no burger price.")
    return [
        price(
            "BURGER", "burger",
            # India sells no beef Big Mac; the index uses its chicken burger instead.
            "Chicken Maharaja Mac" if code == "IN" else "Big Mac",
            amount, observed=observed, country=code,
            detail="",
        )
        for code, (observed, amount) in sorted(newest.items())
    ]  # fmt: skip


BUILDERS: tuple[Callable[[Path], list[Row]], ...] = (
    united_kingdom, price_quotes, japan, canada, singapore, ukraine, mexico, czechia, switzerland, new_zealand,
    united_states, turkiye, burgers,
)  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--retrieved", type=date.fromisoformat, required=True)
    options = parser.parse_args()

    rows = [row for build in BUILDERS for row in build(options.raw)]
    if any(date.fromisoformat(row["observed_at"]) > options.retrieved for row in rows):
        raise ValueError("A price is newer than the day it was fetched.")
    payload = {
        "retrieved": options.retrieved.isoformat(),
        "files": {
            name: {
                "url": url,
                "sha256": hashlib.sha256((options.raw / name).read_bytes()).hexdigest(),
            }
            for name, url in RAW_FILES.items()
        },
        "prices": rows,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(rows)} prices written to {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
