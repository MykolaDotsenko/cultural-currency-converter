"""Whether useful actions are counted, who may read the numbers and whom to write about data."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from config.environment import ConfigurationError


@dataclass(frozen=True, slots=True)
class MeasurementConfig:
    enabled: bool = False
    readers: frozenset[str] = frozenset()
    contact: str = ""


def load_measurement_config(environ: Mapping[str, str]) -> MeasurementConfig:
    wanted = environ.get("PRODUCT_MEASUREMENT_ENABLED", "").strip().lower()
    if wanted not in {"", "true", "false"}:
        raise ConfigurationError("PRODUCT_MEASUREMENT_ENABLED must be true or false.")
    contact = environ.get("PRIVACY_CONTACT", "").strip()
    if contact:
        try:
            validate_email(contact)
        except ValidationError as exc:
            raise ConfigurationError("PRIVACY_CONTACT must be one email address.") from exc
    readers = (name.strip() for name in environ.get("PRODUCT_MEASUREMENT_READERS", "").split(","))
    return MeasurementConfig(
        enabled=wanted == "true",
        readers=frozenset(name for name in readers if name),
        contact=contact,
    )
