"""FastAPI router cho may in nhan nhiet Clabel CT221B qua BLE Gateway (inut-ble)."""
from __future__ import annotations

import base64
import io
import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import clabel
from .auth import CurrentUser, authenticate_loopback_bearer, require_user
from .config import Settings, get_settings
from .db import get_session
from .security_utils import error_detail
from .storage import read_upload_limited

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/clabel", tags=["clabel"])


def require_clabel_access(
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_session),
) -> CurrentUser:
    """Chi cho phep Admin JWT hoac loopback Bearer token hop le."""
    svc_user = authenticate_loopback_bearer(request, db)
    if svc_user is not None:
        return svc_user

    user = require_user(request=request, settings=settings, db=db)
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Chi admin duoc phep su dung may in BLE")
    return user


class ClabelPrintRequest(BaseModel):
    template: str | None = Field(
        default=None,
        description="Ten mau tem (vd: 'sanxuat_v1.1' / 'xuat_xuong_v1.1' / 'rockchip_v1.1').",
    )
    device_id: str | None = Field(
        default=None,
        description="Ma thiet bi xuat xuong (vd: 'inut_200_177', 'inut_207_153').",
    )
    mfg_date: str | None = Field(
        default=None,
        description="Ngay san xuat DD/MM/YYYY (mac dinh la ngay goi lenh in).",
    )
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip"
    product_line: str = "Rockchip · Xuất xưởng v1.1 ©"
    wifi_pass: str = "inut12345"
    ble_pin: str | None = Field(
        default=None,
        description="Ma 6 so BLE Key cho tem xuat xuong Gateway M3 VNMap / IoTPro BLE.",
    )
    node_type: str = Field(
        default="M3",
        description="Loai thiet bi IoTPro (vd: 'M3', 'K5', 'K3').",
    )
    ble_name: str | None = Field(
        default=None,
        description="Ten phat BLE tuy chinh (mac dinh IoTPro_<device_id>).",
    )
    company_name: str = "CTY CP INUT (iNut®)"
    serial_number: str | None = None
    qr_logo: bool = True
    title: str = "iNut JSC"
    subtitle: str = "IoT & Edge Computing"
    lines: list[str] | None = None
    badge: str = "INUT-BLE GATEWAY READY"
    footer_title: str = "Đắk Lắk - TP.HCM"
    footer_lines: list[str] | None = None
    qr_data: str | None = "https://inut.vn"
    barcode_data: str | None = None
    line1: str = "USB HUB 0 =>"
    line2: str = "USB HUB 1 =>"
    sub1: str | None = None
    sub2: str | None = None
    header: str | None = None
    align: Literal["center", "left"] = "center"
    safe_height_mm: float | None = None
    hub_index: int | str = 1
    site_label: str = ""
    baud_label: str = "9600 8N1"
    ports: dict[str, str] | None = None
    usb_bus_hint: str | None = None
    orientation: Literal["portrait", "landscape"] = "portrait"
    hub_port: str = "HUB 0.3"
    slave_id: int | str = 1
    voltage: str = "12V"
    channels: list[str] | None = None
    button_locked: bool = True
    lock_note: str = "Điều khiển qua App / Web"
    router_model: str = "Kasda KW5515"
    ssid: str = "iNut-WiFi"
    router_ip: str = "192.168.30.1"
    wan_note: str = "Mạng nhà (Internet)"
    lan_target: str = "HUB 0.4.2 (LAN0)"
    port_code: str = "H1.1"
    short_name: str = "CB T1.1"
    hub_port_full: str = "HUB 1 · Cổng .1"
    detail_line: str = "CB Nhiệt Ẩm T1.1 · 9600 8N1"
    spine_mm: float = 12.0
    show_logo: bool = True
    border: bool = True
    elements: list[dict[str, Any]] | None = Field(
        default=None,
        description="Danh sach phan tu tuy chinh (text, logo, image, qrcode, barcode, box, line, badge, circle, reverse).",
    )
    image_base64: str | None = Field(
        default=None,
        description="Anh PNG/JPEG base64 de in truc tiep len tem (tuy chon).",
    )
    dither: bool = False
    threshold: int = 172
    width: int = 400
    height: int = 300
    copies: int = 1
    density: int | None = None
    speed: int | None = None
    gap_mm: int | None = None
    media_type: Literal["gap", "continuous", "mark"] = "gap"
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


class ClabelRawTSPLRequest(BaseModel):
    tspl: str | None = Field(default=None, description="Chuoi lenh TSPL dang text.")
    tspl_base64: str | None = Field(default=None, description="Goi byte TSPL ma hoa base64.")
    mac: str | None = None
    gateway_host: str | None = None


