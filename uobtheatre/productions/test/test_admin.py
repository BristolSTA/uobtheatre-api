import pytest

from uobtheatre.productions.test.factories import PerformanceFactory
from uobtheatre.users.test.factories import UserFactory


@pytest.mark.django_db
def test_email_users_view_requires_staff_login(client):
    url = f"/admin/productions/performance/email/{PerformanceFactory().pk}/"

    response = client.get(url)
    assert response.status_code == 302
    assert "/admin/login/" in response.url


@pytest.mark.django_db
def test_email_users_view_requires_change_permission(client):
    client.force_login(UserFactory(is_staff=True))
    url = f"/admin/productions/performance/email/{PerformanceFactory().pk}/"

    assert client.get(url).status_code == 403


@pytest.mark.django_db
def test_email_users_view_allowed_for_superuser(client):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    url = f"/admin/productions/performance/email/{PerformanceFactory().pk}/"

    assert client.get(url).status_code == 200
