"""Time windows in the brand's own timezone, shared by lists and counts."""
from datetime import timedelta

from django.utils import timezone

from rest_framework.exceptions import ValidationError

PERIODS = ("today", "7d", "30d", "all")


def period_start(brand, period):
    """The first moment of the period, or None for all time."""
    if period not in PERIODS:
        raise ValidationError(
            {"period": [f"Choose one of: {', '.join(PERIODS)}."]})
    if period == "all":
        return None
    today = timezone.now().astimezone(brand.zone).replace(
        hour=0, minute=0, second=0, microsecond=0)
    days = {"today": 0, "7d": 6, "30d": 29}[period]
    return today - timedelta(days=days)
