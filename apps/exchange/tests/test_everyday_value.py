"""Everyday prices are arranged side by side, never compared or invented."""

from apps.exchange.everyday_value import (
    MAX_EVERYDAY_ROWS,
    build_everyday_rows,
    build_side_by_side_rows,
)


def _price(label: str, category: str) -> dict[str, object]:
    return {"label": label, "category": category}


def test_comparable_rows_come_first_and_keep_both_prices():
    rows = build_everyday_rows(
        [_price("Home ticket", "transit")],
        [_price("Coffee there", "coffee"), _price("Ticket there", "transit")],
    )

    assert [(row.category, bool(row.source)) for row in rows] == [
        ("Transit", True),
        ("Coffee", False),
    ]
    assert rows[0].destination["label"] == "Ticket there"


def test_other_and_unknown_categories_are_never_paired():
    for category in ("other", "future"):
        (row,) = build_everyday_rows([_price("A", category)], [_price("B", category)])
        assert row.source is None
        assert row.category == ""


def test_one_source_price_is_used_once_and_rows_stay_few():
    rows = build_everyday_rows(
        [_price("Home coffee", "coffee")],
        [_price(str(number), "coffee") for number in range(5)],
    )

    assert len(rows) == MAX_EVERYDAY_ROWS
    assert [bool(row.source) for row in rows] == [True, False, False]


def test_no_destination_price_means_no_rows():
    assert build_everyday_rows([_price("Home coffee", "coffee")], []) == ()


def test_side_by_side_rows_keep_what_only_one_place_has():
    rows = build_side_by_side_rows(
        [_price("Left food", "groceries"), _price("Left ticket", "transit")],
        [_price("Right coffee", "coffee"), _price("Right ticket", "transit")],
    )

    assert [(row.category, bool(row.left), bool(row.right)) for row in rows] == [
        ("Transit", True, True),
        ("Coffee", False, True),
        ("Groceries", True, False),
    ]
