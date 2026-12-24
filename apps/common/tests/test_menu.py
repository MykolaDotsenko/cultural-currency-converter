from django.urls import reverse

from apps.common.templatetags.menu import among


def test_a_page_name_is_never_found_inside_a_longer_one():
    assert among("explore", "explore price_check")
    assert not among("profile", "country_money_profile city_money_profile")
    assert not among(None, "country_money_profile")


def test_the_account_page_marks_no_section(client, django_user_model, settings):
    settings.VITE_DEV_SERVER_ENABLED = True
    client.force_login(django_user_model.objects.create_user("reader", password="long-password-1"))

    menu = client.get(reverse("profile")).content.decode().split("qa-primary-nav", 1)[1]

    assert "aria-current" not in menu.split("</nav>", 1)[0]


def test_an_inner_page_marks_its_section(client, django_user_model, settings):
    settings.VITE_DEV_SERVER_ENABLED = True
    client.force_login(django_user_model.objects.create_user("reader", password="long-password-1"))

    page = client.get(reverse("notification_inbox")).content.decode()

    assert page.split("</nav>", 1)[0].count('aria-current="true"') == 1
