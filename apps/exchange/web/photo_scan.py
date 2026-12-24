"""Read the amounts in one uploaded photo. Shared by the price check and by saved trips."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django import forms
from django.http import HttpRequest
from django.utils.translation import gettext as _

from apps.exchange.ai_quota import AIQuotaRefusal, AIQuotaSurface, consume_ai_quota
from apps.exchange.camera import MAX_CAMERA_UPLOAD_BYTES, CameraImageError, CameraNoAmountFound
from apps.exchange.camera_service import (
    CameraExtractionService,
    CameraFeatureDisabled,
    CameraProviderUnavailable,
    CameraScanDelivery,
    build_camera_extraction_service,
)

CameraServiceFactory = Callable[[], CameraExtractionService]


class CameraUploadForm(forms.Form):
    # Without `capture` a phone offers both the camera and the pictures it already holds.
    image = forms.FileField(
        label=_("Photo or screenshot"),
        error_messages={"required": _("Choose a photo first.")},
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp", "class": "qa-file-input"}
        ),
    )

    def clean_image(self):
        image = self.cleaned_data["image"]
        if image.size <= 0:
            raise forms.ValidationError(_("Choose an image to scan."))
        if image.size > MAX_CAMERA_UPLOAD_BYTES:
            raise forms.ValidationError(_("Image is too large. Use an image up to 8 MiB."))

        content_type = str(getattr(image, "content_type", "") or "").split(";", 1)[0].lower()
        if content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise forms.ValidationError(_("Use a JPEG, PNG or WebP image."))
        return image


@dataclass(frozen=True, slots=True)
class PhotoScan:
    """What came of one photo. Without a delivery the status says why; the form holds mistakes."""

    status: int = 200
    delivery: CameraScanDelivery | None = None
    refusal: AIQuotaRefusal | None = None
    unavailable: bool = False


def scan_photo(
    request: HttpRequest,
    form: CameraUploadForm,
    *,
    expected_currency: str,
    service_factory: CameraServiceFactory | None = None,
) -> PhotoScan:
    if not form.is_valid():
        return PhotoScan(status=422)
    upload = form.cleaned_data["image"]
    raw = upload.read(MAX_CAMERA_UPLOAD_BYTES + 1)

    refusal = consume_ai_quota(request, AIQuotaSurface.CAMERA)
    if refusal is not None:
        return PhotoScan(status=refusal.status, refusal=refusal)
    try:
        delivery = (service_factory or build_camera_extraction_service)().scan(
            raw,
            content_type=str(getattr(upload, "content_type", "") or ""),
            expected_currency=expected_currency,
        )
    except (CameraImageError, CameraNoAmountFound) as exc:
        form.add_error("image", str(exc))
        return PhotoScan(status=422)
    except (CameraFeatureDisabled, CameraProviderUnavailable):
        return PhotoScan(status=503, unavailable=True)
    return PhotoScan(delivery=delivery)
