def test_health_endpoints_are_public(client):
    assert client.get("/api/v1/health/live").status_code == 200
    assert client.get("/api/v1/health/ready").status_code == 200


def test_domain_routes_require_authentication(client):
    assert client.get("/api/v1/projects").status_code == 401
    assert client.get("/api/v1/modules").status_code == 401
