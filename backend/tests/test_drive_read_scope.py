"""Security & subtree-isolation tests for least-privilege `drive:read` Service API Keys."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import main as main_mod
from app import service_keys
from app.config import get_settings
from app.db import ServiceApiKey, get_session


def _anon() -> TestClient:
    return TestClient(main_mod.app)


def _login_admin(client: TestClient) -> None:
    s = get_settings()
    r = client.post(
        "/api/login",
        json={"username": s.app_admin_username, "password": s.app_admin_password},
    )
    assert r.status_code == 200, r.text


def _create_folder(client: TestClient, name: str, parent_id: int | None = None) -> int:
    payload: dict = {"name": name}
    if parent_id is not None:
        payload["parent_id"] = parent_id
    r = client.post("/api/drive/folders", json=payload)
    assert r.status_code == 200, r.text
    return int(r.json()["folder"]["id"])


def test_service_key_allowed_folder_ids_validation_and_serialization(client):
    _login_admin(client)

    # Reject malformed allowed_folder_ids with HTTP 400
    for bad in ([-1], [0], ["abc"], [True], 123, "not-a-number", "12,abc", [1.5]):
        r_bad = client.post(
            "/api/service-keys",
            json={
                "name": "bad-folders-key",
                "scopes": ["drive:read"],
                "allowed_folder_ids": bad,
            },
        )
        assert r_bad.status_code == 400, f"expected 400 for {bad!r}, got {r_bad.status_code}: {r_bad.text}"

    # Create valid scoped drive:read key with unsorted duplicates -> normalized sorted unique
    r_ok = client.post(
        "/api/service-keys",
        json={
            "name": "vnmap-guides-test",
            "scopes": ["drive:read"],
            "allowed_folder_ids": [25, 10, 25],
        },
    )
    assert r_ok.status_code == 200, r_ok.text
    body = r_ok.json()
    assert body["api_key"].startswith("ksp_svc_")
    assert body["key"]["scopes"] == ["drive:read"]
    assert body["key"]["allowed_folder_ids"] == [10, 25]

    # Listing keys exposes metadata + allowed_folder_ids, NEVER raw api_key
    r_list = client.get("/api/service-keys")
    assert r_list.status_code == 200
    assert "drive:read" in r_list.json()["allowed_scopes"]
    listed = next(k for k in r_list.json()["keys"] if k["id"] == body["key"]["id"])
    assert listed["allowed_folder_ids"] == [10, 25]
    assert "api_key" not in listed


def test_drive_read_subtree_isolation_fail_closed_and_write_denial(client):
    _login_admin(client)
    anon = _anon()

    # Folder hierarchy:
    #   private_root ("Ho So Luong Noi Bo")
    #     └── private_child ("Bang Luong T12")
    #   org_root ("Kho Tai Lieu Cong Ty")
    #     ├── guides_root ("Huong dan VNMAP3D")   <-- KEY LOCKED HERE (nested subfolder!)
    #     │     └── guide_child ("Video Tao Agency")
    #     │           └── guide_grandchild ("Phu luc PDF")
    #     └── sibling_secret ("Hop Dong Mat")
    private_root = _create_folder(client, "Ho So Luong Noi Bo")
    private_child = _create_folder(client, "Bang Luong T12", parent_id=private_root)
    org_root = _create_folder(client, "Kho Tai Lieu Cong Ty")
    guides_root = _create_folder(client, "Huong dan VNMAP3D", parent_id=org_root)
    guide_child = _create_folder(client, "Video Tao Agency", parent_id=guides_root)
    guide_grandchild = _create_folder(client, "Phu luc PDF", parent_id=guide_child)
    sibling_secret = _create_folder(client, "Hop Dong Mat", parent_id=org_root)

    # Create a share on guide_child so we can verify /shares returns it
    r_sh = client.post(
        f"/api/drive/folders/{guide_child}/shares",
        json={"label": "Public Guide Share", "permission": "view_download", "notify_telegram": False},
    )
    assert r_sh.status_code == 200, r_sh.text

    # 1. Unauthenticated access -> 401
    assert anon.get("/api/drive/folders").status_code == 401
    assert anon.get(f"/api/drive/folders/{guides_root}").status_code == 401

    # 2. Wrong scope (mail:send only) -> 403 on all 5 Drive read routes
    r_mail = client.post(
        "/api/service-keys",
        json={"name": "mail-only", "scopes": ["mail:send"]},
    )
    assert r_mail.status_code == 200
    mail_key = r_mail.json()["api_key"]
    for path in (
        "/api/drive/folders",
        "/api/drive/tree",
        f"/api/drive/folders/{guides_root}",
        f"/api/drive/folders/{guides_root}/tree",
        f"/api/drive/folders/{guides_root}/shares",
    ):
        assert anon.get(path, headers={"X-API-Key": mail_key}).status_code == 403, path

    # 3. Invalid ksp_svc_* key -> 401
    assert (
        anon.get(
            "/api/drive/folders",
            headers={"X-API-Key": "ksp_svc_invalid_token_1234567890abcdef"},
        ).status_code
        == 401
    )

    # 4. Scoped drive:read key locked strictly to `guides_root`
    r_scoped = client.post(
        "/api/service-keys",
        json={
            "name": "vnmap3d-guides-scoped",
            "scopes": ["drive:read"],
            "allowed_folder_ids": [guides_root],
        },
    )
    assert r_scoped.status_code == 200, r_scoped.text
    scoped_id = r_scoped.json()["key"]["id"]
    scoped_key = r_scoped.json()["api_key"]
    hdr_x = {"X-API-Key": scoped_key}
    hdr_bearer = {"Authorization": f"Bearer {scoped_key}"}

    # Allowed root + descendants readable via X-API-Key AND Authorization: Bearer
    r_root = anon.get(f"/api/drive/folders/{guides_root}", headers=hdr_x)
    assert r_root.status_code == 200, r_root.text
    root_data = r_root.json()
    assert root_data["folder"]["id"] == guides_root
    # Breadcrumbs MUST NOT leak `org_root` ("Kho Tai Lieu Cong Ty")!
    assert [b["id"] for b in root_data["breadcrumbs"]] == [guides_root]
    assert "Kho Tai Lieu Cong Ty" not in r_root.text

    r_gc = anon.get(f"/api/drive/folders/{guide_grandchild}", headers=hdr_bearer)
    assert r_gc.status_code == 200, r_gc.text
    gc_data = r_gc.json()
    assert [b["id"] for b in gc_data["breadcrumbs"]] == [guides_root, guide_child, guide_grandchild]
    assert "Kho Tai Lieu Cong Ty" not in r_gc.text

    r_sub_tree = anon.get(f"/api/drive/folders/{guides_root}/tree", headers=hdr_x)
    assert r_sub_tree.status_code == 200
    assert r_sub_tree.json()["id"] == guides_root
    assert [c["id"] for c in r_sub_tree.json()["children"]] == [guide_child]

    r_shares = anon.get(f"/api/drive/folders/{guide_child}/shares", headers=hdr_x)
    assert r_shares.status_code == 200
    assert len(r_shares.json()["items"]) == 1

    # Filtered GET /api/drive/folders & GET /api/drive/tree leak ZERO outside folders or KPIs
    r_list_default = anon.get("/api/drive/folders", headers=hdr_x)
    assert r_list_default.status_code == 200
    assert [f["id"] for f in r_list_default.json()["items"]] == [guides_root]
    assert r_list_default.json()["kpi"]["total_folders"] == 1
    assert "Ho So Luong Noi Bo" not in r_list_default.text
    assert "Hop Dong Mat" not in r_list_default.text
    assert "Kho Tai Lieu Cong Ty" not in r_list_default.text

    r_list_all = anon.get("/api/drive/folders?all=true", headers=hdr_x)
    assert r_list_all.status_code == 200
    assert {f["id"] for f in r_list_all.json()["items"]} == {
        guides_root,
        guide_child,
        guide_grandchild,
    }

    r_search_priv = anon.get("/api/drive/folders?search=Luong", headers=hdr_x)
    assert r_search_priv.status_code == 200
    assert r_search_priv.json()["items"] == []

    r_tree = anon.get("/api/drive/tree", headers=hdr_x)
    assert r_tree.status_code == 200
    assert [n["id"] for n in r_tree.json()["items"]] == [guides_root]
    assert "Ho So Luong Noi Bo" not in r_tree.text
    assert "Hop Dong Mat" not in r_tree.text

    # Out-of-scope folders (private root, private child, parent org_root, sibling, non-existent) -> 403!
    for forbidden_fid in (private_root, private_child, org_root, sibling_secret, 999999):
        assert anon.get(f"/api/drive/folders/{forbidden_fid}", headers=hdr_x).status_code == 403
        assert anon.get(f"/api/drive/folders/{forbidden_fid}/tree", headers=hdr_x).status_code == 403
        assert anon.get(f"/api/drive/folders/{forbidden_fid}/shares", headers=hdr_x).status_code == 403
        assert anon.get(f"/api/drive/folders?parent_id={forbidden_fid}", headers=hdr_x).status_code == 403

    # ALL write/mutate Drive routes & non-Drive admin routes MUST reject drive:read key (401/403)!
    assert anon.post("/api/drive/folders", headers=hdr_x, json={"name": "hack"}).status_code in {401, 403}
    assert anon.patch(f"/api/drive/folders/{guides_root}", headers=hdr_x, json={"name": "hack"}).status_code in {401, 403}
    assert anon.delete(f"/api/drive/folders/{guides_root}", headers=hdr_x).status_code in {401, 403}
    assert (
        anon.post(
            f"/api/drive/folders/{guides_root}/shares",
            headers=hdr_x,
            json={"label": "hack"},
        ).status_code
        in {401, 403}
    )
    assert anon.get(f"/api/drive/folders/{guides_root}/access-logs", headers=hdr_x).status_code in {401, 403}
    assert anon.get("/api/documents", headers=hdr_x).status_code in {401, 403}
    assert anon.get("/api/settings", headers=hdr_x).status_code in {401, 403}
    assert anon.get("/api/service-keys", headers=hdr_x).status_code in {401, 403}

    # Revoke scoped key -> immediately returns 401
    assert client.delete(f"/api/service-keys/{scoped_id}").status_code == 200
    assert anon.get(f"/api/drive/folders/{guides_root}", headers=hdr_x).status_code == 401


def test_unrestricted_drive_read_and_corrupted_db_fail_closed(client):
    _login_admin(client)
    anon = _anon()

    f1 = _create_folder(client, "Folder Mot")
    f2 = _create_folder(client, "Folder Hai")

    # Unrestricted drive:read key (allowed_folder_ids=None)
    r_unres = client.post(
        "/api/service-keys",
        json={"name": "unrestricted-reader", "scopes": ["drive:read"]},
    )
    assert r_unres.status_code == 200
    key_id = r_unres.json()["key"]["id"]
    raw_key = r_unres.json()["api_key"]
    assert r_unres.json()["key"]["allowed_folder_ids"] is None

    hdr = {"X-API-Key": raw_key}
    assert anon.get(f"/api/drive/folders/{f1}", headers=hdr).status_code == 200
    assert anon.get(f"/api/drive/folders/{f2}", headers=hdr).status_code == 200
    assert len(anon.get("/api/drive/tree", headers=hdr).json()["items"]) >= 2
    # Still strictly blocked from Drive writes & non-Drive admin endpoints
    assert anon.post("/api/drive/folders", headers=hdr, json={"name": "nope"}).status_code in {401, 403}
    assert anon.get("/api/settings", headers=hdr).status_code in {401, 403}

    # Defense-in-depth: corrupted non-empty allowed_folder_ids in DB fails closed (denies all!)
    assert service_keys.parse_allowed_folder_ids("corrupted,abc") == []
    gen = get_session()
    db = next(gen)
    try:
        row = db.get(ServiceApiKey, key_id)
        assert row is not None
        row.allowed_folder_ids = "corrupted_non_numeric"
        db.commit()
    finally:
        gen.close()

    assert anon.get(f"/api/drive/folders/{f1}", headers=hdr).status_code == 403
    assert anon.get("/api/drive/folders", headers=hdr).json()["items"] == []
    assert anon.get("/api/drive/tree", headers=hdr).json()["items"] == []