SANXUAT_TEMPLATES = {
    "sanxuat_v1.1",
    "sanxuat_1.1",
    "sanxuat",
    "xuat_xuong_v1.1",
    "xuat_xuong",
    "rockchip_v1.1",
}

A_THANG_IOT_TEMPLATES = {
    "a_thang",
    "a_thang_iot",
    "a-thang",
    "a-thang-iot",
    "iot_v1.1",
    "sanxuat_a_thang",
    "sanxuat_iot",
}

USB_HUB_TEMPLATES = {
    "usb_hub",
    "usb-hub",
    "usbhub",
    "usb_hub_0_1",
    "usb",
}

M3_VNMAP_TEMPLATES = {
    "m3_vnmap",
    "m3-vnmap",
    "m3_vnmap_40x30",
    "m3_xuat_xuong",
    "ble_wifi",
    "ble_wifi_40x30",
    "iotpro_ble",
}

HUB7_TEMPLATES = {"hub7", "hub7_map", "hub7-map", "usb_hub7", "usb-hub7"}
RELAY4CH_TEMPLATES = {"relay4ch", "relay_4ch", "relay-4ch", "relay"}
ROUTER_WIFI_TEMPLATES = {"router", "router_wifi", "router-wifi", "wifi_router"}
RS485_STICK_TEMPLATES = {"rs485_stick", "rs485-stick", "usb_rs485", "rs485_wrap"}


def _render_from_payload(payload: ClabelPrintRequest):
    _, _, w_dots, h_dots = clabel.normalize_paper_size(payload.width, payload.height)
    if payload.image_base64:
        b64 = payload.image_base64
        if "," in b64:
            b64 = b64.split(",", 1)[1]
        raw_img = base64.b64decode(b64)
        return clabel.render_monochrome_image(
            raw_img,
            width=w_dots,
            height=h_dots,
            threshold=payload.threshold,
            dither=payload.dither,
            preserve_outline=False,
        )
    if payload.elements:
        return clabel.render_elements_canvas(
            payload.elements,
            width=payload.width,
            height=payload.height,
            border=payload.border,
        )
    tpl = (payload.template or "").strip().lower()
    if tpl in M3_VNMAP_TEMPLATES or (payload.ble_pin and payload.device_id):
        if not payload.device_id:
            raise ValueError("Can cung cap device_id cho tem xuat xuong M3 VNMap / BLE Wi-Fi")
        if not payload.ble_pin:
            raise ValueError("Can cung cap ble_pin (6 chu so) cho tem xuat xuong M3 VNMap / BLE Wi-Fi")
        qr_override = payload.qr_data if (payload.qr_data and payload.qr_data != "https://inut.vn") else None
        prod_override = (
            payload.product_line
            if payload.product_line != "Rockchip · Xuất xưởng v1.1 ©"
            else None
        )
        return clabel.render_m3_vnmap_label(
            device_id=payload.device_id,
            ble_pin=payload.ble_pin,
            node_type=payload.node_type,
            mfg_date=payload.mfg_date,
            company_name=payload.company_name,
            product_line=prod_override,
            ble_name=payload.ble_name,
            qr_data=qr_override,
            width=payload.width,
            height=payload.height,
        )
    if tpl in HUB7_TEMPLATES:
        return clabel.render_hub7_map_label(
            hub_index=payload.hub_index,
            device_id=payload.device_id or "",
            site_label=payload.site_label,
            baud_label=payload.baud_label,
            ports=payload.ports,
            usb_bus_hint=payload.usb_bus_hint,
            orientation=payload.orientation,
            width=payload.width,
            height=payload.height,
        )
    if tpl in RELAY4CH_TEMPLATES:
        return clabel.render_relay4ch_label(
            device_id=payload.device_id or "",
            site_label=payload.site_label,
            hub_port=payload.hub_port,
            slave_id=payload.slave_id,
            baud_label=payload.baud_label,
            voltage=payload.voltage,
            channels=payload.channels,
            button_locked=payload.button_locked,
            lock_note=payload.lock_note,
            orientation=payload.orientation,
            width=payload.width,
            height=payload.height,
        )
    if tpl in ROUTER_WIFI_TEMPLATES:
        return clabel.render_router_wifi_label(
            device_id=payload.device_id or "",
            site_label=payload.site_label,
            router_model=payload.router_model,
            ssid=payload.ssid,
            wifi_pass=payload.wifi_pass,
            router_ip=payload.router_ip,
            wan_note=payload.wan_note,
            lan_target=payload.lan_target,
            width=payload.width,
            height=payload.height,
        )
    if tpl in RS485_STICK_TEMPLATES:
        return clabel.render_rs485_stick_label(
            port_code=payload.port_code,
            short_name=payload.short_name,
            hub_port_full=payload.hub_port_full,
            detail_line=payload.detail_line,
            device_id=payload.device_id or "",
            site_label=payload.site_label,
            spine_mm=payload.spine_mm,
            width=payload.width,
            height=payload.height,
        )
    if tpl in USB_HUB_TEMPLATES or (payload.template and "hub" in tpl):
        return clabel.render_usb_hub_label(
            line1=payload.line1,
            line2=payload.line2,
            sub1=payload.sub1,
            sub2=payload.sub2,
            header=payload.header,
            align=payload.align,
            border=payload.border,
            safe_height_mm=payload.safe_height_mm,
            width=payload.width,
            height=payload.height,
        )
    if tpl in SANXUAT_TEMPLATES or tpl in A_THANG_IOT_TEMPLATES or payload.device_id:
        dev_id = (payload.device_id or "inut_200_177").strip()
        qr_val = payload.qr_data if (payload.qr_data and payload.qr_data != "https://inut.vn") else dev_id
        eff_model = payload.model_name
        eff_prod_line = payload.product_line
        if tpl in A_THANG_IOT_TEMPLATES:
            if eff_model == "iNut Smartcity - Data Logger v1.1 - Rockchip":
                eff_model = "iNut Smartcity - Data Logger v1.1"
            if eff_prod_line == "Rockchip · Xuất xưởng v1.1 ©":
                eff_prod_line = "iNut Smartcity · Xuất xưởng v1.1 ©"
        return clabel.render_sanxuat_v1_1_label(
            device_id=dev_id,
            mfg_date=payload.mfg_date,
            model_name=eff_model,
            product_line=eff_prod_line,
            wifi_pass=payload.wifi_pass,
            serial_number=payload.serial_number,
            qr_data=qr_val,
            qr_logo=payload.qr_logo,
            width=payload.width,
            height=payload.height,
        )
    return clabel.render_inut_label(
        title=payload.title,
        subtitle=payload.subtitle,
        lines=payload.lines,
        badge=payload.badge,
        footer_title=payload.footer_title,
        footer_lines=payload.footer_lines,
        qr_data=payload.qr_data,
        barcode_data=payload.barcode_data,
        show_logo=payload.show_logo,
        border=payload.border,
        width=payload.width,
        height=payload.height,
    )
