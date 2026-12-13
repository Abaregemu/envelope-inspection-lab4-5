import importlib.util
import os
import sys
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def load_service(monkeypatch, tmp_path, service):
    monkeypatch.setenv("SERVICE", service)
    monkeypatch.setenv("DB_PATH", str(tmp_path / f"{service}.db"))
    monkeypatch.setenv("RABBIT_URL", "amqp://guest:guest@localhost:5672/%2F")

    # The CI environment installs pika from requirements.txt. This fallback
    # also lets the tests be collected in minimal local Python environments.
    if "pika" not in sys.modules:
        try:
            import pika  # noqa: F401
        except ImportError:
            fake_pika = types.ModuleType("pika")
            fake_pika.URLParameters = lambda value: object()
            fake_pika.BlockingConnection = lambda params: None
            sys.modules["pika"] = fake_pika

    sys.modules.pop("service_under_test", None)
    spec = importlib.util.spec_from_file_location("service_under_test", APP_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["service_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "service",
    ["production", "image", "vision", "quality", "reporting"],
)
def test_each_microservice_health_endpoint(monkeypatch, tmp_path, service):
    module = load_service(monkeypatch, tmp_path, service)
    response = TestClient(module.app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"service": service, "status": "UP"}


def test_image_service_uploads_jpeg_and_returns_metadata(monkeypatch, tmp_path):
    module = load_service(monkeypatch, tmp_path, "image")
    monkeypatch.setattr(module, "event", lambda *args, **kwargs: {})
    response = TestClient(module.app).post(
        "/api/v1/images",
        headers={"Idempotency-Key": "test-upload-001"},
        data={"envelopeId": "ENV-TEST"},
        files={"file": ("envelope.jpg", b"\xff\xd8fake-jpeg-data", "image/jpeg")},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["imageId"].startswith("IMG-")
    assert body["envelopeId"] == "ENV-TEST"
    assert body["status"] == "STORED"
    assert "fileBase64" not in body


def test_quality_service_accepts_image_without_defects(monkeypatch, tmp_path):
    module = load_service(monkeypatch, tmp_path, "quality")
    monkeypatch.setattr(module, "event", lambda *args, **kwargs: {})
    response = TestClient(module.app).post(
        "/internal/v1/quality-decisions",
        json={"inspectionId": "INSP-TEST", "analysisId": "AN-TEST", "defects": []},
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "ACCEPTED"


def test_vision_service_returns_404_when_image_is_missing(monkeypatch, tmp_path):
    module = load_service(monkeypatch, tmp_path, "vision")

    class FakeResponse:
        status_code = 404

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url):
            return FakeResponse()

    monkeypatch.setattr(module.httpx, "AsyncClient", FakeAsyncClient)
    response = TestClient(module.app).post(
        "/internal/v1/analyses", json={"imageId": "IMG-MISSING"}
    )
    assert response.status_code == 404


def test_production_service_marks_inspection_failed_if_image_is_missing(
    monkeypatch, tmp_path
):
    module = load_service(monkeypatch, tmp_path, "production")
    monkeypatch.setattr(module, "event", lambda *args, **kwargs: {})

    class FakeResponse:
        status_code = 404

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url):
            return FakeResponse()

    monkeypatch.setattr(module.httpx, "AsyncClient", FakeAsyncClient)
    response = TestClient(module.app).post(
        "/api/v1/inspections",
        headers={"Idempotency-Key": "test-inspection-001"},
        json={
            "envelopeId": "ENV-TEST",
            "lineId": "LINE-TEST",
            "batchId": "BATCH-TEST",
            "imageId": "IMG-MISSING",
        },
    )
    assert response.status_code == 503
    assert response.json()["detail"]["title"] == "Inspection could not be completed"


def test_reporting_service_returns_empty_quality_report(monkeypatch, tmp_path):
    module = load_service(monkeypatch, tmp_path, "reporting")
    monkeypatch.setattr(module, "consume_once", lambda: None)
    response = TestClient(module.app).get("/api/v1/reports/quality")
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["accepted"] == 0
    assert response.json()["rejected"] == 0
