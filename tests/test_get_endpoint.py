import importlib

import pytest

import app as app_module


def test_get_returns_wiki_image(monkeypatch):
    """Monkeypatch `search_wikipedia` to return a result with an image and verify
    the `/get` endpoint includes `wiki_image` in its JSON response."""

    fake_wiki = {
        "title": "Pandemic",
        "summary": "An epidemic that has spread across a large region.",
        "image_url": "https://upload.wikimedia.org/example/pandemic.jpg",
        "url": "https://en.wikipedia.org/wiki/Pandemic",
    }

    # Patch the function in the app module
    monkeypatch.setattr("app.search_wikipedia", lambda q: fake_wiki)

    client = app_module.app.test_client()
    resp = client.post("/get", json={"message": "pandemic"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data is not None
    # The app returns the image under the key 'wiki_image'
    assert data.get("wiki_image") == fake_wiki["image_url"]
