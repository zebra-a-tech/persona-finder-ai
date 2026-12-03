from fastapi.testclient import TestClient
import app.main as main

client = TestClient(main.app)


def test_health_reports_provider_configuration(monkeypatch):
    monkeypatch.delenv("BRAVE_SEARCH_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CSE_ID", raising=False)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["providers"] == {"brave": False, "google_cse": False}


def test_search_requires_authorization_confirmation():
    r = client.post("/api/search", json={"full_name":"Jordan Sample","organization":"Example Co","purpose":"Authorized professional directory review","consent_confirmed":False})
    assert r.status_code == 400


def test_search_requires_organization_context():
    r = client.post("/api/search", json={"full_name":"Jordan Sample","organization":"","purpose":"Authorized professional directory review","consent_confirmed":True})
    assert r.status_code == 422


def test_category_validation(monkeypatch):
    monkeypatch.setattr(main, "build_providers", lambda: [FakeProvider("test")])
    r = client.post("/api/search", json={"full_name":"Jordan Sample","organization":"Example Co","purpose":"Authorized professional directory review","consent_confirmed":True,"categories":["everything"]})
    assert r.status_code == 422


def test_parallel_search_deduplicates_and_stores_evidence(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(main, "build_providers", lambda: [FakeProvider("A"), FakeProvider("B")])
    with TestClient(main.app) as tc:
        r = tc.post("/api/search", json={"full_name":"Jordan Sample","organization":"Example Co","purpose":"Authorized professional directory review","consent_confirmed":True,"categories":["professional"]})
        assert r.status_code == 200, r.text
        data = r.json()
        assert len(data["results"]) == 1
        assert data["results"][0]["relevance_score"] > 0
        evidence = tc.get(f"/api/history/{data['search_id']}/evidence")
        assert evidence.status_code == 200 and len(evidence.json()["items"]) == 1


class FakeProvider:
    def __init__(self, name): self.name = name
    async def search(self, query): return [{"title":"Jordan Sample — Example Co team", "url":"https://example.com/team/?utm=test", "source":self.name}]