def _execute_print(payload: ClabelPrintRequest) -> dict[str, Any]:
    img = _render_from_payload(payload)
    tspl_bytes = clabel.build_label_tspl(
        img,
        width=payload.width,
        height=payload.height,
        copies=payload.copies,
        density=payload.density,
        speed=payload.speed,
        gap_mm=payload.gap_mm,
        media_type=payload.media_type,
        threshold=payload.threshold,
    )
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    w_mm, h_mm, w_dots, h_dots = clabel.normalize_paper_size(payload.width, payload.height)
    result: dict[str, Any] = {
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": base64.b64encode(png_buf.getvalue()).decode("ascii"),
        "is_printed": False,
    }
    if payload.print_remote:
        gw = clabel.ClabelBLEGateway(host=payload.gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=payload.mac)
        result.update(send_res)
        result["is_printed"] = True
    return result


@router.get("/status")
def clabel_gateway_status(
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Kiem tra trang thai BLE Gateway (77.88.207.23) va may in Clabel CT221B-X420."""
    try:
        gw = clabel.ClabelBLEGateway()
        return gw.get_gateway_status()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi kiểm tra trạng thái BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/scan")
@router.post("/scan")
def clabel_scan_printers(
    scan_seconds: int = Query(default=5, ge=2, le=15),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Quet danh sach thiet bi BLE gan gateway 77.88.207.23."""
    try:
        gw = clabel.ClabelBLEGateway()
        devices = gw.scan_printers(scan_seconds=scan_seconds)
        return {
            "gateway_host": gw.host,
            "configured_printer_name": get_settings().clabel_printer_name,
            "configured_printer_mac": get_settings().clabel_printer_mac,
            "devices": devices,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi quét thiết bị BLE trên gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview")
def clabel_preview_label_get(
    title: str = Query(default="iNut JSC"),
    subtitle: str = Query(default="IoT & Edge Computing"),
    line: list[str] | None = Query(default=None),
    badge: str = Query(default="INUT-BLE GATEWAY READY"),
    footer_title: str = Query(default="Đắk Lắk - TP.HCM"),
    qr_data: str | None = Query(default="https://inut.vn"),
    barcode_data: str | None = Query(default=None),
    show_logo: bool = Query(default=True),
    border: bool = Query(default=True),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc tem nhan Clabel qua GET query params (tra ve image/png 320x240)."""
    payload = ClabelPrintRequest(
        title=title,
        subtitle=subtitle,
        lines=line,
        badge=badge,
        footer_title=footer_title,
        qr_data=qr_data,
        barcode_data=barcode_data,
        show_logo=show_logo,
        border=border,
        width=width,
        height=height,
        print_remote=False,
    )
    img = _render_from_payload(payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/preview")
def clabel_preview_label(
    payload: ClabelPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Render va xem truoc tem nhan Clabel duoi dang file anh PNG 1-bit."""
    img = _render_from_payload(payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print")
def clabel_print_label(
    payload: ClabelPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Render va gui lenh in TSPL qua BLE Gateway sang may in Clabel CT221B-X420."""
    try:
        return _execute_print(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem Clabel qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.post("/print-image")
async def clabel_print_uploaded_image(
    file: UploadFile = File(...),
    width: int = Form(default=400),
    height: int = Form(default=300),
    copies: int = Form(default=1),
    dither: bool = Form(default=False),
    threshold: int = Form(default=172),
    density: int | None = Form(default=None),
    speed: int | None = Form(default=None),
    mac: str | None = Form(default=None),
    gateway_host: str | None = Form(default=None),
    print_remote: bool = Form(default=True),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Upload truc tiep file anh (PNG/JPG/WEBP) qua multipart/form-data va in ra Clabel CT221B."""
    raw = await read_upload_limited(file, max_bytes=10 * 1024 * 1024)
    if not raw:
        raise HTTPException(status_code=400, detail="File anh trong")
    payload = ClabelPrintRequest(
        image_base64=base64.b64encode(raw).decode("ascii"),
        width=width,
        height=height,
        copies=copies,
        dither=dither,
        threshold=threshold,
        density=density,
        speed=speed,
        mac=mac,
        gateway_host=gateway_host,
        print_remote=print_remote,
    )
    try:
        return _execute_print(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in ảnh tải lên qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.post("/print-tspl")
def clabel_print_raw_tspl(
    payload: ClabelRawTSPLRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Gui truc tiep goi lenh TSPL (text hoac base64) qua BLE Gateway toi Clabel CT221B."""
    if payload.tspl_base64:
        raw_bytes = base64.b64decode(payload.tspl_base64)
    elif payload.tspl:
        raw_bytes = payload.tspl.encode("gb2312", errors="replace")
    else:
        raise HTTPException(status_code=400, detail="Can cung cap tspl hoac tspl_base64")
    try:
        gw = clabel.ClabelBLEGateway(host=payload.gateway_host or get_settings().ble_gateway_host)
        res = gw.send_tspl(raw_bytes, mac=payload.mac)
        res["is_printed"] = True
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi gửi raw TSPL qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-sanxuat")
def clabel_preview_sanxuat(
    device_id: str = Query(default="inut_200_177", description="Ma thiet bi / SN (vd: inut_207_153)"),
    mfg_date: str | None = Query(default=None, description="Ngay san xuat DD/MM/YYYY (mac dinh hom nay)"),
    model_name: str = Query(default="iNut Smartcity - Data Logger v1.1 - Rockchip"),
    product_line: str = Query(default="Rockchip · Xuất xưởng v1.1 ©"),
    wifi_pass: str = Query(default="inut12345"),
    serial_number: str | None = Query(default=None),
    qr_data: str | None = Query(default=None),
    qr_logo: bool = Query(default=True),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit cua Mau Xuat Xuong v1.1 Rockchip (400x300)."""
    img = clabel.render_sanxuat_v1_1_label(
        device_id=device_id,
        mfg_date=mfg_date,
        model_name=model_name,
        product_line=product_line,
        wifi_pass=wifi_pass,
        serial_number=serial_number,
        qr_data=qr_data,
        qr_logo=qr_logo,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-sanxuat")
def clabel_print_sanxuat(
    device_id: str = Query(default="inut_200_177", description="Ma thiet bi / SN (vd: inut_207_153)"),
    mfg_date: str | None = Query(default=None, description="Ngay san xuat DD/MM/YYYY (mac dinh hom nay)"),
    model_name: str = Query(default="iNut Smartcity - Data Logger v1.1 - Rockchip"),
    product_line: str = Query(default="Rockchip · Xuất xưởng v1.1 ©"),
    wifi_pass: str = Query(default="inut12345"),
    serial_number: str | None = Query(default=None),
    qr_data: str | None = Query(default=None),
    qr_logo: bool = Query(default=True),
    copies: int = Query(default=1, ge=1, le=20),
    print_remote: bool = Query(default=True),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In nhanh tem Mau Xuat Xuong v1.1 Rockchip (400x300) voi ma thiet bi va ngay san xuat hom nay."""
    try:
        return clabel.print_sanxuat_v1_1_label(
            device_id=device_id,
            mfg_date=mfg_date,
            model_name=model_name,
            product_line=product_line,
            wifi_pass=wifi_pass,
            serial_number=serial_number,
            qr_data=qr_data,
            qr_logo=qr_logo,
            copies=copies,
            print_remote=print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem Mẫu Xuất Xưởng v1.1", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-m3-vnmap")
def clabel_preview_m3_vnmap(
    device_id: str = Query(..., description="Ma thiet bi (vd: M3_122026_002)"),
    ble_pin: str = Query(..., description="Ma BLE Key 6 chu so"),
    node_type: str = Query(default="M3", description="Loai thiet bi (M3, K5, K3, ...)"),
    mfg_date: str | None = Query(default=None, description="Ngay xuat xuong DD/MM/YYYY"),
    company_name: str = Query(default="CTY CP INUT (iNut®)"),
    product_line: str | None = Query(default=None),
    ble_name: str | None = Query(default=None),
    qr_data: str | None = Query(default=None),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit Tem xuat xuong Gateway M3 VNMap / IoTPro BLE (40x30mm mac dinh)."""
    try:
        img = clabel.render_m3_vnmap_label(
            device_id=device_id,
            ble_pin=ble_pin,
            node_type=node_type,
            mfg_date=mfg_date,
            company_name=company_name,
            product_line=product_line,
            ble_name=ble_name,
            qr_data=qr_data,
            width=width,
            height=height,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


class ClabelM3VnmapPrintRequest(BaseModel):
    device_id: str = Field(..., description="Ma thiet bi (vd: M3_122026_002)")
    ble_pin: str = Field(..., description="Ma BLE Key 6 chu so")
    node_type: str = "M3"
    mfg_date: str | None = None
    company_name: str = "CTY CP INUT (iNut®)"
    product_line: str | None = None
    ble_name: str | None = None
    qr_data: str | None = None
    width: int = 400
    height: int = 300
    copies: int = 1
    density: int | None = None
    speed: int | None = None
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


@router.post("/print-m3-vnmap")
def clabel_print_m3_vnmap(
    payload: ClabelM3VnmapPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In tem xuat xuong Gateway M3 VNMap / IoTPro BLE (40x30mm) kem QR chuan secohome://ble-wifi."""
    try:
        return clabel.print_m3_vnmap_label(
            device_id=payload.device_id,
            ble_pin=payload.ble_pin,
            node_type=payload.node_type,
            mfg_date=payload.mfg_date,
            company_name=payload.company_name,
            product_line=payload.product_line,
            ble_name=payload.ble_name,
            qr_data=payload.qr_data,
            width=payload.width,
            height=payload.height,
            copies=payload.copies,
            density=payload.density,
            speed=payload.speed,
            mac=payload.mac,
            gateway_host=payload.gateway_host,
            print_remote=payload.print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem xuất xưởng M3 VNMap qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-usb-hub")
def clabel_preview_usb_hub(
    line1: str = Query(default="USB HUB 0 =>", description="Dong 1 (mac dinh: 'USB HUB 0 =>')"),
    line2: str = Query(default="USB HUB 1 =>", description="Dong 2 (mac dinh: 'USB HUB 1 =>')"),
    sub1: str | None = Query(default=None, description="Dong phu nho ben duoi dong 1"),
    sub2: str | None = Query(default=None, description="Dong phu nho ben duoi dong 2"),
    header: str | None = Query(default=None, description="Tieu de tren cung tem (tuy chon)"),
    align: Literal["center", "left"] = Query(default="center", description="Can giua hoac can trai"),
    border: bool = Query(default=True),
    safe_height_mm: float | None = Query(default=None, description="Vung chieu cao an toan mm (vd: 24 cho canh box 28mm)"),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit cua Tem USB HUB 0 => / USB HUB 1 => (400x300)."""
    img = clabel.render_usb_hub_label(
        line1=line1,
        line2=line2,
        sub1=sub1,
        sub2=sub2,
        header=header,
        align=align,
        border=border,
        safe_height_mm=safe_height_mm,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-usb-hub")
def clabel_print_usb_hub(
    line1: str = Query(default="USB HUB 0 =>", description="Dong 1 (mac dinh: 'USB HUB 0 =>')"),
    line2: str = Query(default="USB HUB 1 =>", description="Dong 2 (mac dinh: 'USB HUB 1 =>')"),
    sub1: str | None = Query(default=None),
    sub2: str | None = Query(default=None),
    header: str | None = Query(default=None),
    align: Literal["center", "left"] = Query(default="center"),
    safe_height_mm: float | None = Query(default=None),
    copies: int = Query(default=1, ge=1, le=20),
    print_remote: bool = Query(default=True),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In nhanh tem 'USB HUB 0 => / USB HUB 1 =>' (400x300) qua BLE Gateway 77.88.207.23."""
    try:
        return clabel.print_usb_hub_label(
            line1=line1,
            line2=line2,
            sub1=sub1,
            sub2=sub2,
            header=header,
            align=align,
            safe_height_mm=safe_height_mm,
            copies=copies,
            print_remote=print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem USB HUB qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


class Hub7PrintRequest(BaseModel):
    hub_index: int | str = 1
    device_id: str = ""
    site_label: str = ""
    baud_label: str = "9600 8N1"
    ports: dict[str, str] | None = None
    usb_bus_hint: str | None = None
    orientation: Literal["portrait", "landscape"] = "portrait"
    width: int = 400
    height: int = 300
    copies: int = Field(default=1, ge=1, le=20)
    density: int | None = None
    speed: int | None = None
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


class Relay4chPrintRequest(BaseModel):
    device_id: str = ""
    site_label: str = ""
    hub_port: str = "HUB 0.3"
    slave_id: int | str = 1
    baud_label: str = "9600 8N1"
    voltage: str = "12V"
    channels: list[str] | None = None
    button_locked: bool = True
    lock_note: str = "Điều khiển qua App / Web"
    orientation: Literal["portrait", "landscape"] = "portrait"
    width: int = 400
    height: int = 300
    copies: int = Field(default=1, ge=1, le=20)
    density: int | None = None
    speed: int | None = None
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


class RouterWifiPrintRequest(BaseModel):
    device_id: str = ""
    site_label: str = ""
    router_model: str = "Kasda KW5515"
    ssid: str = "iNut-WiFi"
    wifi_pass: str = "inut12345"
    router_ip: str = "192.168.30.1"
    wan_note: str = "Mạng nhà (Internet)"
    lan_target: str = "HUB 0.4.2 (LAN0)"
    width: int = 400
    height: int = 300
    copies: int = Field(default=1, ge=1, le=20)
    density: int | None = None
    speed: int | None = None
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


class Rs485StickPrintRequest(BaseModel):
    port_code: str = "H1.1"
    short_name: str = "CB T1.1"
    hub_port_full: str = "HUB 1 · Cổng .1"
    detail_line: str = "CB Nhiệt Ẩm T1.1 · 9600 8N1"
    device_id: str = ""
    site_label: str = ""
    spine_mm: float = 12.0
    width: int = 400
    height: int = 300
    copies: int = Field(default=1, ge=1, le=20)
    density: int | None = None
    speed: int | None = None
    mac: str | None = None
    gateway_host: str | None = None
    print_remote: bool = True


@router.get("/preview-hub7")
def clabel_preview_hub7(
    hub_index: str = Query(default="1"),
    device_id: str = Query(default=""),
    site_label: str = Query(default=""),
    baud_label: str = Query(default="9600 8N1"),
    ports_json: str | None = Query(default=None),
    orientation: Literal["portrait", "landscape"] = Query(default="portrait"),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit Tem so do mat bac USB Hub 7 cong (5+2 cong)."""
    try:
        ports = json.loads(ports_json) if ports_json else None
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"ports_json khong hop le: {exc}") from exc
    img = clabel.render_hub7_map_label(
        hub_index=hub_index,
        device_id=device_id,
        site_label=site_label,
        baud_label=baud_label,
        ports=ports,
        orientation=orientation,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-hub7")
def clabel_print_hub7(
    payload: Hub7PrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In tem so do mat bac USB Hub 7 cong (5+2 cong) qua BLE Gateway."""
    try:
        return clabel.print_hub7_map_label(
            hub_index=payload.hub_index,
            device_id=payload.device_id,
            site_label=payload.site_label,
            baud_label=payload.baud_label,
            ports=payload.ports,
            usb_bus_hint=payload.usb_bus_hint,
            orientation=payload.orientation,
            width=payload.width,
            height=payload.height,
            copies=payload.copies,
            density=payload.density,
            speed=payload.speed,
            mac=payload.mac,
            gateway_host=payload.gateway_host,
            print_remote=payload.print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem sơ đồ USB Hub 7 cổng qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-relay4ch")
def clabel_preview_relay4ch(
    device_id: str = Query(default=""),
    site_label: str = Query(default=""),
    hub_port: str = Query(default="HUB 0.3"),
    slave_id: str = Query(default="1"),
    baud_label: str = Query(default="9600 8N1"),
    voltage: str = Query(default="12V"),
    channels_csv: str | None = Query(default=None),
    button_locked: bool = Query(default=True),
    orientation: Literal["portrait", "landscape"] = Query(default="portrait"),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit Tem Hop Relay 4 kenh RS485."""
    ch = [c.strip() for c in channels_csv.split(",")] if channels_csv else None
    img = clabel.render_relay4ch_label(
        device_id=device_id,
        site_label=site_label,
        hub_port=hub_port,
        slave_id=slave_id,
        baud_label=baud_label,
        voltage=voltage,
        channels=ch,
        button_locked=button_locked,
        orientation=orientation,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-relay4ch")
def clabel_print_relay4ch(
    payload: Relay4chPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In tem Hop Relay 4 kenh RS485 qua BLE Gateway."""
    try:
        return clabel.print_relay4ch_label(
            device_id=payload.device_id,
            site_label=payload.site_label,
            hub_port=payload.hub_port,
            slave_id=payload.slave_id,
            baud_label=payload.baud_label,
            voltage=payload.voltage,
            channels=payload.channels,
            button_locked=payload.button_locked,
            lock_note=payload.lock_note,
            orientation=payload.orientation,
            width=payload.width,
            height=payload.height,
            copies=payload.copies,
            density=payload.density,
            speed=payload.speed,
            mac=payload.mac,
            gateway_host=payload.gateway_host,
            print_remote=payload.print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem Hộp Relay 4CH RS485 qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-router-wifi")
def clabel_preview_router_wifi(
    device_id: str = Query(default=""),
    site_label: str = Query(default=""),
    router_model: str = Query(default="Kasda KW5515"),
    ssid: str = Query(default="iNut-WiFi"),
    wifi_pass: str = Query(default="inut12345"),
    router_ip: str = Query(default="192.168.30.1"),
    wan_note: str = Query(default="Mạng nhà (Internet)"),
    lan_target: str = Query(default="HUB 0.4.2 (LAN0)"),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit Tem Router Wi-Fi (40x30mm)."""
    img = clabel.render_router_wifi_label(
        device_id=device_id,
        site_label=site_label,
        router_model=router_model,
        ssid=ssid,
        wifi_pass=wifi_pass,
        router_ip=router_ip,
        wan_note=wan_note,
        lan_target=lan_target,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-router-wifi")
def clabel_print_router_wifi(
    payload: RouterWifiPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In tem Router Wi-Fi qua BLE Gateway."""
    try:
        return clabel.print_router_wifi_label(
            device_id=payload.device_id,
            site_label=payload.site_label,
            router_model=payload.router_model,
            ssid=payload.ssid,
            wifi_pass=payload.wifi_pass,
            router_ip=payload.router_ip,
            wan_note=payload.wan_note,
            lan_target=payload.lan_target,
            width=payload.width,
            height=payload.height,
            copies=payload.copies,
            density=payload.density,
            speed=payload.speed,
            mac=payload.mac,
            gateway_host=payload.gateway_host,
            print_remote=payload.print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem Router Wi-Fi qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


@router.get("/preview-rs485-stick")
def clabel_preview_rs485_stick(
    port_code: str = Query(default="H1.1"),
    short_name: str = Query(default="CB T1.1"),
    hub_port_full: str = Query(default="HUB 1 · Cổng .1"),
    detail_line: str = Query(default="CB Nhiệt Ẩm T1.1 · 9600 8N1"),
    device_id: str = Query(default=""),
    site_label: str = Query(default=""),
    spine_mm: float = Query(default=12.0),
    width: int = Query(default=400),
    height: int = Query(default=300),
    user: CurrentUser = Depends(require_clabel_access),
) -> Response:
    """Xem truoc anh PNG 1-bit Tem Wrap-L cho cuc USB-RS485 CH340 (12mm + 18mm)."""
    img = clabel.render_rs485_stick_label(
        port_code=port_code,
        short_name=short_name,
        hub_port_full=hub_port_full,
        detail_line=detail_line,
        device_id=device_id,
        site_label=site_label,
        spine_mm=spine_mm,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@router.post("/print-rs485-stick")
def clabel_print_rs485_stick(
    payload: Rs485StickPrintRequest,
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """In tem Wrap-L cho cuc USB-RS485 CH340 qua BLE Gateway."""
    try:
        return clabel.print_rs485_stick_label(
            port_code=payload.port_code,
            short_name=payload.short_name,
            hub_port_full=payload.hub_port_full,
            detail_line=payload.detail_line,
            device_id=payload.device_id,
            site_label=payload.site_label,
            spine_mm=payload.spine_mm,
            width=payload.width,
            height=payload.height,
            copies=payload.copies,
            density=payload.density,
            speed=payload.speed,
            mac=payload.mac,
            gateway_host=payload.gateway_host,
            print_remote=payload.print_remote,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi in tem USB-RS485 Wrap-L qua BLE Gateway", exc, "ksp.clabel"),
        ) from exc


class SanxuatBatchRequest(BaseModel):
    device_ids: str | list[str] = Field(
        ...,
        description="Danh sach ma thiet bi cach nhau dau phay hoac mang (vd: 'inut_207_153,inut_207_159,...').",
    )
    batch_code: str | None = None
    title: str = "Quá trình sản xuất iNut Data Logger v1.1"
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip"
    product_line: str = "Rockchip · Xuất xưởng v1.1 ©"
    a_thang_iot: bool = False
    wifi_pass: str = "inut12345"
    auto_print_missing_clabel: bool = True
    force_reprint_clabel: bool = False
    print_batch_sheet_remote: bool = True
    inut_dev_host: str = "inut-dev"
    inut_dev_printer: str = "TP732H"
    host: str | None = None
    printer_name: str | None = None


@router.get("/sanxuat-devices")
def list_sanxuat_devices(
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Danh sach toan bo ma thiet bi da in tem Clabel 400x300 trong Qua trinh San xuat v1.1."""
    from sqlalchemy import desc, select
    from .db import SanxuatDeviceLabel, init_db

    init_db()
    rows = db.scalars(
        select(SanxuatDeviceLabel).order_by(desc(SanxuatDeviceLabel.updated_at), desc(SanxuatDeviceLabel.id))
    ).all()
    return {
        "count": len(rows),
        "devices": [
            {
                "id": r.id,
                "device_id": r.device_id,
                "model_name": r.model_name,
                "wifi_pass": r.wifi_pass,
                "mfg_date": r.mfg_date,
                "is_clabel_printed": r.is_clabel_printed,
                "clabel_print_count": r.clabel_print_count,
                "clabel_printed_at": r.clabel_printed_at.isoformat() if r.clabel_printed_at else None,
                "last_batch_code": r.last_batch_code,
            }
            for r in rows
        ],
    }


@router.get("/sanxuat-batches")
def list_sanxuat_batches(
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Danh sach cac to phieu lo san xuat 70x100 da xuat trong Qua trinh San xuat iNut Data Logger v1.1."""
    from sqlalchemy import desc, select
    from .db import SanxuatBatchSheet, init_db

    init_db()
    base_url = get_settings().public_base_url.rstrip("/")
    rows = db.scalars(select(SanxuatBatchSheet).order_by(desc(SanxuatBatchSheet.id))).all()
    return {
        "count": len(rows),
        "batches": [
            {
                "id": r.id,
                "batch_code": r.batch_code,
                "title": r.title,
                "model_name": r.model_name,
                "device_count": r.device_count,
                "device_ids_csv": r.device_ids_csv,
                "already_clabel_printed_csv": r.already_clabel_printed_csv,
                "auto_clabel_printed_csv": r.auto_clabel_printed_csv,
                "pdf_doc_id": r.pdf_doc_id,
                "share_token": r.share_token,
                "share_url": f"{base_url}/s/{r.share_token}" if r.share_token else "",
                "is_printed": r.is_printed,
                "printed_at": r.printed_at.isoformat() if r.printed_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/sanxuat-batch")
def run_sanxuat_batch_post(
    payload: SanxuatBatchRequest,
    db: Session = Depends(get_session),
    user: CurrentUser = Depends(require_clabel_access),
) -> dict[str, Any]:
    """Chay quy trinh Batch Printer San Xuat qua JSON POST."""
    try:
        eff_model = payload.model_name
        eff_prod_line = payload.product_line
        if payload.a_thang_iot:
            if eff_model == "iNut Smartcity - Data Logger v1.1 - Rockchip":
                eff_model = "iNut Smartcity - Data Logger v1.1"
            if eff_prod_line == "Rockchip · Xuất xưởng v1.1 ©":
                eff_prod_line = "iNut Smartcity · Xuất xưởng v1.1 ©"
        eff_host = payload.host if payload.host is not None else payload.inut_dev_host
        eff_printer = payload.printer_name if payload.printer_name is not None else payload.inut_dev_printer
        return clabel.run_sanxuat_batch_printer(
            db,
            device_ids=payload.device_ids,
            batch_code=payload.batch_code,
            title=payload.title,
            model_name=eff_model,
            product_line=eff_prod_line,
            wifi_pass=payload.wifi_pass,
            auto_print_missing_clabel=payload.auto_print_missing_clabel,
            force_reprint_clabel=payload.force_reprint_clabel,
            print_batch_sheet_remote=payload.print_batch_sheet_remote,
            inut_dev_host=eff_host,
            inut_dev_printer=eff_printer,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=error_detail("Lỗi chạy Batch Printer Sản Xuất", exc, "ksp.clabel"),
        ) from exc
