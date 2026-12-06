"""PhotosClient, the HTTP client, against a fake HTTP session: no network."""
import pytest

from videotag.credentials import Credentials
from videotag.synology import PhotosClient

LOGIN = Credentials("svc-account", "s3cret-pass", "https://nas.example.com")


@pytest.fixture
def client():
    return PhotosClient(LOGIN)


def test_the_description_of_an_item_photos_no_longer_has_is_none(client, monkeypatch):
    monkeypatch.setattr(client, "_call", lambda api, method, **params: {"list": []})
    assert client.item_description(99) is None


def test_the_description_of_an_item_is_its_text(client, monkeypatch):
    monkeypatch.setattr(client, "_call", lambda api, method, **params: {"list": [{"additional": {"description": "Mine."}}]})
    assert client.item_description(1) == "Mine."
