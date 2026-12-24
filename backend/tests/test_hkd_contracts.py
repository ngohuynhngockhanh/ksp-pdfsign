from __future__ import annotations

import base64
import io

from PIL import Image

from app.config import get_settings


def _png_data_uri(color=(15, 42, 94)) -> str:
    img = Image.new("RGBA", (180, 70), (255, 255, 255, 0))
    for x in range(20, 160):
        img.putpixel((x, 35), (*color, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _jpg_bytes(color=(30, 100, 170)) -> bytes:
    img = Image.new("RGB", (240, 180), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _jpg_data_uri(color=(30, 100, 170)) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(_jpg_bytes(color)).decode("ascii")


def _login_admin(client):
    res = client.post("/api/login", json={"username": "admin", "password": "NhapHang123@"})
    assert res.status_code == 200


def test_hkd_full_2stage_ekyc_backdated_rd_lifecycle(client, monkeypatch):
    # Admin routes require authentication
    unauth = client.get("/api/hkd/contracts")
    assert unauth.status_code in (401, 403)

    _login_admin(client)
    monkeypatch.setattr(get_settings(), "allow_software_piecework_sign", True)

    # 1. Create HKD Partner (HKD Công nghệ LIO) + upload GCN ĐKHKD
    p_res = client.post(
        "/api/hkd/partners",
        json={
            "code": "HKD-LIO",
            "name": "HỘ KINH DOANH CÔNG NGHỆ LIO",
            "tax_code": "054202003668",
            "address": "Số 22 đường 3/2, khu phố Phú Thạnh 2, Phường Phú Yên, Tỉnh Đắk Lắk",
            "owner_name": "HUỲNH ĐỨC NHÂM",
            "owner_phone": "0344714490",
            "owner_email": "nhamhd@liotech.vn",
            "bank_account": "00344714490",
            "bank_name": "Ngân hàng TMCP Quân đội (MB Bank)",
            "bank_account_holder": "HỘ KINH DOANH CÔNG NGHỆ LIO",
            "business_lines": [
                {
                    "code": "7212",
                    "name": "Nghiên cứu khoa học và phát triển công nghệ trong lĩnh vực khoa học kỹ thuật và công nghệ",
                    "detail": "Triển khai nghiên cứu các đề tài khoa học và phát triển công nghệ",
                    "is_primary": True,
                },
                {
                    "code": "6220",
                    "name": "Tư vấn máy tính và quản lý cơ sở hạ tầng máy tính",
                    "is_primary": False,
                },
                {
                    "code": "6219",
                    "name": "Lập trình máy tính khác",
                    "is_primary": False,
                },
                {
                    "code": "6290",
                    "name": "Hoạt động dịch vụ máy tính và công nghệ thông tin khác",
                    "is_primary": False,
                },
            ],
        },
    )
    assert p_res.status_code == 200, p_res.text
    partner = p_res.json()
    pid = partner["id"]

    up_dkkd = client.post(
        f"/api/hkd/partners/{pid}/upload-doc",
        data={"kind": "dkkd"},
        files={"file": ("gcn_dkkd_lio.jpg", _jpg_bytes((220, 220, 200)), "image/jpeg")},
    )
    assert up_dkkd.status_code == 200
    assert up_dkkd.json()["doc_id"]

    # 2. Create HKD Contract (Hướng B Chi phí R&D, backdated 02/11/2026, 90M, 0% deposit, 100% IP)
    c_res = client.post(
        "/api/hkd/contracts",
        json={
            "partner_id": pid,
            "contract_code": "0211/2026/HĐNC-LIO-INUT",
            "decision_code": "0111/2026/QĐ-RD-INUT",
            "contract_category": "rd_software",
            "accounting_mode": "rd_expense",
            "title": "Nghiên cứu, phát triển công nghệ phân tích hình ảnh AI biên (Nhận diện biển số xe, phát hiện té ngã, nhận diện hình người) & Bàn giao toàn quyền mã nguồn",
            "project_name": "iNut AI Edge",
            "location": "Đắk Lắk",
            "decision_date": "2026-11-01",
            "contract_date": "2026-11-02",
            "expected_acceptance_date": "2026-12-29",
            "warranty_months": 6,
            "pay_on_acceptance_only": True,
            "full_ip_transfer": True,
            "include_rd_decision": True,
            "items": [
                {"code": "WP-01", "name": "Kiến trúc lõi Edge AI đa nền tảng", "kpi": "16-32 cam 0 drop", "vsic": "7212 + 6220", "amount": 18000000},
                {"code": "WP-02", "name": "Nhận diện biển số xe VN 1/2 dòng & Barrier", "kpi": ">=120 plate/s, 100% test PASS", "vsic": "7212", "amount": 22000000},
                {"code": "WP-03", "name": "Phát hiện té ngã đa người CCTV", "kpi": "Dwell 3s, 0 false alarm", "vsic": "7212", "amount": 18000000},
                {"code": "WP-04", "name": "Nhận diện hình người, FQA, đếm IN/OUT & Heatmap", "kpi": ">=120 face/s", "vsic": "7212", "amount": 20000000},
                {"code": "WP-05", "name": "Web Cockpit, VMS API & 357 tests", "kpi": "357/357 PASS + SHA-256", "vsic": "6219 + 6290", "amount": 12000000},
            ],
        },
    )
    assert c_res.status_code == 200, c_res.text
    contract = c_res.json()
    cid = contract["id"]
    token = contract["portal_token"]
    assert contract["total_amount"] == 90000000.0
    assert contract["deposit_amount"] == 0.0
    assert contract["dkkd_doc_id"] != ""
    assert contract["status"] == "waiting_owner_sign"

    # 3. Public portal renders with camera=(self) and CSP nonce
    portal_res = client.get(f"/hkd/{token}")
    assert portal_res.status_code == 200
    assert "camera=(self)" in portal_res.headers.get("permissions-policy", "")
    assert "0211/2026/HĐNC-LIO-INUT" in portal_res.text
    assert "100%" in portal_res.text

    # Reject invalid image payload
    bad_sig = client.post(
        f"/api/public/hkd/{token}/submit-signature",
        json={"stage": "contract", "signature_data": "javascript:alert(1)", "face_photo_data": _jpg_data_uri()},
    )
    assert bad_sig.status_code == 400

    # 4. Owner signs Stage 1 online via eKYC -> backdated display matches 2026-11-02
    sub1 = client.post(
        f"/api/public/hkd/{token}/submit-signature",
        json={
            "stage": "contract",
            "signature_data": _png_data_uri(),
            "face_photo_data": _jpg_data_uri(),
            "owner_id_card": "054202003668",
        },
    )
    assert sub1.status_code == 200, sub1.text
    assert sub1.json()["signed_at"].startswith("2026-11-02")

    # 5. INUT digitally signs Stage 1 (Contract on 02/11/2026 + R&D Decision on 01/11/2026)
    sign1 = client.post(
        f"/api/hkd/contracts/{cid}/sign-inut",
        json={
            "stage": "contract",
            "sign_date": "2026-11-02T09:27:43+07:00",
            "decision_sign_date": "2026-11-01T14:18:22+07:00",
            "sign_decision": True,
        },
    )
    assert sign1.status_code == 200, sign1.text
    assert sign1.json()["contract"]["is_signed_by_inut"] is True
    assert sign1.json()["contract"]["decision_pdf_doc_id"] != ""
    assert sign1.json()["contract"]["contract_pdf_doc_id"] != ""

    # 6. Enable Stage 2, upload result photo + UNC, reuse eKYC for Acceptance & Liquidation, INUT signs 29/12/2026
    up_photo = client.post(
        f"/api/hkd/contracts/{cid}/upload-doc",
        data={"kind": "result_photo", "caption": "Nhận diện biển số VN 2 dòng & Barrier"},
        files={"file": ("lpr_demo.jpg", _jpg_bytes((15, 80, 120)), "image/jpeg")},
    )
    assert up_photo.status_code == 200

    up_unc = client.post(
        f"/api/hkd/contracts/{cid}/upload-doc",
        data={"kind": "bank_proof"},
        files={"file": ("unc_90m.jpg", _jpg_bytes((240, 240, 240)), "image/jpeg")},
    )
    assert up_unc.status_code == 200

    upd = client.put(
        f"/api/hkd/contracts/{cid}",
        json={
            "partner_id": pid,
            "contract_code": "0211/2026/HĐNC-LIO-INUT",
            "decision_code": "0111/2026/QĐ-RD-INUT",
            "contract_category": "rd_software",
            "accounting_mode": "rd_expense",
            "title": contract["title"],
            "project_name": "iNut AI Edge",
            "decision_date": "2026-11-01",
            "contract_date": "2026-11-02",
            "expected_acceptance_date": "2026-12-29",
            "acceptance_date": "2026-12-29",
            "items": contract["items"],
            "acceptance_enabled": True,
            "deliverable_package_name": "inut-ai-edge-v1.0.0-release.zip",
            "deliverable_sha256": "a" * 64,
            "test_summary": "357/357 tests PASS (100%)",
            "invoice_number": "00000007",
            "invoice_date": "29/12/2026",
        },
    )
    assert upd.status_code == 200

    sub2 = client.post(
        f"/api/public/hkd/{token}/submit-signature",
        json={"stage": "acceptance", "reuse_previous_ekyc": True},
    )
    assert sub2.status_code == 200, sub2.text
    assert sub2.json()["signed_at"].startswith("2026-12-29")

    sign2 = client.post(
        f"/api/hkd/contracts/{cid}/sign-inut",
        json={"stage": "acceptance", "sign_date": "2026-12-29T15:22:19+07:00"},
    )
    assert sign2.status_code == 200, sign2.text
    final_c = sign2.json()["contract"]
    assert final_c["status"] == "completed"
    assert final_c["checklist"]["stage1_ok"] is True
    assert final_c["checklist"]["stage2_ok"] is True

    # 7. Verify all 4 signed PDFs & public PDF download routes
    v_res = client.get(f"/api/hkd/contracts/{cid}/verify-signature")
    assert v_res.status_code == 200
    v_data = v_res.json()
    for doc_key in ("decision", "contract", "acceptance", "liquidation"):
        assert v_data[doc_key]["present"] is True
        assert v_data[doc_key]["valid"] is True
        pdf_res = client.get(f"/api/public/hkd/{token}/pdf/{doc_key}")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF")


def test_hkd_paper_signing_mode_wording(client):
    import pdfplumber

    _login_admin(client)
    res = client.post(
        "/api/hkd/contracts",
        json={
            "contract_code": "2412/2026/HĐNC-PAPER-TEST",
            "signing_mode": "paper",
            "accounting_mode": "rd_expense",
            "title": "Nghiên cứu Edge AI",
            "project_name": "iNut AI Edge",
            "decision_date": "2026-11-01",
            "work_start_date": "2026-11-02",
            "contract_date": "2026-12-24",
            "expected_acceptance_date": "2026-12-29",
            "hkd_name": "HỘ KINH DOANH CÔNG NGHỆ LIO",
            "hkd_tax_code": "054202003668",
            "owner_name": "HUỲNH ĐỨC NHÂM",
            "bank_account": "00344714490",
            "bank_name": "MB Bank",
            "items": [
                {"code": "WP-01", "name": "Gói 1", "kpi": "PASS", "vsic": "7212", "amount": 65000000},
            ],
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["portal_token"]
    pdf_res = client.get(f"/api/public/hkd/{token}/pdf/contract")
    assert pdf_res.status_code == 200
    with pdfplumber.open(io.BytesIO(pdf_res.content)) as pdf:
        txt = " ".join((p.extract_text() or "") for p in pdf.pages)
    norm = " ".join(txt.split())
    assert "Hợp đồng có hiệu lực từ ngày ký." in norm
    assert "Hai Bên xác nhận Bên B đã thực hiện công việc từ ngày 02/11/2026 theo thỏa thuận trước đó; phần việc này được áp dụng các điều khoản của Hợp đồng và nghiệm thu theo Điều 4." in norm
    assert "Hợp đồng được lập thành 02 bản giấy có giá trị pháp lý như nhau, mỗi Bên giữ 01 bản." in norm
    assert "Biên bản thanh lý chỉ có hiệu lực khi Bên B nhận đủ 65.000.000 đồng." in norm
    assert "văn bản điện tử" not in norm
    assert "eKYC" not in norm

    # Verify auto-detection of INUT signature box works on paper-mode page (not fallback page 0)
    from app.hkd_contract_api import _detect_hkd_inut_sig_box
    pno, box = _detect_hkd_inut_sig_box(pdf_res.content)
    assert pno >= 1
    assert 40.0 <= box[0] <= 50.0 and box[3] > box[1] + 40.0


