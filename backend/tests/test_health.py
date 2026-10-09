class TestHealthCheck:
    """Tests for GET /health"""

    def test_health_returns_200(self, client):
        """Health check endpoint returns 200 OK."""
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_response_structure(self, client):
        """Health check returns expected JSON structure."""
        response = client.get("/health")
        data = response.json()
        assert "status" in data
        assert data["status"] == "ok"

    def test_docs_hidden_when_debug_false(self, client):
        """The test deployment has DEBUG=False, so interactive docs are hidden."""
        response = client.get("/docs")
        assert response.status_code == 404

    def test_openapi_hidden_by_default(self, client):
        assert client.get("/openapi.json").status_code == 404

    def test_unknown_route_returns_404(self, client):
        """Non-existent route returns 404."""
        response = client.get("/api/v1/doesnotexist")
        assert response.status_code == 404