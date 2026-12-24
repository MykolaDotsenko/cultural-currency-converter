"""The address of a ready conversion."""

from collections.abc import Mapping
from urllib.parse import urlencode

from django.urls import reverse

RESULT_ANCHOR = "conversion-result-region"


def result_url(params: Mapping[str, object]) -> str:
    """Open the converter at its answer; the form above it would fill a phone screen."""

    return f"{reverse('converter')}?{urlencode(params)}#{RESULT_ANCHOR}"
