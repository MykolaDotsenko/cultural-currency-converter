from __future__ import annotations

from django.apps import AppConfig
from django.forms import ChoiceField
from django.utils.translation import gettext_lazy


class CommonConfig(AppConfig):
    name = "apps.common"

    def ready(self) -> None:
        # An old link can carry a choice that is gone. Django would print its code to the person.
        ChoiceField.default_error_messages["invalid_choice"] = gettext_lazy(
            "Choose one from the list."
        )
