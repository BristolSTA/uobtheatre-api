"""
Ends a refresh token once it has been swapped for a new one, after a short grace period.
"""

from datetime import timedelta

from django.db.models import Q
from django.dispatch import receiver
from django.utils import timezone
from graphql_jwt.refresh_token.signals import refresh_token_rotated

ROTATION_GRACE_PERIOD = timedelta(minutes=1)


def get_active_refresh_token(refresh_token_model, token, context=None):
    """Get a token that isn't revoked, or whose grace period hasn't ended."""
    return refresh_token_model.objects.get(
        Q(revoked__isnull=True) | Q(revoked__gt=timezone.now()), token=token
    )


@receiver(refresh_token_rotated)
def revoke_rotated_refresh_token(sender, refresh_token, **kwargs):
    # Filtered in the database, so that this can't extend a grace period or
    # undo a logout that happened at the same time
    type(refresh_token).objects.filter(
        pk=refresh_token.pk, revoked__isnull=True
    ).update(revoked=timezone.now() + ROTATION_GRACE_PERIOD)
