import pytest
from django.utils import translation


@pytest.fixture(autouse=True)
def _english_before_every_test():
    """A page in Ukrainian leaves its language switched on. The next test starts in English."""

    translation.deactivate()
    yield
    translation.deactivate()
