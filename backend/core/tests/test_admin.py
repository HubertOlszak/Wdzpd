import pytest

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "url",
    [
        "/admin/accounts/user/",
        "/admin/accounts/user/add/",
        "/admin/dictionaries/category/",
        "/admin/organizations/organization/add/",
        "/admin/events/event/add/",
        "/admin/signups/signup/",
    ],
)
def test_admin_pages_open(client, administrator, url):
    client.force_login(administrator)

    assert client.get(url).status_code == 200


def test_admin_edits_user(client, administrator, volunteer):
    client.force_login(administrator)

    assert client.get(f"/admin/accounts/user/{volunteer.pk}/change/").status_code == 200
