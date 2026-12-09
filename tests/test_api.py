
import io

from fastapi.testclient import TestClient
from PIL import Image

import app.main as main


client = TestClient(main.app)


def make_png():
    image = Image.new("RGB", (800, 600), "blue")
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_health_reports_provider_configuration(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_ID", raising=False)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["providers"] == {
        "tavily": False,
        "brave": False,
        "google_cse": False
    }
    assert response.json()["image_analysis"] is True


def test_health_reports_tavily_configuration(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_ID", raising=False)

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["providers"]["tavily"] is True
    assert response.json()["providers"]["brave"] is False
    assert response.json()["providers"]["google_cse"] is False


def test_search_requires_authorization_confirmation():
    response = client.post(
        "/api/search",
        json={
            "full_name": "Jordan Sample",
            "organization": "Example Co",
            "purpose": "Authorized professional directory review",
            "consent_confirmed": False
        }
    )

    assert response.status_code == 400


def test_search_requires_organization_context():
    response = client.post(
        "/api/search",
        json={
            "full_name": "Jordan Sample",
            "organization": "",
            "purpose": "Authorized professional directory review",
            "consent_confirmed": True
        }
    )

    assert response.status_code == 422


def test_category_validation(monkeypatch):
    monkeypatch.setattr(
        main,
        "build_providers",
        lambda: [FakeProvider("test")]
    )

    response = client.post(
        "/api/search",
        json={
            "full_name": "Jordan Sample",
            "organization": "Example Co",
            "purpose": "Authorized professional directory review",
            "consent_confirmed": True,
            "categories": ["everything"]
        }
    )

    assert response.status_code == 422


def test_parallel_search_deduplicates_and_stores_evidence(
    monkeypatch,
    tmp_path
):
    monkeypatch.setattr(
        main,
        "DB_PATH",
        tmp_path / "test.db"
    )

    monkeypatch.setattr(
        main,
        "build_providers",
        lambda: [
            FakeProvider("A"),
            FakeProvider("B")
        ]
    )

    with TestClient(main.app) as test_client:
        response = test_client.post(
            "/api/search",
            json={
                "full_name": "Jordan Sample",
                "organization": "Example Co",
                "purpose": "Authorized professional directory review",
                "consent_confirmed": True,
                "categories": ["professional"]
            }
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["results"]) == 1
        assert data["results"][0]["relevance_score"] > 0

        evidence = test_client.get(
            f"/api/history/{data['search_id']}/evidence"
        )

        assert evidence.status_code == 200
        assert len(evidence.json()["items"]) == 1


def test_image_analysis_accepts_valid_png():
    response = client.post(
        "/api/images/analyze",
        files={
            "file": (
                "test.png",
                make_png(),
                "image/png"
            )
        },
        data={
            "consent_confirmed": "true"
        }
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["status"] == "success"
    assert data["image_properties"]["format"] == "PNG"
    assert data["image_properties"]["width"] == 800
    assert data["image_properties"]["height"] == 600
    assert "GPS coordinates" in data["privacy_notice"]


def test_image_analysis_requires_consent():
    response = client.post(
        "/api/images/analyze",
        files={
            "file": (
                "test.png",
                make_png(),
                "image/png"
            )
        },
        data={
            "consent_confirmed": "false"
        }
    )

    assert response.status_code == 400


def test_image_analysis_rejects_invalid_image():
    response = client.post(
        "/api/images/analyze",
        files={
            "file": (
                "invalid.png",
                b"this is not a real image",
                "image/png"
            )
        },
        data={
            "consent_confirmed": "true"
        }
    )

    assert response.status_code == 422


def test_image_analysis_rejects_unsupported_file_type():
    response = client.post(
        "/api/images/analyze",
        files={
            "file": (
                "document.pdf",
                b"fake document",
                "application/pdf"
            )
        },
        data={
            "consent_confirmed": "true"
        }
    )

    assert response.status_code == 415


def test_image_analysis_rejects_oversized_upload():
    oversized_file = b"x" * (main.MAX_IMAGE_SIZE + 1)

    response = client.post(
        "/api/images/analyze",
        files={
            "file": (
                "large.png",
                oversized_file,
                "image/png"
            )
        },
        data={
            "consent_confirmed": "true"
        }
    )

    assert response.status_code == 413


class FakeProvider:
    def __init__(self, name):
        self.name = name

    async def search(self, query):
        return [
            {
                "title": "Jordan Sample — Example Co team",
                "url": "https://example.com/team/?utm=test",
                "source": self.name
            }
        ]
