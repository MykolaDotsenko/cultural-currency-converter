from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.contrib.auth.models import AnonymousUser, User
from django.core.cache import cache
from django.test import RequestFactory

from apps.exchange.ai_quota import AIQuotaSurface, consume_ai_quota


@pytest.fixture(autouse=True)
def reset_quota_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def small_limits():
    limits = {AIQuotaSurface.EXPLANATION: 1, AIQuotaSurface.CAMERA: 1}
    with patch("apps.exchange.ai_quota._LIMITS", limits):
        yield


def _request(*, user=None, remote_addr="203.0.113.8"):
    request = RequestFactory().post("/", REMOTE_ADDR=remote_addr)
    request.user = user or AnonymousUser()
    return request


def test_people_behind_one_address_have_separate_budgets(small_limits):
    first, second = User(pk=1), User(pk=2)

    assert consume_ai_quota(_request(user=first), AIQuotaSurface.CAMERA) is None
    assert consume_ai_quota(_request(user=second), AIQuotaSurface.CAMERA) is None
    refusal = consume_ai_quota(_request(user=first), AIQuotaSurface.CAMERA)

    assert refusal is not None
    assert refusal.status == 429


def test_changing_address_does_not_reset_an_account_budget(small_limits):
    user = User(pk=1)

    assert consume_ai_quota(_request(user=user), AIQuotaSurface.EXPLANATION) is None
    moved = _request(user=user, remote_addr="198.51.100.4")

    assert consume_ai_quota(moved, AIQuotaSurface.EXPLANATION) is not None


def test_camera_and_explanations_are_counted_separately(small_limits):
    request = _request()

    assert consume_ai_quota(request, AIQuotaSurface.EXPLANATION) is None
    assert consume_ai_quota(request, AIQuotaSurface.CAMERA) is None


def test_refusal_says_when_to_return_and_the_next_window_is_open(small_limits):
    request = _request()
    with patch("apps.exchange.ai_quota.timezone.now") as now:
        now.return_value = datetime(2026, 12, 22, 10, 3, 30, tzinfo=UTC)
        assert consume_ai_quota(request, AIQuotaSurface.EXPLANATION) is None
        refusal = consume_ai_quota(request, AIQuotaSurface.EXPLANATION)
        assert refusal is not None
        assert refusal.retry_after == 390
        assert "about 7 minutes" in refusal.detail

        now.return_value = datetime(2026, 12, 22, 10, 10, tzinfo=UTC)
        assert consume_ai_quota(request, AIQuotaSurface.EXPLANATION) is None


def test_unavailable_cache_never_leaves_the_provider_unmetered():
    with patch("apps.exchange.ai_quota.cache.add", side_effect=ConnectionError):
        refusal = consume_ai_quota(_request(), AIQuotaSurface.EXPLANATION)

    assert refusal is not None
    assert refusal.status == 503


def test_cache_key_contains_no_account_or_address():
    # Longer than the hour number in the key, so the two can never match by chance.
    account = 987654321012
    with patch("apps.exchange.ai_quota.cache.add", return_value=True) as add:
        consume_ai_quota(_request(), AIQuotaSurface.EXPLANATION)
        consume_ai_quota(_request(user=User(pk=account)), AIQuotaSurface.EXPLANATION)

    keys = [call.args[0] for call in add.call_args_list]
    assert "203.0.113.8" not in keys[0]
    assert str(account) not in keys[1]
