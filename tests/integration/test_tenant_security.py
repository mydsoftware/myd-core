from sqlalchemy.orm import Session

from myd_core.database.models import Principal, Tenant
from myd_core.database.session import get_db
from myd_core.identity.security import issue_token


def bootstrap(client):
    response = client.post(
        "/api/v1/identity/bootstrap",
        headers={"X-MYD-Bootstrap-Token": "test-bootstrap-secret"},
        json={"tenant_name": "Tenant One", "principal_name": "Owner One"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def create_second_tenant_token(client):
    override = client.app.dependency_overrides[get_db]
    generator = override()
    db: Session = next(generator)
    try:
        tenant = Tenant(name="Tenant Two")
        db.add(tenant)
        db.flush()
        principal = Principal(tenant_id=tenant.id, display_name="Owner Two")
        db.add(principal)
        db.commit()
        db.refresh(tenant)
        db.refresh(principal)
        return issue_token(db, tenant.id, principal.id)
    finally:
        generator.close()


def test_cross_tenant_project_is_hidden(client):
    token_one = bootstrap(client)
    created = client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {token_one}"},
        json={"slug": "alpha-project", "name": "Alpha"},
    )
    assert created.status_code == 201
    assert created.json()["id"] is not None
    token_two = create_second_tenant_token(client)
    response = client.get(
        f"/api/v1/projects/{created.json()['id']}",
        headers={"Authorization": f"Bearer {token_two}"},
    )
    assert response.status_code == 404


def test_project_scoped_config_rejects_foreign_project(client):
    token_one = bootstrap(client)
    created = client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {token_one}"},
        json={"slug": "alpha-project", "name": "Alpha"},
    )
    token_two = create_second_tenant_token(client)
    response = client.put(
        "/api/v1/configurations/theme",
        headers={"Authorization": f"Bearer {token_two}"},
        json={"scope": "project", "scope_id": created.json()["id"], "value": "dark"},
    )
    assert response.status_code == 404


def test_configuration_uses_atomic_version_precondition(client):
    token = bootstrap(client)
    headers = {"Authorization": f"Bearer {token}"}
    created = client.put(
        "/api/v1/configurations/theme",
        headers=headers,
        json={"scope": "tenant", "value": "light"},
    )
    assert created.status_code == 200
    assert created.json()["version"] == 1

    updated = client.put(
        "/api/v1/configurations/theme",
        headers={**headers, "If-Match": '"1"'},
        json={"scope": "tenant", "value": "dark"},
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    stale = client.put(
        "/api/v1/configurations/theme",
        headers={**headers, "If-Match": '"1"'},
        json={"scope": "tenant", "value": "stale"},
    )
    assert stale.status_code == 412


def test_secret_configuration_never_returns_value(client):
    token = bootstrap(client)
    response = client.put(
        "/api/v1/configurations/provider-key",
        headers={"Authorization": f"Bearer {token}"},
        json={"scope": "tenant", "is_secret": True, "secret_ref": "vault://tenant/provider-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["value"] is None
    assert body["secret_ref"] == "vault://tenant/provider-key"


def test_storage_is_tenant_scoped(client):
    token_one = bootstrap(client)
    uploaded = client.post(
        "/api/v1/storage/objects",
        headers={"Authorization": f"Bearer {token_one}"},
        files={"file": ("note.txt", b"private payload", "text/plain")},
    )
    assert uploaded.status_code == 201
    token_two = create_second_tenant_token(client)
    response = client.get(
        f"/api/v1/storage/objects/{uploaded.json()['id']}",
        headers={"Authorization": f"Bearer {token_two}"},
    )
    assert response.status_code == 404


def test_revoked_session_cannot_be_reused(client):
    token = bootstrap(client)
    headers = {"Authorization": f"Bearer {token}"}
    revoked = client.post("/api/v1/identity/sessions/revoke", headers=headers)
    assert revoked.status_code == 204
    assert client.get("/api/v1/identity/me", headers=headers).status_code == 401


def test_owner_can_create_member_and_member_cannot_administer(client):
    owner_token = bootstrap(client)
    headers = {"Authorization": f"Bearer {owner_token}"}
    created = client.post(
        "/api/v1/identity/principals",
        headers=headers,
        json={"display_name": "Member One"},
    )
    assert created.status_code == 201
    principal_id = created.json()["id"]

    issued = client.post(
        f"/api/v1/identity/principals/{principal_id}/sessions",
        headers=headers,
    )
    assert issued.status_code == 201
    member_headers = {"Authorization": f"Bearer {issued.json()['access_token']}"}
    denied = client.get("/api/v1/identity/principals", headers=member_headers)
    assert denied.status_code == 403


def test_error_responses_use_standard_envelope(client):
    response = client.get("/api/v1/projects")
    assert response.status_code == 401
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "HTTP_401"


def test_project_listing_uses_cursor_pagination(client):
    token = bootstrap(client)
    headers = {"Authorization": f"Bearer {token}"}
    for index in range(3):
        response = client.post(
            "/api/v1/projects",
            headers=headers,
            json={"slug": f"project-{index}", "name": f"Project {index}"},
        )
        assert response.status_code == 201

    first_page = client.get("/api/v1/projects?limit=2", headers=headers)
    assert first_page.status_code == 200
    body = first_page.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]

    second_page = client.get(
        f"/api/v1/projects?limit=2&cursor={body['next_cursor']}",
        headers=headers,
    )
    assert second_page.status_code == 200
    assert len(second_page.json()["items"]) == 1
    assert second_page.json()["next_cursor"] is None


def test_project_creation_is_idempotent(client):
    token = bootstrap(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "create-project-001",
    }
    payload = {"slug": "idempotent-project", "name": "Idempotent"}
    first = client.post("/api/v1/projects", headers=headers, json=payload)
    second = client.post("/api/v1/projects", headers=headers, json=payload)
    assert first.status_code == 201
    assert first.json()["id"] is not None
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    conflict = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"slug": "other-project", "name": "Different payload"},
    )
    assert conflict.status_code == 409


