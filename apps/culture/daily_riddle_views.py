from __future__ import annotations

from datetime import date

from django import forms
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.culture.daily_riddle import FIRST_DAY, play, riddle_of
from apps.culture.daily_riddle_presentation import build_riddle_component, parse_tried
from apps.culture.link_pictures import landmark_picture_url
from apps.exchange.forms import parse_amount_text


def _asked_day(text: str) -> date:
    """A day that has had its riddle. The riddle of tomorrow stays a secret until tomorrow."""

    today = timezone.localdate()
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return today
    return day if FIRST_DAY <= day <= today else today


@require_GET
def daily_riddle(request: HttpRequest) -> HttpResponse:
    day = _asked_day(request.GET.get("day", ""))
    riddle = riddle_of(day)
    guesses = parse_tried(request.GET.get("tried", "")) or ()
    tries = play(riddle, guesses)
    error, typed = "", ""
    if "guess" in request.GET:
        typed = request.GET["guess"][:20]
        try:
            guess = parse_amount_text(typed, minor_units=2)
            if guess <= 0:
                raise forms.ValidationError(_("Enter a sum above zero."))
            if guess in guesses:
                raise forms.ValidationError(_("You have tried this sum already."))
        except forms.ValidationError as exc:
            error = " ".join(exc.messages)
        else:
            tries = play(riddle, (*guesses, guess))
            typed = ""
    component = build_riddle_component(riddle, tries, is_today=day == timezone.localdate())
    context: dict[str, object] = {
        "riddle": component | {"error": error, "typed": typed},
        "share_url": request.build_absolute_uri(str(component["share_path"])),
    }
    scene = component["scene"]
    if isinstance(scene, dict):
        context["social_preview"] = {
            "url": request.build_absolute_uri(
                landmark_picture_url(str(component["country_code"]), riddle.trip.year)
            ),
            "alt": scene["landmark"],
        }
    return render(request, "pages/daily_riddle.html", context, status=422 if error else 200)
