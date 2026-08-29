"""Opt-in integration tests for a running TTube environment."""

import os
import uuid

import pytest
import requests


if os.getenv("RUN_INTEGRATION_TESTS", "false").lower() != "true":
    pytest.skip(
        "Set RUN_INTEGRATION_TESTS=true after starting Compose or AKS.",
        allow_module_level=True,
    )


CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:5001")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5002")
UPLOAD_URL = os.getenv("UPLOAD_URL", "http://localhost:5003")
AUTH_URL = os.getenv("AUTH_URL", "http://localhost:5004")
COMMENTS_URL = os.getenv("COMMENTS_URL", "http://localhost:5005")
TIMEOUT = float(os.getenv("TEST_TIMEOUT_SECONDS", "5"))


def get(url, **kwargs):
    return requests.get(url, timeout=TIMEOUT, **kwargs)


@pytest.mark.integration
@pytest.mark.parametrize(
    "service_url",
    [CATALOG_URL, FRONTEND_URL, UPLOAD_URL, AUTH_URL, COMMENTS_URL],
)
def test_all_services_are_healthy(service_url):
    correlation_id = f"integration-{uuid.uuid4()}"
    response = get(f"{service_url}/health", headers={"X-Correlation-ID": correlation_id})

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.headers["X-Correlation-ID"] == correlation_id
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.integration
@pytest.mark.parametrize(
    "service_url",
    [CATALOG_URL, FRONTEND_URL, UPLOAD_URL, AUTH_URL, COMMENTS_URL],
)
def test_all_services_are_ready(service_url):
    response = get(f"{service_url}/ready")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ready"


@pytest.mark.integration
def test_catalog_returns_a_video_collection():
    response = get(f"{CATALOG_URL}/videos")
    assert response.status_code == 200
    assert isinstance(response.json()["videos"], list)


@pytest.mark.integration
@pytest.mark.parametrize(
    "service_url",
    [CATALOG_URL, FRONTEND_URL, UPLOAD_URL, AUTH_URL, COMMENTS_URL],
)
def test_metrics_are_exposed(service_url):
    response = get(f"{service_url}/metrics")
    assert response.status_code == 200
    assert "text/plain" in response.headers["Content-Type"]


@pytest.mark.integration
def test_upload_requires_login():
    response = requests.post(
        f"{UPLOAD_URL}/add-video",
        data={"title": "Missing file"},
        allow_redirects=False,
        timeout=TIMEOUT,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


@pytest.mark.integration
def test_comment_create_and_read_transaction():
    video_id = f"integration-{uuid.uuid4()}"
    text = "Automated integration test comment"
    create_response = requests.post(
        f"{COMMENTS_URL}/comments/{video_id}",
        json={"text": text, "username": "integration-test"},
        timeout=TIMEOUT,
    )
    read_response = get(f"{COMMENTS_URL}/comments/{video_id}")

    assert create_response.status_code == 201
    assert read_response.status_code == 200
    assert any(comment["text"] == text for comment in read_response.json())


@pytest.mark.integration
def test_registration_creates_a_shared_login_session():
    username = f"test-{uuid.uuid4().hex[:12]}"
    password = f"Test-{uuid.uuid4().hex}!"
    browser = requests.Session()
    registration = browser.post(
        f"{AUTH_URL}/register",
        data={"username": username, "password": password},
        allow_redirects=False,
        timeout=TIMEOUT,
    )
    frontend = browser.get(f"{FRONTEND_URL}/videos", timeout=TIMEOUT)

    assert registration.status_code == 302
    assert frontend.status_code == 200
    assert username in frontend.text
