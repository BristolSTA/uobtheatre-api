from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from uobtheatre.graphql_auth.utils import revoke_user_refresh_token
from uobtheatre.users.test.factories import UserFactory

REFRESH = """
    mutation ($token: String!) {
        refreshToken(refreshToken: $token) { success token refreshToken }
    }
"""
REVOKE = """
    mutation ($token: String!) {
        revokeToken(refreshToken: $token) { success }
    }
"""


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def refresh(gql_client):
    def _refresh(token):
        response = gql_client.execute(
            REFRESH, variable_values={"token": token}
        )
        return response["data"]["refreshToken"]

    return _refresh


@pytest.fixture
def revoke(gql_client):
    def _revoke(token):
        response = gql_client.execute(REVOKE, variable_values={"token": token})
        return response["data"]["revokeToken"]["success"]

    return _revoke


def in_the_future(**kwargs):
    """Move the clock on"""
    return patch.object(
        timezone, "now", return_value=timezone.now() + timedelta(**kwargs)
    )


@pytest.mark.django_db
def test_swapped_token_stops_working_after_grace_period(user, refresh):
    old_token = user.refresh_tokens.create().token
    new_token = refresh(old_token)["refreshToken"]

    with in_the_future(seconds=61):
        assert refresh(old_token)["success"] is False
        assert refresh(new_token)["success"] is True


@pytest.mark.django_db
def test_swapped_token_works_during_grace_period(user, refresh):
    """Tabs share a token, so two of them can swap the same one at once"""
    old_token = user.refresh_tokens.create().token
    refresh(old_token)

    with in_the_future(seconds=30):
        assert refresh(old_token)["success"] is True


@pytest.mark.django_db
def test_reusing_swapped_token_does_not_extend_grace_period(user, refresh):
    old_token = user.refresh_tokens.create().token
    refresh(old_token)

    with in_the_future(seconds=30):
        refresh(old_token)

    with in_the_future(seconds=61):
        assert refresh(old_token)["success"] is False


@pytest.mark.django_db
def test_revoked_token_stops_working_immediately(user, refresh, revoke):
    token = user.refresh_tokens.create().token

    assert revoke(token) is True
    assert refresh(token)["success"] is False


@pytest.mark.django_db
def test_token_in_grace_period_can_be_revoked(user, refresh, revoke):
    old_token = user.refresh_tokens.create().token
    refresh(old_token)

    assert revoke(old_token) is True
    assert refresh(old_token)["success"] is False


@pytest.mark.django_db
def test_password_reset_ends_grace_period(user, refresh):
    old_token = user.refresh_tokens.create().token
    new_token = refresh(old_token)["refreshToken"]

    revoke_user_refresh_token(user)

    assert refresh(old_token)["success"] is False
    assert refresh(new_token)["success"] is False


@pytest.mark.django_db
@pytest.mark.parametrize("days, success", [(29, True), (31, False)])
def test_unused_token_expires_after_30_days(user, refresh, days, success):
    token = user.refresh_tokens.create()
    token.created = timezone.now() - timedelta(days=days)
    token.save()

    assert refresh(token.token)["success"] is success
