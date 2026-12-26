from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.test import override_settings
from django.urls import reverse


@override_settings(VITE_DEV_SERVER_ENABLED=True)
@pytest.mark.django_db
def test_saved_state_page_is_anonymous_browser_local_shell(client):
    response = client.get(reverse("saved_state"))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Saved &amp; recent" in content
    assert "kept in this browser, without an account" in content
    assert "data-device-trips" in content
    assert "data-trip-draft-template" in content
    assert "data-trip-draft-form" not in content
    assert "data-local-saved-state-page" in content
    assert 'data-comparison-url="/compare/"' in content
    assert "data-local-storage-status" in content
    assert "Checking browser storage" in content
    assert "Checking saved pairs in this browser" in content
    assert "Checking recent conversions in this browser" in content
    assert content.count("data-local-pending") >= 4
    assert "<noscript>" in content
    assert "<noscript>\n      <style>" not in content
    assert "JavaScript is needed to show what you saved in this browser." in content


@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_saved_opens_even_when_the_database_does_not_answer(client):
    with patch(
        "apps.travel.views.Currency.objects.with_guide", side_effect=OperationalError("down")
    ):
        response = client.get(reverse("saved_state"))

    assert response.status_code == 200
    assert b"data-device-trips-list" in response.content
    assert b"data-currency-name" not in response.content
