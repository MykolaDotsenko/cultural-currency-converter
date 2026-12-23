import pytest
from django.template import Context, Template

from apps.common.country_text import country_in_sentence


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("United States", "the United States"),
        ("United Kingdom", "the United Kingdom"),
        ("Netherlands", "the Netherlands"),
        ("Japan", "Japan"),
    ],
)
def test_country_names_read_naturally_in_a_sentence(name, text):
    assert country_in_sentence(name) == text


def test_the_template_filter_still_escapes_the_name():
    template = Template("{% load country_names %}Paying in {{ name|in_sentence }}")

    assert template.render(Context({"name": "United <b>"})) == "Paying in the United &lt;b&gt;"
