"""Every tool asks on top and answers right below (ADR-062)."""

import pytest

from apps.culture.tests.test_life_in_money import visit as visit


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


ANSWERS = {
    "life_in_money": ({"country": "FI", "born": "1980"}, 'id="life-title"'),
    "time_machine": ({"country": "FI", "year": "1972", "amount": "100"}, 'id="time-machine-title"'),
    "family_sum": ({"country": "IT", "year": "1965", "amount": "80000"}, 'id="keepsake-title"'),
    "trip_in_year": (
        {"from": "FI", "to": "JP", "amount": "600", "year": "1971"},
        'id="trip-in-year-title"',
    ),
}


@pytest.mark.django_db
@pytest.mark.parametrize("name", ANSWERS)
def test_the_fields_stand_between_the_question_and_the_answer(visit, name):
    query, answer = ANSWERS[name]
    _response, text = visit(name=name, **query)

    main = text.split("<main")[1].split("<footer")[0]
    assert main.count("<h1") == 1
    assert main.count('class="qa-tool-form') >= 1
    assert main.index("<h1") < main.index("qa-tool-form__fields") < main.index(answer)