def test_module_registration_is_idempotent(client):
    token = bootstrap(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "register-module-001",
    }
    manifest = {
        "module_id": "myd.sample",
        "name": "Sample Module",
        "version": "1.0.0",
        "publisher": "MYD",
        "license": "Proprietary",
        "api_compatibility": ">=1.0,<2.0",
        "schema_version": 1,
        "capabilities": ["metadata.read"],
        "dependencies": {},
    }
    first = client.post("/api/v1/modules", headers=headers, json=manifest)
    second = client.post("/api/v1/modules", headers=headers, json=manifest)
    assert first.status_code == 201
    assert first.json()["id"] is not None
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


def test_storage_upload_is_idempotent(client):
    token = bootstrap(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "upload-object-001",
    }
    upload = {"file": ("same.txt", b"same content", "text/plain")}
    first = client.post("/api/v1/storage/objects", headers=headers, files=upload)
    second = client.post(
        "/api/v1/storage/objects",
        headers=headers,
        files={"file": ("renamed.txt", b"same content", "text/plain")},
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


def test_configuration_precedence_system_tenant_project(client):
    token = bootstrap(client)
    headers = {"Authorization": f"Bearer {token}"}

    denied = client.put(
        "/api/v1/configurations/region",
        headers=headers,
        json={"scope": "system", "value": "global"},
    )
    assert denied.status_code == 403

    system = client.put(
        "/api/v1/configurations/region",
        headers={**headers, "X-MYD-System-Token": "test-system-secret"},
        json={"scope": "system", "value": "global"},
    )
    assert system.status_code == 200

    system_read = client.get("/api/v1/configurations/region", headers=headers)
    assert system_read.json()["value"] == "global"
    assert system_read.json()["source_scope"] == "system"

    tenant = client.put(
        "/api/v1/configurations/region",
        headers=headers,
        json={"scope": "tenant", "value": "tenant"},
    )
    assert tenant.status_code == 200
    tenant_read = client.get("/api/v1/configurations/region", headers=headers)
    assert tenant_read.json()["value"] == "tenant"
    assert tenant_read.json()["source_scope"] == "tenant"

    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"slug": "region-project", "name": "Region Project"},
    )
    project_id = project.json()["id"]
    project_read = client.get(
        f"/api/v1/configurations/region?scope=project&scope_id={project_id}",
        headers=headers,
    )
    assert project_read.json()["value"] == "tenant"

    override = client.put(
        "/api/v1/configurations/region",
        headers=headers,
        json={"scope": "project", "scope_id": project_id, "value": "project"},
    )
    assert override.status_code == 200
    effective = client.get(
        f"/api/v1/configurations/region?scope=project&scope_id={project_id}",
        headers=headers,
    )
    assert effective.json()["value"] == "project"
    assert effective.json()["source_scope"] == "project"


def test_audit_events_are_tenant_scoped_and_do_not_capture_secret_values(client):
    token = bootstrap(client)
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"slug": "audit-project", "name": "Audit Project"},
    )
    assert project.status_code == 201
    secret = client.put(
        "/api/v1/configurations/private-key",
        headers=headers,
        json={
            "scope": "tenant",
            "is_secret": True,
            "secret_ref": "vault://tenant/private-key",
        },
    )
    assert secret.status_code == 200
    events = client.get("/api/v1/audit/events", headers=headers)
    assert events.status_code == 200
    actions = [event["action"] for event in events.json()["items"]]
    assert "project.created" in actions
    assert "configuration.updated" in actions
    assert "private-key-value" not in str(events.json())


def test_configuration_write_is_idempotent(client):
    token = bootstrap(client)
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "config-write-001",
    }
    payload = {"scope": "tenant", "value": "stable"}
    first = client.put("/api/v1/configurations/retry-safe", headers=headers, json=payload)
    replay = client.put("/api/v1/configurations/retry-safe", headers=headers, json=payload)
    assert first.status_code == 200
    assert replay.status_code == 200
    assert first.json()["version"] == replay.json()["version"] == 1

    conflict = client.put(
        "/api/v1/configurations/retry-safe",
        headers=headers,
        json={"scope": "tenant", "value": "different"},
    )
    assert conflict.status_code == 409
