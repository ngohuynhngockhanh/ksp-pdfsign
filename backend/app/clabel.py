"""Driver & Renderer cho may in nhan nhiet Clabel CT221B (qua BLE Gateway inut-ble).

Protocol duoc dich nguoc (reverse-engineered) bang REA MCP tu:
1. Clabel Android APK (`com.ct.clabel.mini` / `com.dudian.dlableprinter`):
   - BLE GATT Service UUID: `49535343-fe7d-4ae5-8fa9-9fafd205e455` (ISSC Transparent UART)
   - Notify Characteristic: `49535343-1e4d-4bd9-ba61-23c647249616` (value handle `0x000e`, CCCD `0x000f`)
   - Write Characteristic:  `49535343-8841-43f4-a8d4-ecbe34729bb3` (value handle `0x0011`, props `0x0c` Write/WriteNoResp)
   - Flow Characteristic:   `49535343-aca3-481c-91ec-d85e28a60318` (value handle `0x0013`, CCCD `0x0014`)
   - Classic BT SPP UUID:   `00001101-0000-1000-8000-00805f9b34fb`
   - BLE MTU negotiation: request 512 -> neg 240, chunk size 180 bytes (`PrintConnectController.C = 180`).
2. Clabel Linux CUPS Driver (`rastertolabel` & `ClabelCT221B.ppd`, ModelNumber = 20):
   - Do phan giai: 203 DPI (`8 dots/mm`).
   - Kho giay mac dinh: `400x300` (0.1mm) = `40mm x 30mm` = `320 x 240 dots` (`40 bytes/row x 240 rows = 9600 bytes`).
   - Ngon ngu lenh: TSPL (`SIZE`, `GAP`/`BLINE`, `DIRECTION`, `REFERENCE`, `SHIFT`, `OFFSET`, `DENSITY`, `SPEED`,
     `SET TEAR`, `SET PEEL`, `SET CUTTER`, `SET RIBBON`, `CLS`, `BITMAP`, `TEXT`, `BAR`, `BOX`, `CIRCLE`,
     `ELLIPSE`, `ERASE`, `REVERSE`, `BARCODE`, `QRCODE`, `DMATRIX`, `PDF417`, `PRINT`) ket hop khung vendor
     `CmdHelper$TSC` (`10 1f aa 55 ...`, `10 aX ... <crc8>`) va `TTLV4` (`dd 00 ... <crc8> dd`).
"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import shlex
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal, Sequence
from urllib.parse import quote

import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .config import REPO_ROOT, get_settings

# BLE GATT UUIDs & Handles tren Clabel CT221B-X420
CLABEL_SERVICE_UUID = "49535343-fe7d-4ae5-8fa9-9fafd205e455"
CLABEL_NOTIFY_UUID = "49535343-1e4d-4bd9-ba61-23c647249616"
CLABEL_WRITE_UUID = "49535343-8841-43f4-a8d4-ecbe34729bb3"
CLABEL_FLOW_UUID = "49535343-aca3-481c-91ec-d85e28a60318"
CLABEL_SPP_UUID = "00001101-0000-1000-8000-00805f9b34fb"

CLABEL_NOTIFY_HANDLE = 0x000E
CLABEL_NOTIFY_CCCD_HANDLE = 0x000F
CLABEL_WRITE_HANDLE = 0x0011
CLABEL_FLOW_HANDLE = 0x0013
CLABEL_FLOW_CCCD_HANDLE = 0x0014

DOTS_PER_MM = 8  # 203.2 DPI = 8 dots/mm
DEFAULT_BLE_CHUNK_SIZE = 180

FONT_REGULAR_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO_BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_MONO_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

# Bảng CRC-8 (polynomial 0x07) trich xuat tu .rodata cua rastertolabel & CRC8Util.b
CRC8_POLY07_TABLE: tuple[int, ...] = (
    0x00, 0x07, 0x0E, 0x09, 0x1C, 0x1B, 0x12, 0x15, 0x38, 0x3F, 0x36, 0x31, 0x24, 0x23, 0x2A, 0x2D,
    0x70, 0x77, 0x7E, 0x79, 0x6C, 0x6B, 0x62, 0x65, 0x48, 0x4F, 0x46, 0x41, 0x54, 0x53, 0x5A, 0x5D,
    0xE0, 0xE7, 0xEE, 0xE9, 0xFC, 0xFB, 0xF2, 0xF5, 0xD8, 0xDF, 0xD6, 0xD1, 0xC4, 0xC3, 0xCA, 0xCD,
    0x90, 0x97, 0x9E, 0x99, 0x8C, 0x8B, 0x82, 0x85, 0xA8, 0xAF, 0xA6, 0xA1, 0xB4, 0xB3, 0xBA, 0xBD,
    0xC7, 0xC0, 0xC9, 0xCE, 0xDB, 0xDC, 0xD5, 0xD2, 0xFF, 0xF8, 0xF1, 0xF6, 0xE3, 0xE4, 0xED, 0xEA,
    0xB7, 0xB0, 0xB9, 0xBE, 0xAB, 0xAC, 0xA5, 0xA2, 0x8F, 0x88, 0x81, 0x86, 0x93, 0x94, 0x9D, 0x9A,
    0x27, 0x20, 0x29, 0x2E, 0x3B, 0x3C, 0x35, 0x32, 0x1F, 0x18, 0x11, 0x16, 0x03, 0x04, 0x0D, 0x0A,
    0x57, 0x50, 0x59, 0x5E, 0x4B, 0x4C, 0x45, 0x42, 0x6F, 0x68, 0x61, 0x66, 0x73, 0x74, 0x7D, 0x7A,
    0x89, 0x8E, 0x87, 0x80, 0x95, 0x92, 0x9B, 0x9C, 0xB1, 0xB6, 0xBF, 0xB8, 0xAD, 0xAA, 0xA3, 0xA4,
    0xF9, 0xFE, 0xF7, 0xF0, 0xE5, 0xE2, 0xEB, 0xEC, 0xC1, 0xC6, 0xCF, 0xC8, 0xDD, 0xDA, 0xD3, 0xD4,
    0x69, 0x6E, 0x67, 0x60, 0x75, 0x72, 0x7B, 0x7C, 0x51, 0x56, 0x5F, 0x58, 0x4D, 0x4A, 0x43, 0x44,
    0x19, 0x1E, 0x17, 0x10, 0x05, 0x02, 0x0B, 0x0C, 0x21, 0x26, 0x2F, 0x28, 0x3D, 0x3A, 0x33, 0x34,
    0x4E, 0x49, 0x40, 0x47, 0x52, 0x55, 0x5C, 0x5B, 0x76, 0x71, 0x78, 0x7F, 0x6A, 0x6D, 0x64, 0x63,
    0x3E, 0x39, 0x30, 0x37, 0x22, 0x25, 0x2C, 0x2B, 0x06, 0x01, 0x08, 0x0F, 0x1A, 0x1D, 0x14, 0x13,
    0xAE, 0xA9, 0xA0, 0xA7, 0xB2, 0xB5, 0xBC, 0xBB, 0x96, 0x91, 0x98, 0x9F, 0x8A, 0x8D, 0x84, 0x83,
    0xDE, 0xD9, 0xD0, 0xD7, 0xC2, 0xC5, 0xCC, 0xCB, 0xE6, 0xE1, 0xE8, 0xEF, 0xFA, 0xFD, 0xF4, 0xF3,
)


def crc8_poly07(data: bytes) -> int:
    """Tinh CRC-8 (polynomial 0x07) dung trong TTLV4 va envelopedData cua Clabel."""
    crc = 0
    for b in data:
        crc = CRC8_POLY07_TABLE[(crc ^ b) & 0xFF]
    return crc


def crc8_sum(data: bytes) -> int:
    """Tinh checksum tong modulo 256 dung trong CmdHelper$TSC (CRC8Util.a)."""
    return sum(data) & 0xFF


def build_ttlv4_frame(
    func_main: int,
    func_sub: int,
    payload: bytes = b"",
    *,
    mark: int = 0x00,
) -> bytes:
    """Dong goi khung nhi phan TTLV4 / envelopedData cua Clabel:
    `0xdd <mark> <func_main> <func_sub> <len_hi> <len_lo> <payload...> <crc8> 0xdd`
    """
    if len(payload) > 0xFFFF:
        raise ValueError("Payload TTLV4 vuot qua 65535 bytes")
    body = bytes([
        mark & 0xFF,
        func_main & 0xFF,
        func_sub & 0xFF,
        (len(payload) >> 8) & 0xFF,
        len(payload) & 0xFF,
    ]) + payload
    crc = crc8_poly07(body)
    return b"\xdd" + body + bytes([crc, 0xDD])


def normalize_paper_size(width: int | float, height: int | float) -> tuple[int, int, int, int]:
    """Chuan hoa kich thuoc giay:
    - Neu truyen `400x300` (>= 120): hieu la don vi 0.1mm (400 -> 40mm, 300 -> 30mm).
    - Neu truyen `40x30` (<= 110): hieu la don vi mm (40mm x 30mm).
    Tra ve `(width_mm, height_mm, width_dots, height_dots)` tai 203 DPI (8 dots/mm).
    """
    w_val = float(width)
    h_val = float(height)
    if w_val >= 120 or h_val >= 120:
        w_mm = max(10, int(round(w_val / 10.0)))
        h_mm = max(10, int(round(h_val / 10.0)))
    else:
        w_mm = max(10, int(round(w_val)))
        h_mm = max(10, int(round(h_val)))
    w_dots = w_mm * DOTS_PER_MM
    h_dots = h_mm * DOTS_PER_MM
    return w_mm, h_mm, w_dots, h_dots


def _load_font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = []
    if mono and bold:
        candidates.append(FONT_MONO_BOLD_PATH)
    elif mono:
        candidates.append(FONT_MONO_PATH)
    elif bold:
        candidates.append(FONT_BOLD_PATH)
    candidates.append(FONT_REGULAR_PATH)
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_monochrome_image(
    source: str | Path | bytes | Image.Image,
    *,
    width: int | None = None,
    height: int | None = None,
    threshold: int = 172,
    dither: bool = False,
    preserve_outline: bool = True,
    invert: bool = False,
) -> Image.Image:
    """Chuyen doi anh / logo (bao gom logo iNut da sac RGBA) sang anh 1-bit sac net cho dau in nhiet."""
    if isinstance(source, Image.Image):
        im = source.convert("RGBA")
    elif isinstance(source, (bytes, bytearray)):
        im = Image.open(io.BytesIO(source)).convert("RGBA")
    else:
        im = Image.open(source).convert("RGBA")

    if width and height:
        im = im.resize((int(width), int(height)), Image.Resampling.LANCZOS)
    elif width:
        ratio = width / float(im.width)
        im = im.resize((int(width), max(1, int(round(im.height * ratio)))), Image.Resampling.LANCZOS)
    elif height:
        ratio = height / float(im.height)
        im = im.resize((max(1, int(round(im.width * ratio))), int(height)), Image.Resampling.LANCZOS)

    arr = np.array(im, dtype=np.float32)
    r, g, b, a = arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3]
    alpha = a / 255.0
    rc = r * alpha + 255.0 * (1.0 - alpha)
    gc = g * alpha + 255.0 * (1.0 - alpha)
    bc = b * alpha + 255.0 * (1.0 - alpha)
    lum = 0.299 * rc + 0.587 * gc + 0.114 * bc

    if dither:
        gray_img = Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L")
        if invert:
            gray_img = ImageOps.invert(gray_img)
        return gray_img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)

    black_mask = (lum <= float(threshold)) & (a > 96)

    if preserve_outline:
        # Neu anh co kenh alpha trong suot o goc (nhu logo iNut), ve vien 2px quanh khung ngoai
        opaque = (a > 128).astype(np.uint8) * 255
        if np.any(opaque == 0) and np.any(opaque > 0):
            opaque_img = Image.fromarray(opaque, mode="L")
            eroded = np.array(opaque_img.filter(ImageFilter.MinFilter(5)))
            outline_mask = (opaque > 128) & (eroded == 0)
            black_mask = black_mask | outline_mask

    if invert:
        black_mask = ~black_mask

    out = np.where(black_mask, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="L").convert("1")


def bitmap_to_tspl_bytes(img: Image.Image, *, threshold: int = 150) -> tuple[int, int, bytes]:
    """Chuyen anh PIL sang mang byte TSPL BITMAP (bit 0 = den/in, bit 1 = trang/khong in, MSB truoc).

    Tra ve `(width_bytes, height_dots, raw_bytes)`.
    """
    if img.mode != "1":
        img = render_monochrome_image(img, threshold=threshold, preserve_outline=False)
    w, h = img.size
    if w % 8 != 0:
        padded_w = ((w + 7) // 8) * 8
        padded = Image.new("1", (padded_w, h), 1)
        padded.paste(img, (0, 0))
        img = padded
        w = padded_w
    raw = img.tobytes()
    return w // 8, h, raw


class ClabelTSPLBuilder:
    """Bo sinh lenh TSPL + Clabel vendor commands day du cho CT221B."""

    def __init__(
        self,
        width: int = 400,
        height: int = 300,
        *,
        gap_mm: int = 2,
        media_type: Literal["gap", "continuous", "mark"] = "gap",
        density: int = 8,
        speed: int = 3,
        direction: int = 0,
        mirror: int = 0,
        tear: bool = True,
        peel: bool = False,
        ribbon: bool | None = None,
        offset_mm: int = 0,
        shift_x: int = 0,
        shift_y: int = 0,
        memory_print: bool | None = None,
    ) -> None:
        self.width_mm, self.height_mm, self.width_dots, self.height_dots = normalize_paper_size(width, height)
        self.gap_mm = int(gap_mm)
        self.media_type = media_type
        self.density = max(0, min(15, int(density)))
        self.speed = max(1, min(12, int(speed)))
        self.direction = 1 if direction else 0
        self.mirror = 1 if mirror else 0
        self.tear = bool(tear)
        self.peel = bool(peel)
        self.ribbon = ribbon
        self.offset_mm = int(offset_mm)
        self.shift_x = int(shift_x)
        self.shift_y = int(shift_y)
        self.memory_print = memory_print
        self._chunks: list[bytes] = []
        self._init_header()

    def _emit(self, cmd: str | bytes) -> "ClabelTSPLBuilder":
        if isinstance(cmd, str):
            self._chunks.append(cmd.encode("gb2312", errors="replace"))
        else:
            self._chunks.append(bytes(cmd))
        return self

    def _init_header(self) -> None:
        if self.memory_print is not None:
            self._emit(build_ttlv4_frame(0x05, 0x07, bytes([1 if self.memory_print else 0])))
        self._emit("\n")
        self._emit(f"SIZE {self.width_mm} mm,{self.height_mm} mm\r\n")
        self._emit(f"DIRECTION {self.direction},{self.mirror}\r\n")
        self._emit("REFERENCE 0,0\r\n")
        if self.media_type == "continuous":
            self._emit("GAP 0 mm,0 mm\r\n")
        elif self.media_type == "mark":
            self._emit(f"BLINE {max(1, self.gap_mm)} mm,0 mm\r\n")
        else:
            self._emit(f"GAP {self.gap_mm} mm,0 mm\r\n")
        if self.ribbon is not None:
            self._emit(f"SET RIBBON {'ON' if self.ribbon else 'OFF'}\r\n")
        self._emit(f"DENSITY {self.density}\r\n")
        self._emit(f"SET TEAR {'ON' if self.tear else 'OFF'}\r\n")
        if self.peel:
            self._emit("SET PEEL ON\r\n")
        self._emit(f"SPEED {self.speed}\r\n")
        if self.offset_mm != 0:
            self._emit(f"OFFSET {self.offset_mm} mm\r\n")
        if self.shift_x != 0 or self.shift_y != 0:
            self._emit(f"SHIFT {self.shift_x},{self.shift_y}\r\n")
        self._emit("CLS\r\n")

    def text(
        self,
        x: int,
        y: int,
        content: str,
        *,
        font: str = "TSS24.BF2",
        rotation: int = 0,
        x_mul: int = 1,
        y_mul: int = 1,
    ) -> "ClabelTSPLBuilder":
        """Lenh TSPL TEXT goc (dung font trong ROM may in: '1'..'8', 'TSS24.BF2')."""
        safe = content.replace('"', "'")
        return self._emit(f'TEXT {int(x)},{int(y)},"{font}",{int(rotation)},{int(x_mul)},{int(y_mul)},"{safe}"\r\n')

    def bar(self, x: int, y: int, width: int, height: int) -> "ClabelTSPLBuilder":
        """Ve thanh/duong den dac (`BAR x,y,w,h`)."""
        return self._emit(f"BAR {int(x)},{int(y)},{int(width)},{int(height)}\r\n")

    def box(
        self,
        x_start: int,
        y_start: int,
        x_end: int,
        y_end: int,
        thickness: int = 2,
        radius: int = 0,
    ) -> "ClabelTSPLBuilder":
        """Ve khung chu nhat (`BOX x1,y1,x2,y2,thickness[,radius]`)."""
        if radius > 0:
            return self._emit(
                f"BOX {int(x_start)},{int(y_start)},{int(x_end)},{int(y_end)},{int(thickness)},{int(radius)}\r\n"
            )
        return self._emit(f"BOX {int(x_start)},{int(y_start)},{int(x_end)},{int(y_end)},{int(thickness)}\r\n")

    def circle(self, x: int, y: int, diameter: int, thickness: int = 2) -> "ClabelTSPLBuilder":
        """Ve hinh tron (`CIRCLE x,y,diameter,thickness`)."""
        return self._emit(f"CIRCLE {int(x)},{int(y)},{int(diameter)},{int(thickness)}\r\n")

    def ellipse(self, x: int, y: int, width: int, height: int, thickness: int = 2) -> "ClabelTSPLBuilder":
        """Ve hinh elip (`ELLIPSE x,y,width,height,thickness`)."""
        return self._emit(f"ELLIPSE {int(x)},{int(y)},{int(width)},{int(height)},{int(thickness)}\r\n")

    def erase(self, x: int, y: int, width: int, height: int) -> "ClabelTSPLBuilder":
        """Xoa trang mot vung tren bo dem anh (`ERASE x,y,w,h`)."""
        return self._emit(f"ERASE {int(x)},{int(y)},{int(width)},{int(height)}\r\n")

    def reverse(self, x: int, y: int, width: int, height: int) -> "ClabelTSPLBuilder":
        """Dao nguoc mau den/trang mot vung (`REVERSE x,y,w,h`)."""
        return self._emit(f"REVERSE {int(x)},{int(y)},{int(width)},{int(height)}\r\n")

    def barcode(
        self,
        x: int,
        y: int,
        code: str,
        *,
        barcode_type: str = "128",
        height: int = 50,
        readable: int = 1,
        rotation: int = 0,
        narrow: int = 2,
        wide: int = 2,
    ) -> "ClabelTSPLBuilder":
        """In ma vach 1D native (`BARCODE`)."""
        safe = code.replace('"', "")
        return self._emit(
            f'BARCODE {int(x)},{int(y)},"{barcode_type}",{int(height)},{int(readable)},'
            f'{int(rotation)},{int(narrow)},{int(wide)},"{safe}"\r\n'
        )

    def qrcode(
        self,
        x: int,
        y: int,
        content: str,
        *,
        ecc: Literal["L", "M", "Q", "H"] = "M",
        cell_width: int = 4,
        mode: Literal["A", "M"] = "A",
        rotation: int = 0,
    ) -> "ClabelTSPLBuilder":
        """In ma QR native (`QRCODE`)."""
        safe = content.replace('"', '\\"')
        return self._emit(f'QRCODE {int(x)},{int(y)},{ecc},{int(cell_width)},{mode},{int(rotation)},"{safe}"\r\n')

    def dmatrix(self, x: int, y: int, width: int, height: int, content: str) -> "ClabelTSPLBuilder":
        """In ma DataMatrix 2D native (`DMATRIX`)."""
        safe = content.replace('"', '\\"')
        return self._emit(f'DMATRIX {int(x)},{int(y)},{int(width)},{int(height)},"{safe}"\r\n')

    def pdf417(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        content: str,
        *,
        rotation: int = 0,
    ) -> "ClabelTSPLBuilder":
        """In ma PDF417 native (`PDF417`)."""
        safe = content.replace('"', '\\"')
        return self._emit(f'PDF417 {int(x)},{int(y)},{int(width)},{int(height)},{int(rotation)},"{safe}"\r\n')

    def bitmap(
        self,
        x: int,
        y: int,
        image: Image.Image,
        *,
        mode: int = 1,
        threshold: int = 150,
    ) -> "ClabelTSPLBuilder":
        """Chen bitmap 1-bit (`BITMAP x,y,width_bytes,height,mode,data`)."""
        aligned_x = (int(x) // 8) * 8
        width_bytes, height_dots, raw = bitmap_to_tspl_bytes(image, threshold=threshold)
        self._emit(f"BITMAP {aligned_x},{int(y)},{width_bytes},{height_dots},{int(mode)},".encode("ascii"))
        self._emit(raw)
        self._emit(b"\r\n")
        return self

    def sound(self, level: int = 2, interval: int = 100) -> "ClabelTSPLBuilder":
        """Phat tieng bip tren may in (`SOUND level,interval`)."""
        return self._emit(f"SOUND {int(level)},{int(interval)}\r\n")

    def build(self, *, sets: int = 1, copies: int = 1) -> bytes:
        """Hoan tat lenh in voi `PRINT sets,copies` va tra ve chuoi byte TSPL."""
        out = b"".join(self._chunks)
        out += f"PRINT {max(1, int(sets))},{max(1, int(copies))}\r\n".encode("ascii")
        return out


def _wrap_text_lines(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines() or [""]:
        words = raw_line.split(" ")
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            candidate = f"{cur} {w}"
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                cur = candidate
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def render_elements_canvas(
    elements: Sequence[dict[str, Any]],
    *,
    width: int = 400,
    height: int = 300,
    border: bool = False,
    border_radius: int = 8,
    border_width: int = 2,
) -> Image.Image:
    """Render danh sach phan tu tuy chinh (text, logo, image, qrcode, barcode, box, line, badge, circle, reverse)
    len canvas 1-bit (mac dinh 320x240 dots cho kho giay 400x300 / 40x30mm).
    """
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    canvas = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(canvas)

    if border:
        if border_radius > 0:
            draw.rounded_rectangle(
                [2, 2, w_dots - 3, h_dots - 3],
                radius=border_radius,
                outline=0,
                width=border_width,
            )
        else:
            draw.rectangle([2, 2, w_dots - 3, h_dots - 3], outline=0, width=border_width)

    for el in elements:
        etype = str(el.get("type", "text")).lower()
        x = int(el.get("x", 0))
        y = int(el.get("y", 0))

        if etype == "text":
            content = str(el.get("text", el.get("content", "")))
            font_size = int(el.get("font_size", el.get("size", 16)))
            bold = bool(el.get("bold", False))
            mono = bool(el.get("mono", False))
            color = 1 if el.get("invert", False) else 0
            max_w = el.get("max_width")
            align = str(el.get("align", "left")).lower()
            line_spacing = int(el.get("line_spacing", 4))
            font = _load_font(font_size, bold=bold, mono=mono)

            if max_w:
                lines = _wrap_text_lines(draw, content, font, int(max_w))
            else:
                lines = content.splitlines() or [content]

            cur_y = y
            for ln in lines:
                bbox = draw.textbbox((0, 0), ln, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                draw_x = x
                if max_w:
                    if align == "center":
                        draw_x = x + max(0, (int(max_w) - tw) // 2)
                    elif align == "right":
                        draw_x = x + max(0, int(max_w) - tw)
                elif align == "center":
                    draw_x = max(0, (w_dots - tw) // 2)
                elif align == "right":
                    draw_x = max(0, w_dots - tw - x)
                draw.text((draw_x, cur_y), ln, font=font, fill=color)
                cur_y += max(font_size, th) + line_spacing

        elif etype in ("logo", "image"):
            img_w = el.get("width", el.get("size", 96))
            img_h = el.get("height", el.get("size", img_w))
            dither = bool(el.get("dither", False))
            thresh = int(el.get("threshold", 172))
            preserve_outline = bool(el.get("preserve_outline", etype == "logo"))
            invert = bool(el.get("invert", False))

            if etype == "logo" and not el.get("path") and not el.get("base64"):
                src: Any = get_settings().logo_path
            elif el.get("base64"):
                b64 = str(el["base64"])
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                src = base64.b64decode(b64)
            else:
                p = Path(str(el.get("path", "")))
                if not p.is_absolute():
                    p = (REPO_ROOT / p).resolve()
                src = p

            mono_im = render_monochrome_image(
                src,
                width=int(img_w) if img_w else None,
                height=int(img_h) if img_h else None,
                threshold=thresh,
                dither=dither,
                preserve_outline=preserve_outline,
                invert=invert,
            )
            canvas.paste(mono_im, (x, y))

        elif etype == "qrcode":
            data = str(el.get("data", el.get("content", "https://inut.vn")))
            size = int(el.get("size", el.get("width", 88)))
            center_logo = bool(el.get("center_logo", el.get("logo", False)))
            ecc_str = str(el.get("ecc", "H" if center_logo else "M")).upper()
            ecc_map = {
                "L": qrcode.constants.ERROR_CORRECT_L,
                "M": qrcode.constants.ERROR_CORRECT_M,
                "Q": qrcode.constants.ERROR_CORRECT_Q,
                "H": qrcode.constants.ERROR_CORRECT_H,
            }
            qr = qrcode.QRCode(
                version=None,
                error_correction=ecc_map.get(ecc_str, qrcode.constants.ERROR_CORRECT_H),
                box_size=4,
                border=int(el.get("border", 1)),
            )
            qr.add_data(data)
            qr.make(fit=True)
            qr_img = qr.make_image(fill_color="black", back_color="white").convert("1")
            qr_img = qr_img.resize((size, size), Image.Resampling.NEAREST)
            canvas.paste(qr_img, (x, y))
            if center_logo:
                c_size = max(16, int(round(size * 0.21)))
                cx = x + (size - c_size) // 2
                cy = y + (size - c_size) // 2
                draw.rounded_rectangle(
                    [cx - 2, cy - 2, cx + c_size + 1, cy + c_size + 1],
                    radius=3,
                    fill=1,
                    outline=0,
                    width=1,
                )
                mini_logo = render_monochrome_image(
                    get_settings().logo_path,
                    width=c_size,
                    height=c_size,
                    threshold=172,
                    preserve_outline=True,
                )
                canvas.paste(mini_logo, (cx, cy))
        elif etype == "barcode":
            code_val = str(el.get("code", el.get("data", el.get("content", ""))))
            bc_w = int(el.get("width", 180))
            bc_h = int(el.get("height", 48))
            show_text = bool(el.get("show_text", True))
            bc_img = _render_code128_pil(code_val, width=bc_w, height=bc_h, show_text=show_text)
            canvas.paste(bc_img, (x, y))

        elif etype == "line":
            x2 = int(el.get("x2", x + int(el.get("width", w_dots - 2 * x))))
            y2 = int(el.get("y2", y))
            lw = int(el.get("thickness", el.get("line_width", 2)))
            draw.line([(x, y), (x2, y2)], fill=0, width=lw)

        elif etype in ("box", "rect"):
            bw = int(el.get("width", 100))
            bh = int(el.get("height", 40))
            x2 = int(el.get("x2", x + bw))
            y2 = int(el.get("y2", y + bh))
            radius = int(el.get("radius", 0))
            thickness = int(el.get("thickness", 2))
            filled = bool(el.get("fill", False))
            if radius > 0:
                draw.rounded_rectangle(
                    [x, y, x2, y2],
                    radius=radius,
                    outline=0,
                    fill=0 if filled else None,
                    width=thickness,
                )
            else:
                draw.rectangle(
                    [x, y, x2, y2],
                    outline=0,
                    fill=0 if filled else None,
                    width=thickness,
                )

        elif etype == "badge":
            text = str(el.get("text", el.get("content", "")))
            font_size = int(el.get("font_size", 12))
            font = _load_font(font_size, bold=True, mono=bool(el.get("mono", True)))
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            pad_x = int(el.get("pad_x", 8))
            pad_y = int(el.get("pad_y", 5))
            bw = int(el.get("width", tw + pad_x * 2))
            bh = int(el.get("height", th + pad_y * 2))
            radius = int(el.get("radius", 5))
            draw.rounded_rectangle([x, y, x + bw, y + bh], radius=radius, fill=0)
            tx = x + max(pad_x, (bw - tw) // 2) if el.get("align") == "center" else x + pad_x
            ty = y + max(2, (bh - th) // 2 - 1)
            draw.text((tx, ty), text, font=font, fill=1)

        elif etype == "circle":
            r = int(el.get("radius", el.get("diameter", 30) // 2))
            thickness = int(el.get("thickness", 2))
            filled = bool(el.get("fill", False))
            draw.ellipse([x, y, x + 2 * r, y + 2 * r], outline=0, fill=0 if filled else None, width=thickness)

        elif etype == "reverse":
            rw = int(el.get("width", 100))
            rh = int(el.get("height", 30))
            region = canvas.crop((x, y, x + rw, y + rh)).convert("L")
            inv = ImageOps.invert(region).convert("1")
            canvas.paste(inv, (x, y))

    return canvas


def _render_code128_pil(code: str, *, width: int = 180, height: int = 48, show_text: bool = True) -> Image.Image:
    """Render ma vach Code128 1-bit bang python-barcode."""
    import barcode
    from barcode.writer import ImageWriter

    cls = barcode.get_barcode_class("code128")
    writer = ImageWriter()
    buf = io.BytesIO()
    bc = cls(code, writer=writer)
    bc.write(
        buf,
        options={
            "write_text": show_text,
            "module_width": 0.25,
            "module_height": 8.0,
            "font_size": 8,
            "text_distance": 2.5,
            "quiet_zone": 1.5,
        },
    )
    buf.seek(0)
    im = Image.open(buf).convert("L")
    im = im.resize((width, height), Image.Resampling.NEAREST)
    return im.point(lambda p: 0 if p < 160 else 255, mode="1")


def render_inut_label(
    *,
    title: str = "iNut JSC",
    subtitle: str = "IoT & Edge Computing",
    lines: Sequence[str] | None = None,
    badge: str = "INUT-BLE GATEWAY READY",
    footer_title: str = "Đắk Lắk - TP.HCM",
    footer_lines: Sequence[str] | None = None,
    qr_data: str | None = "https://inut.vn",
    barcode_data: str | None = None,
    logo_path: str | Path | None = None,
    show_logo: bool = True,
    border: bool = True,
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem nhan chuan iNut (400x300 / 40x30mm = 320x240 dots) voi Logo iNut + Text + Badge + QR/Barcode."""
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    if lines is None:
        lines = [
            f"Gateway: {get_settings().ble_gateway_host}",
            f"Printer: {get_settings().clabel_printer_name}",
            f"Size: {width}x{height} ({w_dots}x{h_dots}px)",
        ]
    if footer_lines is None:
        footer_lines = [
            "MST: 4401053694",
            "https://inut.vn",
        ]

    elements: list[dict[str, Any]] = []

    if show_logo:
        logo_size = min(104, h_dots // 2 - 16)
        elements.append({
            "type": "logo",
            "path": str(logo_path) if logo_path else str(get_settings().logo_path),
            "x": 12,
            "y": 14,
            "size": logo_size,
        })
        text_x = 12 + logo_size + 10
    else:
        text_x = 14

    if title:
        elements.append({
            "type": "text",
            "x": text_x,
            "y": 14,
            "text": title,
            "font_size": 22 if show_logo else 24,
            "bold": True,
            "max_width": w_dots - text_x - 10,
        })
    if subtitle:
        elements.append({
            "type": "text",
            "x": text_x,
            "y": 42,
            "text": subtitle,
            "font_size": 14,
            "bold": True,
            "max_width": w_dots - text_x - 10,
        })
        elements.append({
            "type": "line",
            "x": text_x,
            "y": 63,
            "x2": w_dots - 12,
            "thickness": 2,
        })

    info_y = 69 if subtitle else 46
    for ln in lines[:3]:
        elements.append({
            "type": "text",
            "x": text_x,
            "y": info_y,
            "text": ln,
            "font_size": 13,
            "max_width": w_dots - text_x - 8,
        })
        info_y += 18

    # Divider giua phan tren va phan duoi
    div_y = max(128, info_y + 4)
    elements.append({
        "type": "line",
        "x": 10,
        "y": div_y,
        "x2": w_dots - 10,
        "thickness": 2,
    })

    bottom_y = div_y + 8
    right_reserved = 104 if qr_data else 0

    if badge:
        elements.append({
            "type": "badge",
            "x": 12,
            "y": bottom_y,
            "width": w_dots - 24 - right_reserved,
            "height": 26,
            "text": badge,
            "font_size": 12,
            "mono": True,
        })
        bottom_y += 34

    if barcode_data:
        elements.append({
            "type": "barcode",
            "x": 12,
            "y": bottom_y,
            "width": w_dots - 24 - right_reserved,
            "height": max(36, h_dots - bottom_y - 10),
            "code": barcode_data,
            "show_text": True,
        })
    else:
        if footer_title:
            elements.append({
                "type": "text",
                "x": 12,
                "y": bottom_y,
                "text": footer_title,
                "font_size": 14,
                "bold": True,
                "max_width": w_dots - 20 - right_reserved,
            })
            bottom_y += 22
        for idx, fln in enumerate(footer_lines[:2]):
            elements.append({
                "type": "text",
                "x": 12,
                "y": bottom_y,
                "text": fln,
                "font_size": 12 if idx > 0 else 13,
                "mono": idx > 0,
                "bold": idx > 0,
                "max_width": w_dots - 20 - right_reserved,
            })
            bottom_y += 18

    if qr_data:
        qr_size = min(92, h_dots - div_y - 16)
        elements.append({
            "type": "qrcode",
            "x": w_dots - qr_size - 10,
            "y": div_y + 8,
            "size": qr_size,
            "data": qr_data,
        })

    return render_elements_canvas(elements, width=width, height=height, border=border)


def render_sanxuat_v1_1_label(
    device_id: str = "inut_200_177",
    *,
    mfg_date: str | None = None,
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip",
    product_line: str = "Rockchip · Xuất xưởng v1.1 ©",
    wifi_pass: str = "inut12345",
    serial_number: str | None = None,
    qr_data: str | None = None,
    qr_logo: bool = True,
    logo_path: str | Path | None = None,
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem nhan 'Mau Xuat Xuong v1.1 Rockchip' (400x300 / 40x30mm = 320x240 dots):
    - 100% nen trang (fill=1) + vien den & chu den (fill=0), khong dung nen den de tranh nhoe nhiet
    - Logo iNut sac net kem bieu tuong (R) Registered Trademark va (C) Copyright
    - Ten xuat hoa don chuan: 'iNut Smartcity - Data Logger v1.1 - Rockchip'
    - Khung huy hieu ★ MAKE IN VIETNAM (nen trang vien den)
    - Khung SN / Ma thiet bi duy nhat (vd: inut_207_153) + QR Code ma thiet bi (co logo iNut o tam)
    - Dong Pass Wi-Fi mac dinh: inut12345
    - Ngay san xuat (NSX) mac dinh la ngay goi lenh in (DD/MM/YYYY) + dau QC PASS (nen trang vien den)
    """
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    if not mfg_date:
        mfg_date = datetime.now().strftime("%d/%m/%Y")
    clean_id = (device_id or serial_number or "inut_200_177").strip()
    qr_payload = (qr_data or clean_id).strip()
    resolved_logo = Path(logo_path) if logo_path else get_settings().logo_path

    canvas = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(canvas)

    # Khung vien cong nghiep bo goc (320x240) - nen trang vien den
    draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=8, outline=0, width=2)

    # Goc tren ben trai: Logo iNut (60x60) + icon (R)
    logo_size = 60
    logo_x, logo_y = 10, 11
    logo_img = render_monochrome_image(
        resolved_logo,
        width=logo_size,
        height=logo_size,
        threshold=172,
        preserve_outline=True,
    )
    canvas.paste(logo_img, (logo_x, logo_y))

    font_r_badge = _load_font(10, bold=True)
    draw.ellipse(
        [logo_x + logo_size - 9, logo_y - 3, logo_x + logo_size + 5, logo_y + 11],
        fill=1,
        outline=0,
        width=1,
    )
    draw.text((logo_x + logo_size - 5, logo_y - 2), "R", font=font_r_badge, fill=0)

    # Cum tieu de ben phai logo (x = 78..310)
    hx = 78
    font_brand = _load_font(17, bold=True)
    draw.text((hx, 9), "iNut® JSC", font=font_brand, fill=0)

    # Huy hieu ★ MAKE IN VIETNAM (NỀN TRẮNG - VIỀN ĐEN 2PX - CHỮ ĐEN ĐẬM)
    miv_x, miv_y, miv_w, miv_h = 182, 8, 128, 22
    draw.rounded_rectangle([miv_x, miv_y, miv_x + miv_w, miv_y + miv_h], radius=4, fill=1, outline=0, width=2)
    font_miv = _load_font(10, bold=True)
    miv_text = "★ MAKE IN VIETNAM"
    bbox_miv = draw.textbbox((0, 0), miv_text, font=font_miv)
    tw_miv = bbox_miv[2] - bbox_miv[0]
    draw.text((miv_x + (miv_w - tw_miv) // 2, miv_y + 5), miv_text, font=font_miv, fill=0)

    # Tieu de ten xuat hoa don chuan: "iNut Smartcity - Data Logger v1.1 - Rockchip" hoac "iNut Smartcity - Data Logger v1.1"
    eff_product_line = product_line
    if "rockchip" not in model_name.lower() and product_line == "Rockchip · Xuất xưởng v1.1 ©":
        eff_product_line = "iNut Smartcity · Xuất xưởng v1.1 ©"

    font_inv1 = _load_font(12, bold=True)
    font_inv2 = _load_font(11, bold=True)
    if " - " in model_name and len(model_name) > 28:
        parts = model_name.split(" - ")
        if len(parts) >= 3:
            line1 = f"{parts[0]} - {parts[1]}"
            line2 = f"{' - '.join(parts[2:])} · Xuất xưởng ©"
        else:
            line1 = parts[0]
            line2 = f"{parts[1]} · Xuất xưởng ©"
        draw.text((hx, 34), line1, font=font_inv1, fill=0)
        draw.text((hx, 51), line2, font=font_inv2, fill=0)
    else:
        draw.text((hx, 34), model_name, font=font_inv1, fill=0)
        draw.text((hx, 51), eff_product_line, font=font_inv2, fill=0)
    # Duong phan cach ngang y = 74
    draw.line([(8, 74), (w_dots - 9, 74)], fill=0, width=2)

    # Cột trái (x = 10..198, y = 80..195):
    # 1. Khung SN / MÃ THIẾT BỊ (Nền trắng, viền đen 2px, chữ mã thiết bị to hơn 50%: 25px)
    box_x1, box_x2 = 8, 200
    box_w = box_x2 - box_x1
    draw.rounded_rectangle([box_x1, 79, box_x2, 136], radius=5, fill=1, outline=0, width=2)
    draw.line([(box_x1, 96), (box_x2, 96)], fill=0, width=1)
    font_tag = _load_font(10, bold=True)
    tag_txt = "SN / MÃ THIẾT BỊ (DEVICE ID)"
    bbox_tag = draw.textbbox((0, 0), tag_txt, font=font_tag)
    tw_tag = bbox_tag[2] - bbox_tag[0]
    draw.text((box_x1 + max(4, (box_w - tw_tag) // 2), 82), tag_txt, font=font_tag, fill=0)

    id_font_size = 25
    while id_font_size > 14:
        font_id = _load_font(id_font_size, bold=True, mono=True)
        bbox_id = draw.textbbox((0, 0), clean_id, font=font_id)
        if (bbox_id[2] - bbox_id[0]) <= (box_w - 8):
            break
        id_font_size -= 1
    font_id = _load_font(id_font_size, bold=True, mono=True)
    bbox_id = draw.textbbox((0, 0), clean_id, font=font_id)
    tw_id = bbox_id[2] - bbox_id[0]
    th_id = bbox_id[3] - bbox_id[1]
    id_y = 97 + max(1, (38 - th_id) // 2) - bbox_id[1]
    draw.text((box_x1 + max(3, (box_w - tw_id) // 2) - bbox_id[0], id_y), clean_id, font=font_id, fill=0)

    # 2. Dòng Pass Wi-Fi mặc định: inut12345 (Nền trắng, viền đen, chữ đen)
    draw.rounded_rectangle([box_x1, 141, box_x2, 165], radius=4, fill=1, outline=0, width=1)
    font_wifi_lbl = _load_font(11, bold=True)
    font_wifi_val = _load_font(12, bold=True, mono=True)
    draw.text((14, 147), "Pass Wi-Fi:", font=font_wifi_lbl, fill=0)
    draw.text((94, 146), wifi_pass, font=font_wifi_val, fill=0)

    # 3. Hộp Ngày sản xuất (NSX = ngày kêu in) + dấu QC PASS (Nền trắng, viền đen, chữ đen)
    draw.rounded_rectangle([box_x1, 170, box_x2, 195], radius=4, fill=1, outline=0, width=1)
    font_date = _load_font(11, bold=True)
    draw.text((14, 176), f"NSX: {mfg_date}", font=font_date, fill=0)
    draw.rounded_rectangle([140, 173, 196, 192], radius=3, fill=1, outline=0, width=1)
    font_qc = _load_font(9, bold=True, mono=True)
    draw.text((146, 177), "QC PASS", font=font_qc, fill=0)

    # Cột phải (x = 206..310, y = 80..200): QR Code mã thiết bị có logo iNut ở tâm (GIỮ NGUYÊN)
    qr_size = 104
    qr_x = w_dots - qr_size - 10
    qr_y = 80
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=4,
        border=1,
    )
    qr.add_data(qr_payload)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("1")
    qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.NEAREST)
    canvas.paste(qr_img, (qr_x, qr_y))

    if qr_logo:
        c_size = 22
        cx = qr_x + (qr_size - c_size) // 2
        cy = qr_y + (qr_size - c_size) // 2
        draw.rounded_rectangle(
            [cx - 2, cy - 2, cx + c_size + 1, cy + c_size + 1],
            radius=3,
            fill=1,
            outline=0,
            width=1,
        )
        mini_logo = render_monochrome_image(
            resolved_logo,
            width=c_size,
            height=c_size,
            threshold=172,
            preserve_outline=True,
        )
        canvas.paste(mini_logo, (cx, cy))

    font_qrcap = _load_font(9, bold=True, mono=True)
    cap_txt = f"QR: {clean_id}" if len(clean_id) <= 13 else "SCAN DEVICE ID"
    bbox_cap = draw.textbbox((0, 0), cap_txt, font=font_qrcap)
    tw_cap = bbox_cap[2] - bbox_cap[0]
    draw.text((qr_x + (qr_size - tw_cap) // 2, qr_y + qr_size + 2), cap_txt, font=font_qrcap, fill=0)

    # Chân trang (y = 201..237): Copyright © & Registered ® (Nền trắng, chữ đen)
    draw.line([(8, 201), (w_dots - 9, 201)], fill=0, width=2)
    font_foot_b = _load_font(10, bold=True)
    font_foot = _load_font(10, bold=False)
    draw.text((12, 206), "© 2026 INUT® JSC · DN KH&CN", font=font_foot_b, fill=0)
    draw.text((12, 220), "MST: 4401053694 · https://inut.vn", font=font_foot, fill=0)

    stamp_x, stamp_y, stamp_w, stamp_h = 226, 206, 84, 25
    draw.rounded_rectangle([stamp_x, stamp_y, stamp_x + stamp_w, stamp_y + stamp_h], radius=4, fill=1, outline=0, width=1)
    font_stamp = _load_font(10, bold=True)
    st_txt = "iNut® © v1.1"
    bbox_st = draw.textbbox((0, 0), st_txt, font=font_stamp)
    tw_st = bbox_st[2] - bbox_st[0]
    draw.text((stamp_x + (stamp_w - tw_st) // 2, stamp_y + 6), st_txt, font=font_stamp, fill=0)

    return canvas

def render_usb_hub_label(
    line1: str = "USB HUB 0 =>",
    line2: str = "USB HUB 1 =>",
    *,
    sub1: str | None = None,
    sub2: str | None = None,
    header: str | None = None,
    align: Literal["center", "left"] = "center",
    border: bool = True,
    safe_height_mm: float | None = None,
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem nhan 'USB HUB 0 => / USB HUB 1 =>' (400x300 / 40x30mm = 320x240 dots):
    - 2 o hop vien cong nghiep (rounded rectangle 2px) to ro, tu dong co dan co chu tu 34pt xuong 12pt
    - 100% nen trang vien den va chu den dam sac net, khong dung nen den de tranh nhoe nhiet
    - Ho tro `safe_height_mm` (vd: 24mm cho canh hong box RK3528 cao 28mm) de can le gon giua to 40x30mm,
      boc dan thang khong can cat keo va khong tran mep canh hop.
    """
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    im = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(im)

    if safe_height_mm is not None:
        safe_h = max(96, min(h_dots, int(round(float(safe_height_mm) * DOTS_PER_MM))))
        y_top = (h_dots - safe_h) // 2
        y_bot = y_top + safe_h - 1
    else:
        y_top = 2
        y_bot = h_dots - 3

    if border:
        draw.rounded_rectangle([2, y_top, w_dots - 3, y_bot], radius=7, outline=0, width=2)

    y_start = y_top + 6
    if header:
        hdr_h = 20 if safe_height_mm is not None else 18
        draw.rounded_rectangle([5, y_top + 3, w_dots - 6, y_top + 3 + hdr_h], radius=4, fill=0)
        f_hdr, bb_h = _fit_font(draw, header, w_dots - 22, hdr_h - 4, max_size=12, min_size=9, bold=True)
        tw_h, th_h = bb_h[2] - bb_h[0], bb_h[3] - bb_h[1]
        draw.text(
            ((w_dots - tw_h) // 2 - bb_h[0], y_top + 3 + (hdr_h - th_h) // 2 - bb_h[1]),
            header,
            font=f_hdr,
            fill=1,
        )
        y_start = y_top + 3 + hdr_h + 4

    available_h = (y_bot - 5) - y_start
    card_gap = 6 if safe_height_mm is not None else 10
    card_h = (available_h - card_gap) // 2

    c1_y1 = y_start + 1
    c1_y2 = c1_y1 + card_h
    c2_y1 = c1_y2 + card_gap
    c2_y2 = c2_y1 + card_h

    card_x1 = 8
    card_x2 = w_dots - 9
    card_w = card_x2 - card_x1

    draw.rounded_rectangle([card_x1, c1_y1, card_x2, c1_y2], radius=6, fill=1, outline=0, width=2)
    draw.rounded_rectangle([card_x1, c2_y1, card_x2, c2_y2], radius=6, fill=1, outline=0, width=2)

    def draw_slot(line_text: str, sub_text: str | None, cy1: int, cy2: int) -> None:
        inner_w = card_w - 20
        slot_h = cy2 - cy1
        inner_h = max(16, slot_h - (28 if sub_text else 14))
        max_sz = 34 if not sub_text else (24 if slot_h < 78 else 26)
        f_main, bb_main = _fit_font(draw, line_text, inner_w, inner_h, max_size=max_sz, min_size=12, bold=True)
        tw = bb_main[2] - bb_main[0]
        th = bb_main[3] - bb_main[1]

        if not sub_text:
            tx = card_x1 + (card_w - tw) // 2 - bb_main[0] if align == "center" else card_x1 + 14 - bb_main[0]
            ty = cy1 + (slot_h - th) // 2 - bb_main[1]
            draw.text((tx, ty), line_text, font=f_main, fill=0)
        else:
            f_sub, bb_sub = _fit_font(draw, sub_text, inner_w, max(12, slot_h - th - 12), max_size=12, min_size=9, bold=True)
            tw_s, th_s = bb_sub[2] - bb_sub[0], bb_sub[3] - bb_sub[1]

            gap_line = 4 if slot_h < 78 else 6
            total_h = th + th_s + gap_line
            start_y = cy1 + (slot_h - total_h) // 2
            tx1 = card_x1 + (card_w - tw) // 2 - bb_main[0] if align == "center" else card_x1 + 14 - bb_main[0]
            ty1 = start_y - bb_main[1]
            draw.text((tx1, ty1), line_text, font=f_main, fill=0)

            tx2 = card_x1 + (card_w - tw_s) // 2 - bb_sub[0] if align == "center" else card_x1 + 14 - bb_sub[0]
            ty2 = start_y + th + gap_line - bb_sub[1]
            draw.text((tx2, ty2), sub_text, font=f_sub, fill=0)

    draw_slot(line1, sub1, c1_y1, c1_y2)
    draw_slot(line2, sub2, c2_y1, c2_y2)

    return im


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    max_h: int,
    *,
    max_size: int = 20,
    min_size: int = 8,
    bold: bool = True,
    mono: bool = False,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, tuple[int, int, int, int]]:
    """Tim co chu lon nhat khop hoan toan trong khung (max_w x max_h) ma khong tran le."""
    for sz in range(max_size, min_size - 1, -1):
        f = _load_font(sz, bold=bold, mono=mono)
        bb = draw.textbbox((0, 0), text, font=f)
        if (bb[2] - bb[0]) <= max_w and (bb[3] - bb[1]) <= max_h:
            return f, bb
    f = _load_font(min_size, bold=bold, mono=mono)
    return f, draw.textbbox((0, 0), text, font=f)


def _draw_centered_box_text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    *,
    max_size: int = 16,
    min_size: int = 8,
    bold: bool = True,
    mono: bool = False,
    fill: int = 0,
    pad_x: int = 4,
    pad_y: int = 2,
    align: Literal["center", "left", "right"] = "center",
) -> None:
    x1, y1, x2, y2 = box
    bw = max(8, (x2 - x1) - pad_x * 2)
    bh = max(8, (y2 - y1) - pad_y * 2)
    f, bb = _fit_font(draw, text, bw, bh, max_size=max_size, min_size=min_size, bold=bold, mono=mono)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    if align == "left":
        tx = x1 + pad_x - bb[0]
    elif align == "right":
        tx = x2 - pad_x - tw - bb[0]
    else:
        tx = x1 + (x2 - x1 - tw) // 2 - bb[0]
    ty = y1 + (y2 - y1 - th) // 2 - bb[1]
    draw.text((tx, ty), text, font=f, fill=fill)


def _normalize_hub7_ports(ports: dict[str, str] | None) -> dict[str, str]:
    """Chuan hoa map 7 cong USB Hub 5+2 (.1, .2, .3, .4.1, .4.2, .4.3, .4.4)."""
    canonical = [".1", ".2", ".3", ".4.1", ".4.2", ".4.3", ".4.4"]
    out = {k: "Trống" for k in canonical}
    if not ports:
        return out
    for raw_k, raw_v in ports.items():
        k = str(raw_k).strip().replace("_", ".")
        if k.lower().startswith("hub"):
            k = re.sub(r"^hub\s*\d+\s*", "", k, flags=re.IGNORECASE).strip()
        if re.match(r"^[01]\.(1|2|3|4\.[1-4])$", k):
            k = k[1:]
        if not k.startswith("."):
            k = "." + k
        if k in out:
            val = str(raw_v or "").strip()
            out[k] = val if val else "Trống"
    return out


def _is_empty_port_label(val: str) -> bool:
    low = (val or "").strip().lower()
    return low in {"", "-", "--", "trong", "trống", "(trống)", "empty", "none", "free"}


def render_hub7_map_label(
    hub_index: int | str = 1,
    *,
    device_id: str = "",
    site_label: str = "",
    baud_label: str = "9600 8N1",
    ports: dict[str, str] | None = None,
    usb_bus_hint: str | None = None,
    orientation: Literal["portrait", "landscape"] = "portrait",
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem dan mat bac USB Hub 7 cong 2.0 (vo bac-den 81x46mm, mat bac giua ~28-32x80mm).

    Mac dinh `orientation='portrait'` (30mm rong x 40mm cao = 240x320 dots, tu dong xoay 90 do khi in len
    cuon giay 40x30mm qua `build_label_tspl`) de vua khit mat bac 28-32mm khong lem qua vien cao su den.

    Hinh hoc vat ly dung thuc te Hub 7 cong 5+2:
    - Canh TRAI (5 cong, tu tren xuong): `.4.2`, `.4.1`, `.3`, `.2`, `.1`
    - Canh PHAI (2 cong + day Host):
      - Doi dien `.4.2` la `.4.3`
      - Di xuong ke tiep (doi dien `.4.1`) la `.4.4`
      - Phia duoi (doi dien `.2`) la `DAY HOST ->` (cap noi Box iNut)
    """
    _, _, roll_w, roll_h = normalize_paper_size(width, height)
    if orientation == "portrait":
        w_dots, h_dots = min(roll_w, roll_h), max(roll_w, roll_h)
    else:
        w_dots, h_dots = max(roll_w, roll_h), min(roll_w, roll_h)

    port_map = _normalize_hub7_ports(ports)
    hub_str = str(hub_index).strip()
    dev_clean = (device_id or "").strip()
    site_clean = (site_label or "").strip()
    baud_clean = (baud_label or "").strip()
    if usb_bus_hint is None:
        usb_bus_hint = "USB 3.0 (Xanh)" if hub_str == "1" else "USB 2.0 (Đen)"

    im = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(im)

    if orientation == "landscape":
        # Fallback landscape 320x240 cho nguoi dung muon dan ngang
        draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=6, outline=0, width=2)
        draw.rounded_rectangle([4, 4, w_dots - 5, 28], radius=4, fill=0)
        hdr_txt = f"USB HUB {hub_str} · {dev_clean}" if dev_clean else f"USB HUB {hub_str}"
        _draw_centered_box_text(draw, (6, 4, w_dots - 7, 28), hdr_txt, max_size=14, min_size=10, bold=True, fill=1)
        sub_parts = [p for p in [site_clean, baud_clean] if p]
        if sub_parts:
            _draw_centered_box_text(draw, (6, 29, w_dots - 7, 45), " · ".join(sub_parts), max_size=11, min_size=9, bold=True)
        draw.line([(4, 46), (w_dots - 5, 46)], fill=0, width=1)
        mid_x = 166
        draw.line([(mid_x, 46), (mid_x, h_dots - 17)], fill=0, width=2)
        _draw_centered_box_text(draw, (5, 47, mid_x - 2, 62), "◄ CẠNH 5 CỔNG", max_size=10, min_size=8, bold=True)
        _draw_centered_box_text(draw, (mid_x + 2, 47, w_dots - 5, 62), "CẠNH 2 CỔNG ►", max_size=10, min_size=8, bold=True)
        draw.line([(4, 63), (w_dots - 5, 63)], fill=0, width=2)
        left_keys = [".4.2", ".4.1", ".3", ".2", ".1"]
        y_top, y_bot = 64, h_dots - 17
        row_h = (y_bot - y_top) / 5.0
        for idx, pk in enumerate(left_keys):
            ry1 = int(round(y_top + idx * row_h))
            ry2 = int(round(y_top + (idx + 1) * row_h))
            if idx > 0:
                draw.line([(4, ry1), (mid_x - 1, ry1)], fill=0, width=1)
            val = port_map[pk]
            empty = _is_empty_port_label(val)
            _draw_centered_box_text(draw, (6, ry1 + 1, 56, ry2 - 1), f"◄{pk}", max_size=12, min_size=9, bold=True, align="left")
            _draw_centered_box_text(draw, (56, ry1 + 1, mid_x - 3, ry2 - 1), "(Trống)" if empty else val, max_size=12, min_size=9, bold=not empty, align="left")
        for idx, pk in enumerate([".4.3", ".4.4"]):
            ry1 = int(round(y_top + idx * row_h))
            ry2 = int(round(y_top + (idx + 1) * row_h))
            draw.line([(mid_x + 1, ry2), (w_dots - 5, ry2)], fill=0, width=2 if idx == 1 else 1)
            val = port_map[pk]
            empty = _is_empty_port_label(val)
            _draw_centered_box_text(draw, (mid_x + 4, ry1 + 1, w_dots - 54, ry2 - 1), "(Trống)" if empty else val, max_size=12, min_size=9, bold=not empty, align="right")
            _draw_centered_box_text(draw, (w_dots - 54, ry1 + 1, w_dots - 6, ry2 - 1), f"{pk}►", max_size=12, min_size=9, bold=True, align="right")
        gy1 = int(round(y_top + 2 * row_h)) + 4
        draw.rounded_rectangle([mid_x + 6, gy1, w_dots - 8, y_bot - 4], radius=5, outline=0, width=2)
        _draw_centered_box_text(draw, (mid_x + 8, gy1 + 4, w_dots - 10, gy1 + 26), "DÂY HOST ►", max_size=13, min_size=10, bold=True)
        _draw_centered_box_text(draw, (mid_x + 8, gy1 + 26, w_dots - 10, gy1 + 44), f"Cáp Box ({usb_bus_hint})", max_size=10, min_size=8, bold=False)
        _draw_centered_box_text(draw, (mid_x + 8, gy1 + 44, w_dots - 10, y_bot - 6), "Đối diện .4.2 là .4.3", max_size=9, min_size=8, bold=True)
        draw.line([(4, y_bot), (w_dots - 5, y_bot)], fill=0, width=1)
        _draw_centered_box_text(draw, (6, y_bot + 1, w_dots - 7, h_dots - 4), "iNut® Smartcity · Cắm đúng lỗ Hub", max_size=9, min_size=8, bold=True)
        return im

    # PORTRAIT 240x320 (30mm rong x 40mm cao -> vua khit mat bac Hub 7 cong!)
    draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=6, outline=0, width=2)

    # 1. Top Inverted Header (y=4..32)
    draw.rounded_rectangle([4, 4, w_dots - 5, 32], radius=4, fill=0)
    hdr_txt = f"USB HUB {hub_str} · {dev_clean}" if dev_clean else f"USB HUB {hub_str}"
    _draw_centered_box_text(draw, (6, 4, w_dots - 7, 32), hdr_txt, max_size=14, min_size=10, bold=True, fill=1)

    # 2. Subtitle Bar (y=33..51)
    sub_parts = [p for p in [site_clean, baud_clean] if p]
    sub_txt = " · ".join(sub_parts) if sub_parts else f"Hub 7 cổng · {usb_bus_hint}"
    _draw_centered_box_text(draw, (6, 33, w_dots - 7, 51), sub_txt, max_size=11, min_size=8, bold=True)
    draw.line([(4, 52), (w_dots - 5, 52)], fill=0, width=1)

    # 3. Column Direction Header (y=53..69)
    mid_x = 123
    draw.line([(mid_x, 52), (mid_x, 300)], fill=0, width=2)
    _draw_centered_box_text(draw, (5, 53, mid_x - 2, 69), "◄ CẠNH 5 CỔNG", max_size=10, min_size=8, bold=True)
    _draw_centered_box_text(draw, (mid_x + 2, 53, w_dots - 5, 69), "2 CỔNG ►", max_size=10, min_size=8, bold=True)
    draw.line([(4, 70), (w_dots - 5, 70)], fill=0, width=2)

    # 4. 5 Aligned Physical Port Rows (y=70..300 -> 46px/row)
    row_ys = [70, 116, 162, 208, 254, 300]
    left_keys = [".4.2", ".4.1", ".3", ".2", ".1"]
    for idx, pk in enumerate(left_keys):
        ry1, ry2 = row_ys[idx], row_ys[idx + 1]
        if idx > 0:
            draw.line([(4, ry1), (mid_x - 1, ry1)], fill=0, width=1)
        val = port_map[pk]
        empty = _is_empty_port_label(val)
        # Top half: port code with bold left arrow; bottom half: device label
        _draw_centered_box_text(
            draw, (6, ry1 + 2, mid_x - 4, ry1 + 23), f"◄ {pk}", max_size=15, min_size=11, bold=True, align="left"
        )
        _draw_centered_box_text(
            draw,
            (8, ry1 + 22, mid_x - 4, ry2 - 2),
            "(Trống)" if empty else val,
            max_size=14 if not empty else 11,
            min_size=9,
            bold=not empty,
            align="left",
        )

    # Right side Row 0 (.4.3 directly opposite .4.2) & Row 1 (.4.4 going down next, opposite .4.1)
    for idx, pk in enumerate([".4.3", ".4.4"]):
        ry1, ry2 = row_ys[idx], row_ys[idx + 1]
        draw.line([(mid_x + 1, ry2), (w_dots - 5, ry2)], fill=0, width=2 if idx == 1 else 1)
        val = port_map[pk]
        empty = _is_empty_port_label(val)
        _draw_centered_box_text(
            draw, (mid_x + 4, ry1 + 2, w_dots - 6, ry1 + 23), f"{pk} ►", max_size=15, min_size=11, bold=True, align="right"
        )
        _draw_centered_box_text(
            draw,
            (mid_x + 4, ry1 + 22, w_dots - 8, ry2 - 2),
            "(Trống)" if empty else val,
            max_size=14 if not empty else 11,
            min_size=9,
            bold=not empty,
            align="right",
        )

    # Right side Rows 2-4 (y=162..300): Host Cable Orientation Guide Box
    gx1, gy1, gx2, gy2 = mid_x + 6, 168, w_dots - 7, 294
    draw.rounded_rectangle([gx1, gy1, gx2, gy2], radius=5, outline=0, width=2)
    draw.rounded_rectangle([gx1 + 2, gy1 + 2, gx2 - 2, gy1 + 22], radius=3, fill=0)
    _draw_centered_box_text(draw, (gx1 + 2, gy1 + 2, gx2 - 2, gy1 + 22), "HƯỚNG DÁN", max_size=10, min_size=8, bold=True, fill=1)
    _draw_centered_box_text(draw, (gx1 + 3, gy1 + 26, gx2 - 3, gy1 + 49), "DÂY HOST ►", max_size=14, min_size=10, bold=True)
    _draw_centered_box_text(draw, (gx1 + 3, gy1 + 49, gx2 - 3, gy1 + 66), "(Cáp nối Box)", max_size=10, min_size=8, bold=False)
    draw.line([(gx1 + 5, gy1 + 70), (gx2 - 5, gy1 + 70)], fill=0, width=1)
    _draw_centered_box_text(draw, (gx1 + 3, gy1 + 74, gx2 - 3, gy1 + 92), usb_bus_hint, max_size=11, min_size=8, bold=True)
    _draw_centered_box_text(draw, (gx1 + 3, gy1 + 93, gx2 - 3, gy1 + 109), ".4.2 ↔ .4.3", max_size=11, min_size=8, bold=True)
    _draw_centered_box_text(draw, (gx1 + 3, gy1 + 109, gx2 - 3, gy2 - 2), "dưới .4.3 là .4.4", max_size=9, min_size=8, bold=False)

    # 5. Footer (y=300..317)
    draw.line([(4, 300), (w_dots - 5, 300)], fill=0, width=1)
    _draw_centered_box_text(draw, (5, 301, w_dots - 6, h_dots - 4), "iNut® Smartcity · Cắm đúng lỗ Hub", max_size=9, min_size=8, bold=True)

    return im


def render_relay4ch_label(
    *,
    device_id: str = "",
    site_label: str = "",
    hub_port: str = "HUB 0.3",
    slave_id: int | str = 1,
    baud_label: str = "9600 8N1",
    voltage: str = "12V",
    channels: Sequence[str] | None = None,
    button_locked: bool = True,
    lock_note: str = "Điều khiển qua App / Web",
    orientation: Literal["portrait", "landscape"] = "portrait",
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem dan Hop Relay 4 kenh RS485 (mac dinh Portrait 30x40mm = 240x320 dots).

    Thiet ke doc hep 30mm de dan vua khit khe mat phang (~30-32 x 70mm) giua hang domino xanh va
    4 lo den LED tren hop nhua Relay 4CH ma khong che den LED hay 4 nut nhan Do/Vang/Xanh/Den.
    """
    _, _, roll_w, roll_h = normalize_paper_size(width, height)
    if orientation == "portrait":
        w_dots, h_dots = min(roll_w, roll_h), max(roll_w, roll_h)
    else:
        w_dots, h_dots = max(roll_w, roll_h), min(roll_w, roll_h)

    ch_list = list(channels) if channels else [f"Kênh {i}" for i in range(1, 5)]
    while len(ch_list) < 4:
        ch_list.append(f"Kênh {len(ch_list) + 1}")
    ch_list = ch_list[:4]

    dev_clean = (device_id or "").strip()
    site_clean = (site_label or "").strip()
    im = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=6, outline=0, width=2)

    if orientation == "landscape":
        draw.rounded_rectangle([4, 4, w_dots - 5, 30], radius=4, fill=0)
        hdr = f"RELAY 4CH RS485 · {dev_clean}" if dev_clean else "RELAY 4CH RS485"
        _draw_centered_box_text(draw, (6, 4, w_dots - 7, 30), hdr, max_size=14, min_size=10, bold=True, fill=1)
        spec_txt = f"Cắm: {hub_port} · ID:{slave_id} · {baud_label} · {voltage}"
        _draw_centered_box_text(draw, (6, 32, w_dots - 7, 49), spec_txt, max_size=11, min_size=9, bold=True)
        draw.line([(4, 50), (w_dots - 5, 50)], fill=0, width=2)
        for idx, ch_name in enumerate(ch_list):
            ry1 = 53 + idx * 28
            ry2 = ry1 + 26
            draw.rounded_rectangle([8, ry1 + 2, 42, ry2 - 2], radius=4, fill=0)
            _draw_centered_box_text(draw, (8, ry1 + 2, 42, ry2 - 2), f"K{idx + 1}", max_size=12, min_size=9, bold=True, fill=1)
            _draw_centered_box_text(draw, (48, ry1 + 1, w_dots - 8, ry2 - 1), ch_name, max_size=13, min_size=9, bold=True, align="left")
            if idx < 3:
                draw.line([(8, ry2 + 1), (w_dots - 8, ry2 + 1)], fill=0, width=1)
        if button_locked:
            draw.rounded_rectangle([7, 168, w_dots - 8, 222], radius=5, outline=0, width=2)
            draw.rounded_rectangle([7, 168, w_dots - 8, 198], radius=5, fill=0)
            _draw_centered_box_text(draw, (10, 169, w_dots - 11, 197), "ĐÃ KHÓA NÚT NHẤN TẠI CHỖ (TĂNG ĐỘ BỀN)", max_size=12, min_size=9, bold=True, fill=1)
            _draw_centered_box_text(draw, (10, 199, w_dots - 11, 220), lock_note, max_size=12, min_size=9, bold=True)
        _draw_centered_box_text(draw, (6, 223, w_dots - 7, h_dots - 4), f"iNut® · {site_clean}" if site_clean else "iNut® Smartcity", max_size=9, min_size=8, bold=True)
        return im

    # PORTRAIT 240x320 (30mm rong x 40mm cao)
    draw.rounded_rectangle([4, 4, w_dots - 5, 48], radius=4, fill=0)
    _draw_centered_box_text(draw, (6, 5, w_dots - 7, 27), "RELAY 4CH RS485", max_size=16, min_size=11, bold=True, fill=1)
    hdr_sub = dev_clean if not site_clean else f"{dev_clean} · {site_clean}" if dev_clean else site_clean
    if hdr_sub:
        _draw_centered_box_text(draw, (6, 27, w_dots - 7, 46), hdr_sub, max_size=12, min_size=9, bold=True, fill=1)

    # Specs bar (y=50..82)
    _draw_centered_box_text(draw, (6, 50, w_dots - 7, 66), f"Cắm: {hub_port} · ID: {slave_id}", max_size=12, min_size=9, bold=True)
    _draw_centered_box_text(draw, (6, 66, w_dots - 7, 82), f"{baud_label} · Nguồn {voltage}", max_size=11, min_size=9, bold=True)
    draw.line([(4, 83), (w_dots - 5, 83)], fill=0, width=2)

    # 4 Relay Channels (y=85..209 -> 31px each)
    for idx, ch_name in enumerate(ch_list):
        ry1 = 85 + idx * 31
        ry2 = ry1 + 30
        if idx > 0:
            draw.line([(7, ry1), (w_dots - 8, ry1)], fill=0, width=1)
        draw.rounded_rectangle([8, ry1 + 4, 42, ry2 - 3], radius=4, fill=0)
        _draw_centered_box_text(draw, (8, ry1 + 4, 42, ry2 - 3), f"K{idx + 1}", max_size=13, min_size=10, bold=True, fill=1)
        _draw_centered_box_text(draw, (47, ry1 + 2, w_dots - 7, ry2 - 1), ch_name, max_size=14, min_size=10, bold=True, align="left")

    # Prominent Warning Banner (y=213..298)
    if button_locked:
        draw.rounded_rectangle([7, 213, w_dots - 8, 298], radius=6, outline=0, width=3)
        draw.rounded_rectangle([7, 213, w_dots - 8, 257], radius=5, fill=0)
        _draw_centered_box_text(draw, (10, 215, w_dots - 11, 236), "ĐÃ KHÓA NÚT NHẤN", max_size=14, min_size=10, bold=True, fill=1)
        _draw_centered_box_text(draw, (10, 235, w_dots - 11, 255), "TẠI CHỖ (TĂNG ĐỘ BỀN)", max_size=12, min_size=9, bold=True, fill=1)
        _draw_centered_box_text(draw, (10, 259, w_dots - 11, 279), lock_note, max_size=12, min_size=9, bold=True)
        _draw_centered_box_text(draw, (10, 279, w_dots - 11, 295), "Không bấm nút cơ trên hộp", max_size=10, min_size=8, bold=False)
    else:
        draw.rounded_rectangle([7, 215, w_dots - 8, 296], radius=6, outline=0, width=2)
        _draw_centered_box_text(draw, (10, 222, w_dots - 11, 254), "NÚT NHẤN TẠI CHỖ: MỞ", max_size=13, min_size=10, bold=True)
        _draw_centered_box_text(draw, (10, 256, w_dots - 11, 288), "Điều khiển: Nút cơ + App / Web", max_size=11, min_size=9, bold=False)

    draw.line([(4, 301), (w_dots - 5, 301)], fill=0, width=1)
    _draw_centered_box_text(draw, (5, 302, w_dots - 6, h_dots - 4), "iNut® Smartcity · RS485 Modbus", max_size=9, min_size=8, bold=True)
    return im


def render_router_wifi_label(
    *,
    device_id: str = "",
    site_label: str = "",
    router_model: str = "Kasda KW5515",
    ssid: str = "iNut-WiFi",
    wifi_pass: str = "inut12345",
    router_ip: str = "192.168.30.1",
    wan_note: str = "Mạng nhà (Internet)",
    lan_target: str = "HUB 0.4.2 (LAN0)",
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem dan mat tren Router Wi-Fi (40x30mm ngang = 320x240 dots)."""
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    dev_clean = (device_id or "").strip()
    site_clean = (site_label or "").strip()
    model_clean = (router_model or "").strip()

    im = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=8, outline=0, width=2)

    # Top Inverted Header (y=4..32)
    draw.rounded_rectangle([4, 4, w_dots - 5, 32], radius=5, fill=0)
    hdr = f"ROUTER WI-FI · {dev_clean}" if dev_clean else "ROUTER WI-FI"
    _draw_centered_box_text(draw, (8, 4, w_dots - 9, 32), hdr, max_size=15, min_size=10, bold=True, fill=1)

    # Subtitle (y=34..52)
    sub_parts = [p for p in [site_clean, model_clean] if p]
    if sub_parts:
        _draw_centered_box_text(draw, (8, 34, w_dots - 9, 52), " · ".join(sub_parts), max_size=12, min_size=9, bold=True)
    draw.line([(4, 53), (w_dots - 5, 53)], fill=0, width=1)

    # Row 1: SSID (y=57..93)
    draw.rounded_rectangle([9, 57, w_dots - 10, 93], radius=5, outline=0, width=2)
    draw.rounded_rectangle([11, 59, 78, 91], radius=4, fill=0)
    _draw_centered_box_text(draw, (11, 59, 78, 91), "Wi-Fi", max_size=14, min_size=10, bold=True, fill=1)
    _draw_centered_box_text(draw, (84, 59, w_dots - 14, 91), ssid, max_size=22, min_size=12, bold=True, align="left")

    # Row 2: Pass (y=97..132)
    draw.rounded_rectangle([9, 97, w_dots - 10, 132], radius=5, outline=0, width=2)
    draw.rounded_rectangle([11, 99, 78, 130], radius=4, fill=0)
    _draw_centered_box_text(draw, (11, 99, 78, 130), "Pass", max_size=14, min_size=10, bold=True, fill=1)
    pass_is_ascii = all(ord(c) < 128 for c in wifi_pass)
    _draw_centered_box_text(
        draw, (84, 99, w_dots - 14, 130), wifi_pass, max_size=18, min_size=11, bold=True, mono=pass_is_ascii, align="left"
    )

    # Row 3: IP Gateway (y=136..168)
    draw.rounded_rectangle([9, 136, w_dots - 10, 168], radius=5, outline=0, width=1)
    _draw_centered_box_text(draw, (14, 137, 82, 167), "IP Web:", max_size=13, min_size=10, bold=True, align="left")
    _draw_centered_box_text(draw, (84, 137, w_dots - 14, 167), router_ip, max_size=17, min_size=11, bold=True, mono=True, align="left")

    # Wiring Box (y=172..217)
    draw.rounded_rectangle([9, 172, w_dots - 10, 217], radius=5, outline=0, width=2)
    _draw_centered_box_text(draw, (14, 174, w_dots - 14, 195), f"WAN: {wan_note}", max_size=12, min_size=9, bold=True, align="left")
    draw.line([(13, 195), (w_dots - 14, 195)], fill=0, width=1)
    _draw_centered_box_text(draw, (14, 196, w_dots - 14, 216), f"LAN: Cắm → {lan_target}", max_size=12, min_size=9, bold=True, align="left")

    # Footer (y=219..235)
    _draw_centered_box_text(draw, (8, 220, w_dots - 9, h_dots - 4), "iNut® Smartcity · Không tự ý Reset Router", max_size=10, min_size=8, bold=True)
    return im


def render_rs485_stick_label(
    *,
    port_code: str = "H1.1",
    short_name: str = "CB T1.1",
    hub_port_full: str = "HUB 1 · Cổng .1",
    detail_line: str = "CB Nhiệt Ẩm T1.1 · 9600 8N1",
    device_id: str = "",
    site_label: str = "",
    spine_mm: float = 12.0,
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem Wrap-L (gap chu L 12mm + 18mm = 30mm, 1 to 40x30mm nguyen ban KHONG cat keo)
    cho tung cuc USB-RS485 CH340 xanh trong (~40-45mm than thang x 12-13mm canh hong x 18-24mm mat rong).

    - Dai tren `0..12mm` (canh hong mong lo len tren khi cam 5 cuc sat nhau tren Hub):
      Chu SIEU TO DAM (`H1.1 | CB T1.1`), doc ngay tu tren xuong!
    - Duong gap 90 do o moc `y = 12mm` (khong cat).
    - Dai duoi `12..30mm` (`18mm` om vuong goc sang mat phang rong cua cuc USB-RS485 cho sieu bam chac):
      Ghi ro `Cam: HUB 1 · Cong .1`, chi tiet cam bien/relay, va `inut_206_44 · 6.44 Chu Ly Pham`.
    """
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    fold_y = max(72, min(120, int(round(float(spine_mm) * DOTS_PER_MM))))

    im = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(im)

    # 1. TOP SPINE BAND (y = 3..fold_y-6) -> visible from above on Hub!
    sp_bot = fold_y - 5
    draw.rounded_rectangle([3, 3, w_dots - 4, sp_bot], radius=6, outline=0, width=2)
    # Left solid-black port badge (42% width)
    badge_x2 = 132 if len(port_code.strip()) <= 6 else 146
    draw.rounded_rectangle([5, 5, badge_x2, sp_bot - 2], radius=5, fill=0)
    code_is_ascii = all(ord(c) < 128 for c in port_code)
    _draw_centered_box_text(
        draw,
        (7, 6, badge_x2 - 2, sp_bot - 3),
        port_code.strip(),
        max_size=36,
        min_size=16,
        bold=True,
        mono=code_is_ascii,
        fill=1,
    )
    # Right giant bold short name
    _draw_centered_box_text(
        draw,
        (badge_x2 + 6, 6, w_dots - 8, sp_bot - 3),
        short_name.strip(),
        max_size=34,
        min_size=14,
        bold=True,
        fill=0,
    )

    # 2. FOLD GUIDE AT y = fold_y (12mm) — fold 90 deg, NO scissors!
    guide_y = fold_y + 2
    for dx in range(4, 82, 8):
        draw.line([(dx, guide_y), (min(dx + 4, 82), guide_y)], fill=0, width=1)
    for dx in range(238, w_dots - 4, 8):
        draw.line([(dx, guide_y), (min(dx + 4, w_dots - 5), guide_y)], fill=0, width=1)
    _draw_centered_box_text(
        draw, (84, fold_y - 4, 236, fold_y + 10), "▼ GẤP 90° ÔM THÂN ▼", max_size=9, min_size=8, bold=True
    )

    # 3. LOWER WIDE SIDE-FACE WRAP BAND (y = fold_y+12..h_dots-4, ~18mm)
    low_y1 = fold_y + 12
    low_y2 = h_dots - 4
    draw.rounded_rectangle([4, low_y1, w_dots - 5, low_y2], radius=6, outline=0, width=2)

    # Sub-row 1: Exact Hub + Port slot
    r1_y2 = low_y1 + 33
    _draw_centered_box_text(
        draw, (10, low_y1 + 3, w_dots - 11, r1_y2), f"Cắm: {hub_port_full}", max_size=17, min_size=11, bold=True
    )
    draw.line([(8, r1_y2 + 1), (w_dots - 9, r1_y2 + 1)], fill=0, width=1)

    # Sub-row 2: Sensor / Relay detail + baud
    r2_y1 = r1_y2 + 3
    r2_y2 = r2_y1 + 30
    _draw_centered_box_text(
        draw, (10, r2_y1, w_dots - 11, r2_y2), detail_line, max_size=14, min_size=10, bold=True
    )
    draw.line([(8, r2_y2 + 1), (w_dots - 9, r2_y2 + 1)], fill=0, width=1)

    # Sub-row 3: Device ID + Site
    r3_y1 = r2_y2 + 3
    r3_y2 = r3_y1 + 26
    dev_site = " · ".join([p for p in [device_id.strip(), site_label.strip()] if p]) or "iNut Smartcity"
    _draw_centered_box_text(
        draw, (10, r3_y1, w_dots - 11, r3_y2), dev_site, max_size=13, min_size=9, bold=True
    )

    # Micro-footer
    _draw_centered_box_text(
        draw, (10, r3_y2 + 1, w_dots - 11, low_y2 - 2), "iNut® Smartcity · Cắm đúng cổng Hub", max_size=10, min_size=8, bold=False
    )
    return im


def derive_iotpro_ble_pin(device_token: str | None) -> str:
    """Tinh ma PIN BLE 6 so chuan IoTPro (100% parity voi BleConfigManager.cpp & SecoHome crypto.ts)."""
    if not device_token:
        return "123456"
    digest = hashlib.sha1(device_token.encode("utf-8")).digest()
    val = int.from_bytes(digest[:4], "big")
    return str(100000 + (val % 900000))


def build_ble_wifi_qr_uri(
    device_id: str,
    ble_pin: str,
    *,
    node_type: str = "M3",
    ble_name: str | None = None,
) -> str:
    """Sinh chuoi QR chuan thong nhat de App SecoHome mo thang BLE Wi-Fi Toolkit:
        secohome://ble-wifi?t=<TYPE>&id=<ID>&pin=<6DIGITS>[&ble=<CUSTOM_ADV>]
    """
    raw_id = (device_id or "").strip()
    if raw_id.lower().startswith("iotpro_"):
        raw_id = raw_id[7:].strip()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,47}$", raw_id):
        raise ValueError(f"Ma thiet bi khong hop le cho QR BLE Wi-Fi: {device_id!r}")

    clean_pin = (ble_pin or "").strip()
    if not re.match(r"^\d{6}$", clean_pin):
        raise ValueError(f"Ma BLE Key/PIN phai gom dung 6 chu so: {ble_pin!r}")

    clean_type = (node_type or "M3").strip().upper()
    if not re.match(r"^[A-Z0-9_-]{2,16}$", clean_type):
        raise ValueError(f"Loai thiet bi khong hop le cho QR BLE Wi-Fi: {node_type!r}")

    default_ble = f"IoTPro_{raw_id}"
    uri = (
        f"secohome://ble-wifi?t={quote(clean_type, safe='')}"
        f"&id={quote(raw_id, safe='')}"
        f"&pin={clean_pin}"
    )
    custom_ble = (ble_name or "").strip()
    if custom_ble and custom_ble != default_ble:
        uri += f"&ble={quote(custom_ble, safe='')}"
    return uri


def _build_crisp_integer_qr(qr_payload: str, max_px: int) -> Image.Image:
    """Render ma QR 1-bit voi ty le nguyen (exact integer dots/module), khong resize le pixel."""
    for ec in (
        qrcode.constants.ERROR_CORRECT_M,
        qrcode.constants.ERROR_CORRECT_L,
    ):
        probe = qrcode.QRCode(version=None, error_correction=ec, box_size=1, border=0)
        probe.add_data(qr_payload)
        probe.make(fit=True)
        modules = len(probe.get_matrix())
        # Uu tien quiet zone 3 module, neu chat thi 2 module
        for quiet in (3, 2):
            box = max_px // (modules + quiet * 2)
            if box >= 3:
                qr = qrcode.QRCode(
                    version=probe.version,
                    error_correction=ec,
                    box_size=box,
                    border=quiet,
                )
                qr.add_data(qr_payload)
                qr.make(fit=False)
                return qr.make_image(fill_color="black", back_color="white").convert("1")

    # Fallback neu chuoi rat dai: box_size=2 voi quiet zone 2
    probe = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=1,
        border=0,
    )
    probe.add_data(qr_payload)
    probe.make(fit=True)
    modules = len(probe.get_matrix())
    box = max(2, max_px // (modules + 4))
    qr = qrcode.QRCode(
        version=probe.version,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=box,
        border=2,
    )
    qr.add_data(qr_payload)
    qr.make(fit=False)
    img = qr.make_image(fill_color="black", back_color="white").convert("1")
    if img.width > max_px:
        img = img.resize((max_px, max_px), Image.Resampling.NEAREST)
    return img


def render_m3_vnmap_label(
    device_id: str,
    ble_pin: str,
    *,
    node_type: str = "M3",
    mfg_date: str | None = None,
    company_name: str = "CTY CP INUT (iNut®)",
    product_line: str | None = None,
    ble_name: str | None = None,
    qr_data: str | None = None,
    logo_path: str | Path | None = None,
    width: int = 400,
    height: int = 300,
) -> Image.Image:
    """Render tem xuat xuong Gateway M3 VNMap / IoTPro BLE (mac dinh 40x30mm = 320x240 dots):
    - 100% nen trang (fill=1), vien den & chu den sac net (chong nhoe nhiet)
    - Logo iNut + ten CTY CP INUT (iNut®) + dong san pham (VNMAP GATEWAY · M3)
    - Ngay xuat xuong (NSX: DD/MM/YYYY)
    - Khung Ma thiet bi (Device ID) to dam de doc
    - Khung BLE Key 6 so tach cum XXX XXX
    - Ma QR chuan thong nhat `secohome://ble-wifi?t=<TYPE>&id=<ID>&pin=<6DIGITS>` ty le nguyen 3x3 dots/module
    - Tu dong thich ung ca kho ngang 40x30mm (320x240) va kho doc 30x40mm / 40x60mm.
    """
    _, _, w_dots, h_dots = normalize_paper_size(width, height)
    resolved_date = (mfg_date or datetime.now().strftime("%d/%m/%Y")).strip()
    clean_type = (node_type or "M3").strip().upper()
    raw_id = (device_id or "").strip()
    clean_id = raw_id[7:].strip() if raw_id.lower().startswith("iotpro_") else raw_id
    clean_pin = (ble_pin or "").strip()
    qr_payload = (
        qr_data.strip()
        if (qr_data and qr_data.strip())
        else build_ble_wifi_qr_uri(clean_id, clean_pin, node_type=clean_type, ble_name=ble_name)
    )
    pin_formatted = f"{clean_pin[:3]} {clean_pin[3:]}" if len(clean_pin) == 6 else clean_pin
    eff_product = (
        product_line.strip()
        if (product_line and product_line.strip())
        else ("VNMAP GATEWAY · M3" if clean_type == "M3" else f"SECOHOME BLE · {clean_type}")
    )
    resolved_logo = Path(logo_path) if logo_path else get_settings().logo_path

    canvas = Image.new("1", (w_dots, h_dots), 1)
    draw = ImageDraw.Draw(canvas)

    def fit_font(text: str, max_w: int, max_h: int, start_sz: int, min_sz: int = 9, *, bold: bool = True, mono: bool = False):
        for sz in range(start_sz, min_sz - 1, -1):
            f = _load_font(sz, bold=bold, mono=mono)
            bb = draw.textbbox((0, 0), text, font=f)
            if (bb[2] - bb[0]) <= max_w and (bb[3] - bb[1]) <= max_h:
                return f, bb
        f = _load_font(min_sz, bold=bold, mono=mono)
        return f, draw.textbbox((0, 0), text, font=f)

    def draw_centered(text: str, x1: int, y1: int, x2: int, y2: int, font: Any, bb: tuple[int, int, int, int]) -> None:
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        tx = x1 + max(0, (x2 - x1 - tw) // 2) - bb[0]
        ty = y1 + max(0, (y2 - y1 - th) // 2) - bb[1]
        draw.text((tx, ty), text, font=font, fill=0)

    # Outer industrial border
    draw.rounded_rectangle([2, 2, w_dots - 3, h_dots - 3], radius=6, outline=0, width=2)

    if h_dots > w_dots:
        # Portrait layout (vd: 30x40mm = 240x320 dots hoac 40x60mm = 320x480 dots)
        logo_sz = 36 if w_dots < 280 else 44
        logo_img = render_monochrome_image(
            resolved_logo,
            width=logo_sz,
            height=logo_sz,
            threshold=172,
            preserve_outline=True,
        )
        canvas.paste(logo_img, (8, 8))
        hx = 8 + logo_sz + 8
        f_co, bb_co = fit_font(company_name, w_dots - hx - 8, 18, 15 if w_dots >= 280 else 13, 10)
        draw.text((hx, 8 - bb_co[1]), company_name, font=f_co, fill=0)
        f_pr, bb_pr = fit_font(eff_product, w_dots - hx - 8, 15, 12 if w_dots >= 280 else 10, 9)
        draw.text((hx, 26 - bb_pr[1]), eff_product, font=f_pr, fill=0)
        f_dt, bb_dt = fit_font(f"NSX: {resolved_date}", w_dots - hx - 8, 14, 11 if w_dots >= 280 else 9, 8, mono=True)
        draw.text((hx, 40 - bb_dt[1]), f"NSX: {resolved_date}", font=f_dt, fill=0)

        div_y = max(8 + logo_sz + 4, 56)
        draw.line([(6, div_y), (w_dots - 7, div_y)], fill=0, width=2)

        # Device ID box
        id_y1 = div_y + 5
        id_h = 44 if h_dots < 380 else 58
        id_y2 = id_y1 + id_h
        draw.rounded_rectangle([8, id_y1, w_dots - 9, id_y2], radius=5, fill=1, outline=0, width=2)
        draw.line([(8, id_y1 + 14), (w_dots - 9, id_y1 + 14)], fill=0, width=1)
        f_lbl, bb_lbl = fit_font("MÃ THIẾT BỊ (DEVICE ID)", w_dots - 24, 12, 10, 8)
        draw_centered("MÃ THIẾT BỊ (DEVICE ID)", 8, id_y1 + 1, w_dots - 9, id_y1 + 14, f_lbl, bb_lbl)
        f_id, bb_id = fit_font(clean_id, w_dots - 24, id_h - 18, 26, 12, mono=True)
        draw_centered(clean_id, 8, id_y1 + 15, w_dots - 9, id_y2, f_id, bb_id)

        # BLE Key box
        pin_y1 = id_y2 + 5
        pin_h = 44 if h_dots < 380 else 58
        pin_y2 = pin_y1 + pin_h
        draw.rounded_rectangle([8, pin_y1, w_dots - 9, pin_y2], radius=5, fill=1, outline=0, width=2)
        draw.line([(8, pin_y1 + 14), (w_dots - 9, pin_y1 + 14)], fill=0, width=1)
        f_plbl, bb_plbl = fit_font("BLE KEY (PIN 6 SỐ)", w_dots - 24, 12, 10, 8)
        draw_centered("BLE KEY (PIN 6 SỐ)", 8, pin_y1 + 1, w_dots - 9, pin_y1 + 14, f_plbl, bb_plbl)
        f_pin, bb_pin = fit_font(pin_formatted, w_dots - 24, pin_h - 18, 28, 14, mono=True)
        draw_centered(pin_formatted, 8, pin_y1 + 15, w_dots - 9, pin_y2, f_pin, bb_pin)

        # Crisp QR in remaining vertical space
        footer_h = 26
        qr_top = pin_y2 + 6
        qr_avail_h = (h_dots - footer_h - 14) - qr_top
        qr_max = max(84, min(w_dots - 24, qr_avail_h))
        qr_img = _build_crisp_integer_qr(qr_payload, qr_max)
        qr_x = (w_dots - qr_img.width) // 2
        qr_y = qr_top + max(0, (qr_avail_h - qr_img.height) // 2)
        canvas.paste(qr_img, (qr_x, qr_y))

        f_cap, bb_cap = fit_font("Quét App SECOHOME để cài Wi-Fi BLE", w_dots - 16, 12, 10, 8)
        draw_centered(
            "Quét App SECOHOME để cài Wi-Fi BLE",
            6,
            h_dots - footer_h - 13,
            w_dots - 7,
            h_dots - footer_h - 1,
            f_cap,
            bb_cap,
        )
        draw.line([(6, h_dots - footer_h), (w_dots - 7, h_dots - footer_h)], fill=0, width=1)
        f_ft, bb_ft = fit_font("© 2026 iNut® JSC · QC PASS", w_dots - 16, 14, 10, 8)
        draw_centered("© 2026 iNut® JSC · QC PASS", 6, h_dots - footer_h + 2, w_dots - 7, h_dots - 4, f_ft, bb_ft)
        return canvas

    # Landscape 40x30mm layout (mac dinh Clabel CT221B-X420: 320x240 dots)
    # 1. Header band (y = 6..44)
    logo_sz = 34
    logo_img = render_monochrome_image(
        resolved_logo,
        width=logo_sz,
        height=logo_sz,
        threshold=172,
        preserve_outline=True,
    )
    canvas.paste(logo_img, (8, 7))

    hx = 48
    date_box_x1 = w_dots - 94
    hdr_max_w = date_box_x1 - hx - 4
    f_co, bb_co = fit_font(company_name, hdr_max_w, 16, 13, 10)
    draw.text((hx, 8 - bb_co[1]), company_name, font=f_co, fill=0)
    f_pr, bb_pr = fit_font(eff_product, hdr_max_w, 14, 11, 9)
    draw.text((hx, 26 - bb_pr[1]), eff_product, font=f_pr, fill=0)

    # NSX date badge (goc phai tren)
    draw.rounded_rectangle([date_box_x1, 7, w_dots - 8, 40], radius=4, fill=1, outline=0, width=1)
    draw.line([(date_box_x1, 20), (w_dots - 8, 20)], fill=0, width=1)
    f_nsx_lbl, bb_nsx_lbl = fit_font("NGÀY SX", (w_dots - 8) - date_box_x1 - 6, 11, 9, 8)
    draw_centered("NGÀY SX", date_box_x1, 7, w_dots - 8, 20, f_nsx_lbl, bb_nsx_lbl)
    f_nsx_val, bb_nsx_val = fit_font(resolved_date, (w_dots - 8) - date_box_x1 - 6, 16, 11, 9, mono=True)
    draw_centered(resolved_date, date_box_x1, 21, w_dots - 8, 40, f_nsx_val, bb_nsx_val)

    draw.line([(6, 44), (w_dots - 7, 44)], fill=0, width=2)

    # 2. Body: Left column (x = 8..182) + Right QR column (x = 188..312)
    left_x1, left_x2 = 8, 182
    left_w = left_x2 - left_x1

    # Card A: MA THIET BI (y = 49..110)
    draw.rounded_rectangle([left_x1, 49, left_x2, 110], radius=5, fill=1, outline=0, width=2)
    draw.line([(left_x1, 65), (left_x2, 65)], fill=0, width=1)
    f_id_lbl, bb_id_lbl = fit_font("MÃ THIẾT BỊ (DEVICE ID)", left_w - 8, 12, 10, 8)
    draw_centered("MÃ THIẾT BỊ (DEVICE ID)", left_x1, 50, left_x2, 65, f_id_lbl, bb_id_lbl)
    f_id_val, bb_id_val = fit_font(clean_id, left_w - 10, 36, 22, 12, mono=True)
    draw_centered(clean_id, left_x1, 66, left_x2, 110, f_id_val, bb_id_val)

    # Card B: BLE KEY 6 SO (y = 115..176)
    draw.rounded_rectangle([left_x1, 115, left_x2, 176], radius=5, fill=1, outline=0, width=2)
    draw.line([(left_x1, 131), (left_x2, 131)], fill=0, width=1)
    f_pin_lbl, bb_pin_lbl = fit_font("BLE KEY (PIN 6 SỐ)", left_w - 8, 12, 10, 8)
    draw_centered("BLE KEY (PIN 6 SỐ)", left_x1, 116, left_x2, 131, f_pin_lbl, bb_pin_lbl)
    f_pin_val, bb_pin_val = fit_font(pin_formatted, left_w - 10, 38, 25, 14, mono=True)
    draw_centered(pin_formatted, left_x1, 132, left_x2, 176, f_pin_val, bb_pin_val)

    # Card C: Huong dan quet App SecoHome (y = 181..211)
    draw.rounded_rectangle([left_x1, 181, left_x2, 211], radius=4, fill=1, outline=0, width=1)
    f_h1, bb_h1 = fit_font("App SECOHOME → Quét QR", left_w - 8, 13, 10, 8)
    draw_centered("App SECOHOME → Quét QR", left_x1, 182, left_x2, 196, f_h1, bb_h1)
    ble_caption = (ble_name.strip() if (ble_name and ble_name.strip()) else f"BLE: IoTPro_{clean_id}")
    f_h2, bb_h2 = fit_font(ble_caption, left_w - 8, 12, 9, 7, bold=False, mono=True)
    draw_centered(ble_caption, left_x1, 196, left_x2, 210, f_h2, bb_h2)

    # Right column: Exact integer-scaled QR (max 124x124 dots)
    qr_col_x1 = left_x2 + 6
    qr_col_x2 = w_dots - 8
    qr_col_w = qr_col_x2 - qr_col_x1
    qr_img = _build_crisp_integer_qr(qr_payload, min(qr_col_w, 126))
    qr_x = qr_col_x1 + max(0, (qr_col_w - qr_img.width) // 2)
    qr_y = 49 + max(0, (126 - qr_img.height) // 2)
    canvas.paste(qr_img, (qr_x, qr_y))

    # Caption duoi ma QR (y = 178..211)
    cap_top = max(qr_y + qr_img.height + 2, 178)
    f_qc1, bb_qc1 = fit_font("QUÉT CÀI WI-FI", qr_col_w, 13, 10, 8)
    draw_centered("QUÉT CÀI WI-FI", qr_col_x1, cap_top, qr_col_x2, cap_top + 14, f_qc1, bb_qc1)
    f_qc2, bb_qc2 = fit_font("SECOHOME BLE", qr_col_w, 12, 9, 8, mono=True)
    draw_centered("SECOHOME BLE", qr_col_x1, cap_top + 15, qr_col_x2, 211, f_qc2, bb_qc2)

    # 3. Footer (y = 215..235)
    draw.line([(6, 215), (w_dots - 7, 215)], fill=0, width=1)
    f_ft, bb_ft = fit_font("© 2026 iNut® JSC · MST 4401053694 · inut.vn", w_dots - 84, 14, 10, 8)
    draw.text((10, 220 - bb_ft[1] + 2), "© 2026 iNut® JSC · MST 4401053694", font=f_ft, fill=0)

    qc_x1, qc_y1, qc_x2, qc_y2 = w_dots - 68, 218, w_dots - 8, 234
    draw.rounded_rectangle([qc_x1, qc_y1, qc_x2, qc_y2], radius=3, fill=1, outline=0, width=1)
    f_qc, bb_qc = fit_font("QC PASS", qc_x2 - qc_x1 - 6, 12, 9, 8, mono=True)
    draw_centered("QC PASS", qc_x1, qc_y1, qc_x2, qc_y2, f_qc, bb_qc)

    return canvas


def print_m3_vnmap_label(
    device_id: str,
    ble_pin: str,
    *,
    node_type: str = "M3",
    mfg_date: str | None = None,
    company_name: str = "CTY CP INUT (iNut®)",
    product_line: str | None = None,
    ble_name: str | None = None,
    qr_data: str | None = None,
    logo_path: str | Path | None = None,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem xuat xuong Gateway M3 VNMap / IoTPro BLE (40x30mm mac dinh) qua Clabel CT221B."""
    resolved_date = (mfg_date or datetime.now().strftime("%d/%m/%Y")).strip()
    clean_type = (node_type or "M3").strip().upper()
    raw_id = (device_id or "").strip()
    clean_id = raw_id[7:].strip() if raw_id.lower().startswith("iotpro_") else raw_id
    clean_pin = (ble_pin or "").strip()
    qr_uri = (
        qr_data.strip()
        if (qr_data and qr_data.strip())
        else build_ble_wifi_qr_uri(clean_id, clean_pin, node_type=clean_type, ble_name=ble_name)
    )
    img = render_m3_vnmap_label(
        device_id=clean_id,
        ble_pin=clean_pin,
        node_type=clean_type,
        mfg_date=resolved_date,
        company_name=company_name,
        product_line=product_line,
        ble_name=ble_name,
        qr_data=qr_uri,
        logo_path=logo_path,
        width=width,
        height=height,
    )
    if save_preview_path:
        img.save(save_preview_path)

    tspl_bytes = build_label_tspl(
        img,
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
    )

    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    preview_b64 = base64.b64encode(png_buf.getvalue()).decode("ascii")

    w_mm, h_mm, w_dots, h_dots = normalize_paper_size(width, height)
    result: dict[str, Any] = {
        "template": "m3_vnmap",
        "device_id": clean_id,
        "node_type": clean_type,
        "ble_name": (ble_name.strip() if (ble_name and ble_name.strip()) else f"IoTPro_{clean_id}"),
        "ble_pin": clean_pin,
        "qr_data": qr_uri,
        "mfg_date": resolved_date,
        "company_name": company_name,
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": preview_b64,
        "is_printed": False,
    }

    if print_remote:
        gw = ClabelBLEGateway(host=gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=mac)
        result.update(send_res)
        result["is_printed"] = True
        try:
            from contextlib import closing
            from .db import get_session, init_db

            init_db()
            with closing(next(get_session())) as db:
                record_clabel_device_print(
                    db,
                    clean_id,
                    mfg_date=resolved_date,
                    model_name=product_line or f"VNMAP GATEWAY · {clean_type}",
                    wifi_pass="",
                )
        except Exception:
            pass

    return result


def build_label_tspl(
    image: Image.Image,
    *,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    gap_mm: int | None = None,
    media_type: Literal["gap", "continuous", "mark"] = "gap",
    threshold: int = 150,
) -> bytes:
    """Dong goi 1 anh PIL thanh goi lenh TSPL hoan chinh de gui toi CT221B.

    Neu anh preview o dang doc (vd: 240x320 dots cho tem 30x40mm) trong khi cuon giay la 40x30mm
    (320x240 dots), tu dong xoay 90 do lossless (Image.Transpose.ROTATE_90) de khop chinh xac 1 to giay.
    """
    s = get_settings()
    builder = ClabelTSPLBuilder(
        width=width,
        height=height,
        gap_mm=gap_mm if gap_mm is not None else s.clabel_default_gap_mm,
        media_type=media_type,
        density=density if density is not None else s.clabel_default_density,
        speed=speed if speed is not None else s.clabel_default_speed,
    )
    if (
        image.size == (builder.height_dots, builder.width_dots)
        and builder.width_dots != builder.height_dots
    ):
        image = image.transpose(Image.Transpose.ROTATE_90)
    builder.bitmap(0, 0, image, mode=1, threshold=threshold)
    return builder.build(sets=1, copies=copies)


def _allowed_ble_hosts() -> set[str]:
    settings = get_settings()
    hosts = set()
    if settings.ble_gateway_host and settings.ble_gateway_host.strip():
        hosts.add(settings.ble_gateway_host.strip().lower())
    extra = getattr(settings, "allowed_ssh_hosts", "") or ""
    for item in extra.split(","):
        if item.strip():
            hosts.add(item.strip().lower())
    return hosts


def _allowed_inut_dev_hosts() -> set[str]:
    settings = get_settings()
    hosts = {"inut-dev", "192.168.1.10", "192.168.1.111"}
    for candidate in (
        getattr(settings, "agent_default_ip", ""),
        getattr(settings, "ecus_ssh_host", ""),
    ):
        if candidate and candidate.strip():
            hosts.add(candidate.strip().lower())
    extra = getattr(settings, "allowed_ssh_hosts", "") or ""
    for item in extra.split(","):
        if item.strip():
            hosts.add(item.strip().lower())
    return hosts


@dataclass
class ClabelBLEGateway:
    """Client dieu khien BLE Gateway (`root@77.88.207.23`) de quet va in sang Clabel CT221B."""

    host: str = field(default_factory=lambda: get_settings().ble_gateway_host)
    user: str = field(default_factory=lambda: get_settings().ble_gateway_user)
    port: int = field(default_factory=lambda: get_settings().ble_gateway_port)
    ssh_key_path: str = field(default_factory=lambda: get_settings().ble_gateway_ssh_key_path)
    timeout: int = field(default_factory=lambda: get_settings().ble_gateway_timeout)

    def __post_init__(self) -> None:
        from .security_utils import validate_allowed_host

        self.host = validate_allowed_host(self.host, _allowed_ble_hosts())

    def _ssh_base_args(self) -> list[str]:
        args = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"ConnectTimeout={min(15, self.timeout)}",
            "-p", str(self.port),
        ]
        if self.ssh_key_path and os.path.exists(self.ssh_key_path):
            args.extend(["-i", self.ssh_key_path])
        args.append(f"{self.user}@{self.host}")
        return args

    def run_remote(self, command: str, *, input_bytes: bytes | None = None, timeout: int | None = None) -> subprocess.CompletedProcess:
        cmd = self._ssh_base_args() + [command]
        return subprocess.run(
            cmd,
            input=input_bytes,
            capture_output=True,
            timeout=timeout or self.timeout,
            check=False,
        )

    def scan_printers(self, *, scan_seconds: int = 5) -> list[dict[str, str]]:
        """Quet cac thiet bi BLE tren gateway 77.88.207.23 va tra ve danh sach."""
        remote_cmd = (
            f"bluetoothctl --timeout {int(scan_seconds)} scan on >/dev/null 2>&1; "
            "bluetoothctl devices"
        )
        res = self.run_remote(remote_cmd, timeout=scan_seconds + 15)
        out = res.stdout.decode("utf-8", errors="replace")
        devices: list[dict[str, str]] = []
        for line in out.splitlines():
            m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
            if m:
                mac, name = m.group(1).upper(), m.group(2).strip()
                devices.append({
                    "mac": mac,
                    "name": name,
                    "is_clabel": "CT" in name.upper() or "CLABEL" in name.upper(),
                })
        return devices

    def resolve_printer_mac(
        self,
        printer_name: str | None = None,
        printer_mac: str | None = None,
    ) -> str:
        """Tim dia chi MAC cua may in Clabel (mac dinh CT221B-X420 -> 03:22:32:84:D6:7F)."""
        s = get_settings()
        if printer_mac and re.match(r"^[0-9A-Fa-f:]{17}$", printer_mac.strip()):
            return printer_mac.strip().upper()
        target_name = (printer_name or s.clabel_printer_name or "CT221B-X420").strip()
        for dev in self.scan_printers(scan_seconds=4):
            if dev["name"].upper() == target_name.upper() or target_name.upper() in dev["name"].upper():
                return dev["mac"]
        return (s.clabel_printer_mac or "03:22:32:84:D6:7F").upper()

    def get_gateway_status(self) -> dict[str, Any]:
        """Kiem tra trang thai bluetooth.service, ble-remote.service va may in tren gateway."""
        s = get_settings()
        remote_py = f"""python3 -c '
import json, subprocess
def run(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return r.stdout.strip()
bt_active = run("systemctl is-active bluetooth.service")
ble_remote_active = run("systemctl is-active ble-remote.service")
devs = run("bluetoothctl devices")
info = run("bluetoothctl info {shlex.quote(s.clabel_printer_mac)}")
print(json.dumps({{
    "hostname": run("hostname"),
    "bluetooth_service": bt_active,
    "ble_remote_service": ble_remote_active,
    "devices_raw": devs,
    "printer_info_raw": info,
}}))
'"""
        res = self.run_remote(remote_py, timeout=15)
        if res.returncode != 0:
            raise RuntimeError(f"Khong the ket noi BLE Gateway {self.host}: {res.stderr.decode('utf-8', errors='replace')}")
        import json
        data = json.loads(res.stdout.decode("utf-8"))
        data["gateway_host"] = self.host
        data["printer_name"] = s.clabel_printer_name
        data["printer_mac"] = s.clabel_printer_mac
        data["printer_visible"] = s.clabel_printer_mac.upper() in data.get("devices_raw", "").upper()
        return data

    def send_tspl(
        self,
        payload: bytes,
        *,
        mac: str | None = None,
        chunk_size: int = DEFAULT_BLE_CHUNK_SIZE,
        mtu: int = 512,
        retries: int = 2,
    ) -> dict[str, Any]:
        """Gui goi lenh TSPL qua BLE GATT toi may in Clabel CT221B tren gateway 77.88.207.23."""
        target_mac = (mac or get_settings().clabel_printer_mac or "03:22:32:84:D6:7F").strip().upper()
        if not re.match(r"^[0-9A-F:]{17}$", target_mac):
            raise ValueError(f"Dia chi MAC khong hop le: {target_mac}")

        remote_script = f"""python3 -c '
import os, re, select, subprocess, sys, time, json

mac = "{target_mac}"
chunk_size = {int(chunk_size)}
req_mtu = {int(mtu)}
max_retries = {int(retries)}
data = sys.stdin.buffer.read()

def attempt_print(scan_first=False):
    subprocess.run(["bluetoothctl", "disconnect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if scan_first:
        subprocess.run(["hciconfig", "hci0", "reset"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
        subprocess.run(["bluetoothctl", "disconnect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["bluetoothctl", "disconnect", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["bluetoothctl", "--timeout", "4", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = subprocess.Popen(
        ["gatttool", "-b", mac, "-I"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    os.set_blocking(p.stdout.fileno(), False)

    def read_until(pattern, timeout=5.0):
        buf = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            r, _, _ = select.select([p.stdout], [], [], 0.05)
            if r:
                chunk = p.stdout.read(4096)
                if chunk:
                    buf += chunk.decode("utf-8", errors="ignore")
                    if re.search(pattern, buf):
                        return True, buf
                    if "connect error" in buf.lower() or "connection refused" in buf.lower():
                        return False, buf
        return False, buf

    def send_cmd(cmd, expect, timeout=5.0):
        p.stdin.write((cmd + "\\n").encode("ascii"))
        p.stdin.flush()
        return read_until(expect, timeout)

    try:
        ok, out = send_cmd("connect", r"Connection successful", timeout=8.0)
        if not ok:
            return False, {{"error": "connect_failed", "log": out}}

        ok_mtu, out_mtu = send_cmd(f"mtu {{req_mtu}}", r"MTU was exchanged successfully: \\d+", timeout=3.0)
        m_mtu = re.search(r"MTU was exchanged successfully: (\\d+)", out_mtu)
        negotiated_mtu = int(m_mtu.group(1)) if m_mtu else 23

        send_cmd("char-write-req 0x000f 0100", r"Characteristic value was written successfully", timeout=2.0)

        chunks = [data[i:i+chunk_size] for i in range(0, len(data), chunk_size)]
        t0 = time.time()
        for idx, ch in enumerate(chunks):
            ok_w, out_w = send_cmd(
                f"char-write-req 0x0011 {{ch.hex()}}",
                r"Characteristic value was written successfully",
                timeout=5.0,
            )
            if not ok_w:
                return False, {{"error": f"write_chunk_{{idx}}_failed", "log": out_w}}
        elapsed = round(time.time() - t0, 3)

        _, tail_out = read_until(r"__WAIT_FLUSH__", timeout=1.2)
        send_cmd("disconnect", r".*", timeout=1.0)
        return True, {{
            "ok": True,
            "mac": mac,
            "bytes_sent": len(data),
            "chunks_sent": len(chunks),
            "chunk_size": chunk_size,
            "negotiated_mtu": negotiated_mtu,
            "elapsed_sec": elapsed,
        }}
    finally:
        try:
            p.stdin.write(b"exit\\n")
            p.stdin.flush()
        except Exception:
            pass
        p.terminate()
        subprocess.Popen(["bluetoothctl", "connect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
last_err = None
for attempt in range(max_retries + 1):
    ok, info = attempt_print(scan_first=(attempt > 0))
    if ok:
        info["attempt"] = attempt + 1
        print(json.dumps(info))
        sys.exit(0)
    last_err = info
    time.sleep(1.0)

print(json.dumps({{"ok": False, "mac": mac, "detail": last_err}}))
sys.exit(1)
'"""
        res = self.run_remote(remote_script, input_bytes=payload, timeout=max(30, self.timeout))
        stdout_text = res.stdout.decode("utf-8", errors="replace").strip()
        stderr_text = res.stderr.decode("utf-8", errors="replace").strip()
        import json
        for line in reversed(stdout_text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                parsed = json.loads(line)
                if not parsed.get("ok"):
                    raise RuntimeError(f"In BLE that bai tren {target_mac}: {parsed}")
                parsed["gateway_host"] = self.host
                return parsed
        raise RuntimeError(
            f"Loi khi gui lenh in BLE qua {self.host} (exit={res.returncode}): stdout={stdout_text} stderr={stderr_text}"
        )

    def send_tspl_batch(
        self,
        payloads: Sequence[bytes],
        *,
        labels: Sequence[str] | None = None,
        mac: str | None = None,
        chunk_size: int = DEFAULT_BLE_CHUNK_SIZE,
        mtu: int = 512,
        inter_label_pause: float = 1.6,
    ) -> dict[str, Any]:
        """In hang loat nhieu tem TSPL trong CUNG 1 phien BLE GATT (tranh connect/disconnect lap lai)."""
        if not payloads:
            return {"ok": True, "printed_count": 0, "items": []}
        target_mac = (mac or get_settings().clabel_printer_mac or "03:22:32:84:D6:7F").strip().upper()
        if not re.match(r"^[0-9A-F:]{17}$", target_mac):
            raise ValueError(f"Dia chi MAC khong hop le: {target_mac}")

        import json
        batch_spec = json.dumps([
            {
                "label": (labels[i] if labels and i < len(labels) else f"item_{i+1}"),
                "b64": base64.b64encode(p).decode("ascii"),
            }
            for i, p in enumerate(payloads)
        ]).encode("utf-8")

        remote_script = f"""python3 -c '
import base64, json, os, re, select, subprocess, sys, time

mac = "{target_mac}"
chunk_size = {int(chunk_size)}
req_mtu = {int(mtu)}
pause_sec = {float(inter_label_pause)}
items = json.loads(sys.stdin.buffer.read().decode("utf-8"))

def open_gatt(scan_first=False):
    subprocess.run(["bluetoothctl", "disconnect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if scan_first:
        subprocess.run(["hciconfig", "hci0", "reset"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
        subprocess.run(["bluetoothctl", "disconnect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["bluetoothctl", "disconnect", mac], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["bluetoothctl", "--timeout", "4", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p = subprocess.Popen(
        ["gatttool", "-b", mac, "-I"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    os.set_blocking(p.stdout.fileno(), False)

    def read_until(pattern, timeout=5.0):
        buf = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            r, _, _ = select.select([p.stdout], [], [], 0.04)
            if r:
                chunk = p.stdout.read(4096)
                if chunk:
                    buf += chunk.decode("utf-8", errors="ignore")
                    if re.search(pattern, buf):
                        return True, buf
                    if "connect error" in buf.lower() or "connection refused" in buf.lower() or "disconnected" in buf.lower():
                        return False, buf
        return False, buf

    def send_cmd(cmd, expect, timeout=5.0):
        p.stdin.write((cmd + "\\n").encode("ascii"))
        p.stdin.flush()
        return read_until(expect, timeout)

    ok, out = send_cmd("connect", r"Connection successful", timeout=8.0)
    if not ok:
        try:
            p.terminate()
        except Exception:
            pass
        return None, None, None, out

    ok_mtu, out_mtu = send_cmd(f"mtu {{req_mtu}}", r"MTU was exchanged successfully: \\d+", timeout=3.0)
    m_mtu = re.search(r"MTU was exchanged successfully: (\\d+)", out_mtu)
    neg_mtu = int(m_mtu.group(1)) if m_mtu else 23
    send_cmd("char-write-req 0x000f 0100", r"Characteristic value was written successfully", timeout=2.0)
    return p, send_cmd, read_until, neg_mtu

p, send_cmd, read_until, neg_mtu = None, None, None, 240
results = []
t_start = time.time()

try:
    for idx, it in enumerate(items):
        raw = base64.b64decode(it["b64"])
        chunks = [raw[i:i+chunk_size] for i in range(0, len(raw), chunk_size)]
        sent_ok = False
        last_err = ""
        for attempt in range(3):
            if p is None:
                p, send_cmd, read_until, neg_mtu = open_gatt(scan_first=(attempt > 0))
                if p is None:
                    last_err = str(neg_mtu)
                    time.sleep(1.0)
                    continue
            t0 = time.time()
            chunk_err = False
            for c_idx, ch in enumerate(chunks):
                ok_w, out_w = send_cmd(
                    f"char-write-req 0x0011 {{ch.hex()}}",
                    r"Characteristic value was written successfully",
                    timeout=5.0,
                )
                if not ok_w:
                    chunk_err = True
                    last_err = f"chunk_{{c_idx}}: {{out_w}}"
                    try:
                        p.terminate()
                    except Exception:
                        pass
                    p = None
                    break
            if not chunk_err:
                el = round(time.time() - t0, 3)
                results.append({{
                    "index": idx + 1,
                    "label": it["label"],
                    "bytes_sent": len(raw),
                    "chunks_sent": len(chunks),
                    "elapsed_sec": el,
                }})
                sent_ok = True
                if idx + 1 < len(items):
                    read_until(r"__WAIT_INTER_LABEL__", timeout=pause_sec)
                else:
                    read_until(r"__WAIT_FLUSH__", timeout=1.2)
                break
            time.sleep(1.0)
        if not sent_ok:
            print(json.dumps({{"ok": False, "mac": mac, "failed_at": it["label"], "error": last_err, "completed": results}}))
            sys.exit(1)
finally:
    if p is not None:
        try:
            send_cmd("disconnect", r".*", timeout=1.0)
            p.stdin.write(b"exit\\n")
            p.stdin.flush()
        except Exception:
            pass
        p.terminate()
    subprocess.Popen(["bluetoothctl", "connect", "C0:97:0C:E0:D9:79"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(json.dumps({{
    "ok": True,
    "mac": mac,
    "printed_count": len(results),
    "negotiated_mtu": neg_mtu,
    "total_elapsed_sec": round(time.time() - t_start, 3),
    "items": results,
}}))
'"""
        total_timeout = max(60, int(len(payloads) * 15) + 30)
        res = self.run_remote(remote_script, input_bytes=batch_spec, timeout=total_timeout)
        stdout_text = res.stdout.decode("utf-8", errors="replace").strip()
        stderr_text = res.stderr.decode("utf-8", errors="replace").strip()
        for line in reversed(stdout_text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                parsed = json.loads(line)
                if not parsed.get("ok"):
                    raise RuntimeError(f"In batch BLE that bai tren {target_mac}: {parsed}")
                parsed["gateway_host"] = self.host
                return parsed
        raise RuntimeError(
            f"Loi khi gui batch BLE qua {self.host} (exit={res.returncode}): stdout={stdout_text} stderr={stderr_text}"
        )


def print_inut_label(
    *,
    title: str = "iNut JSC",
    subtitle: str = "IoT & Edge Computing",
    lines: Sequence[str] | None = None,
    badge: str = "INUT-BLE GATEWAY READY",
    footer_title: str = "Đắk Lắk - TP.HCM",
    footer_lines: Sequence[str] | None = None,
    qr_data: str | None = "https://inut.vn",
    barcode_data: str | None = None,
    logo_path: str | Path | None = None,
    show_logo: bool = True,
    border: bool = True,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem nhan Clabel CT221B qua BLE Gateway 77.88.207.23."""
    img = render_inut_label(
        title=title,
        subtitle=subtitle,
        lines=lines,
        badge=badge,
        footer_title=footer_title,
        footer_lines=footer_lines,
        qr_data=qr_data,
        barcode_data=barcode_data,
        logo_path=logo_path,
        show_logo=show_logo,
        border=border,
        width=width,
        height=height,
    )
    if save_preview_path:
        img.save(save_preview_path)

    tspl_bytes = build_label_tspl(
        img,
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
    )

    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    preview_b64 = base64.b64encode(png_buf.getvalue()).decode("ascii")

    w_mm, h_mm, w_dots, h_dots = normalize_paper_size(width, height)
    result: dict[str, Any] = {
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": preview_b64,
        "is_printed": False,
    }

    if print_remote:
        gw = ClabelBLEGateway(host=gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=mac)
        result.update(send_res)
        result["is_printed"] = True

    return result


def print_sanxuat_v1_1_label(
    device_id: str = "inut_200_177",
    *,
    mfg_date: str | None = None,
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip",
    product_line: str = "Rockchip · Xuất xưởng v1.1 ©",
    wifi_pass: str = "inut12345",
    serial_number: str | None = None,
    qr_data: str | None = None,
    qr_logo: bool = True,
    logo_path: str | Path | None = None,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem 'Mau Xuat Xuong v1.1 Rockchip' (400x300) qua BLE Gateway 77.88.207.23."""
    resolved_date = mfg_date or datetime.now().strftime("%d/%m/%Y")
    clean_id = (device_id or serial_number or "inut_200_177").strip()
    img = render_sanxuat_v1_1_label(
        device_id=clean_id,
        mfg_date=resolved_date,
        model_name=model_name,
        product_line=product_line,
        wifi_pass=wifi_pass,
        serial_number=serial_number,
        qr_data=qr_data,
        qr_logo=qr_logo,
        logo_path=logo_path,
        width=width,
        height=height,
    )
    if save_preview_path:
        img.save(save_preview_path)

    tspl_bytes = build_label_tspl(
        img,
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
    )

    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    preview_b64 = base64.b64encode(png_buf.getvalue()).decode("ascii")

    w_mm, h_mm, w_dots, h_dots = normalize_paper_size(width, height)
    result: dict[str, Any] = {
        "template": "sanxuat_v1.1",
        "device_id": clean_id,
        "serial_number": clean_id,
        "wifi_pass": wifi_pass,
        "mfg_date": resolved_date,
        "model_name": model_name,
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": preview_b64,
        "is_printed": False,
    }

    if print_remote:
        gw = ClabelBLEGateway(host=gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=mac)
        result.update(send_res)
        result["is_printed"] = True
        try:
            from contextlib import closing
            from .db import get_session, init_db

            init_db()
            with closing(next(get_session())) as db:
                record_clabel_device_print(
                    db,
                    clean_id,
                    mfg_date=resolved_date,
                    model_name=model_name,
                    wifi_pass=wifi_pass,
                )
        except Exception:
            pass

    return result

def print_usb_hub_label(
    line1: str = "USB HUB 0 =>",
    line2: str = "USB HUB 1 =>",
    *,
    sub1: str | None = None,
    sub2: str | None = None,
    header: str | None = None,
    align: Literal["center", "left"] = "center",
    border: bool = True,
    safe_height_mm: float | None = None,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem 'USB HUB 0 => / USB HUB 1 =>' qua BLE Gateway 77.88.207.23."""
    img = render_usb_hub_label(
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
    if save_preview_path:
        img.save(save_preview_path)

    tspl_bytes = build_label_tspl(
        img,
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
    )

    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    preview_b64 = base64.b64encode(png_buf.getvalue()).decode("ascii")

    w_mm, h_mm, w_dots, h_dots = normalize_paper_size(width, height)
    result: dict[str, Any] = {
        "template": "usb_hub",
        "line1": line1,
        "line2": line2,
        "align": align,
        "safe_height_mm": safe_height_mm,
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": preview_b64,
        "is_printed": False,
    }

    if print_remote:
        gw = ClabelBLEGateway(host=gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=mac)
        result.update(send_res)
        result["is_printed"] = True

    return result


def _finalize_postprod_print(
    img: Image.Image,
    *,
    template: str,
    meta: dict[str, Any],
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    if save_preview_path:
        img.save(save_preview_path)
    tspl_bytes = build_label_tspl(
        img,
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
    )
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    w_mm, h_mm, w_dots, h_dots = normalize_paper_size(width, height)
    result: dict[str, Any] = {
        "template": template,
        **meta,
        "width_mm": w_mm,
        "height_mm": h_mm,
        "width_dots": w_dots,
        "height_dots": h_dots,
        "preview_size": list(img.size),
        "tspl_bytes_len": len(tspl_bytes),
        "preview_png_base64": base64.b64encode(png_buf.getvalue()).decode("ascii"),
        "is_printed": False,
    }
    if print_remote:
        gw = ClabelBLEGateway(host=gateway_host or get_settings().ble_gateway_host)
        send_res = gw.send_tspl(tspl_bytes, mac=mac)
        result.update(send_res)
        result["is_printed"] = True
    return result


def print_hub7_map_label(
    hub_index: int | str = 1,
    *,
    device_id: str = "",
    site_label: str = "",
    baud_label: str = "9600 8N1",
    ports: dict[str, str] | None = None,
    usb_bus_hint: str | None = None,
    orientation: Literal["portrait", "landscape"] = "portrait",
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem so do mat bac USB Hub 7 cong (5+2 cong) qua BLE Gateway 77.88.207.23."""
    norm_ports = _normalize_hub7_ports(ports)
    img = render_hub7_map_label(
        hub_index=hub_index,
        device_id=device_id,
        site_label=site_label,
        baud_label=baud_label,
        ports=norm_ports,
        usb_bus_hint=usb_bus_hint,
        orientation=orientation,
        width=width,
        height=height,
    )
    return _finalize_postprod_print(
        img,
        template="hub7_map",
        meta={
            "hub_index": str(hub_index),
            "device_id": device_id,
            "site_label": site_label,
            "baud_label": baud_label,
            "ports": norm_ports,
            "orientation": orientation,
        },
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
        mac=mac,
        gateway_host=gateway_host,
        print_remote=print_remote,
        save_preview_path=save_preview_path,
    )


def print_relay4ch_label(
    *,
    device_id: str = "",
    site_label: str = "",
    hub_port: str = "HUB 0.3",
    slave_id: int | str = 1,
    baud_label: str = "9600 8N1",
    voltage: str = "12V",
    channels: Sequence[str] | None = None,
    button_locked: bool = True,
    lock_note: str = "Điều khiển qua App / Web",
    orientation: Literal["portrait", "landscape"] = "portrait",
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem hop Relay 4 kenh RS485 (Portrait 30x40mm) qua BLE Gateway 77.88.207.23."""
    ch_list = list(channels) if channels else [f"Kênh {i}" for i in range(1, 5)]
    img = render_relay4ch_label(
        device_id=device_id,
        site_label=site_label,
        hub_port=hub_port,
        slave_id=slave_id,
        baud_label=baud_label,
        voltage=voltage,
        channels=ch_list,
        button_locked=button_locked,
        lock_note=lock_note,
        orientation=orientation,
        width=width,
        height=height,
    )
    return _finalize_postprod_print(
        img,
        template="relay4ch",
        meta={
            "device_id": device_id,
            "site_label": site_label,
            "hub_port": hub_port,
            "slave_id": slave_id,
            "channels": ch_list[:4],
            "button_locked": button_locked,
            "orientation": orientation,
        },
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
        mac=mac,
        gateway_host=gateway_host,
        print_remote=print_remote,
        save_preview_path=save_preview_path,
    )


def print_router_wifi_label(
    *,
    device_id: str = "",
    site_label: str = "",
    router_model: str = "Kasda KW5515",
    ssid: str = "iNut-WiFi",
    wifi_pass: str = "inut12345",
    router_ip: str = "192.168.30.1",
    wan_note: str = "Mạng nhà (Internet)",
    lan_target: str = "HUB 0.4.2 (LAN0)",
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem Router Wi-Fi (40x30mm ngang) qua BLE Gateway 77.88.207.23."""
    img = render_router_wifi_label(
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
    return _finalize_postprod_print(
        img,
        template="router_wifi",
        meta={
            "device_id": device_id,
            "site_label": site_label,
            "router_model": router_model,
            "ssid": ssid,
            "router_ip": router_ip,
            "lan_target": lan_target,
        },
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
        mac=mac,
        gateway_host=gateway_host,
        print_remote=print_remote,
        save_preview_path=save_preview_path,
    )


def print_rs485_stick_label(
    *,
    port_code: str = "H1.1",
    short_name: str = "CB T1.1",
    hub_port_full: str = "HUB 1 · Cổng .1",
    detail_line: str = "CB Nhiệt Ẩm T1.1 · 9600 8N1",
    device_id: str = "",
    site_label: str = "",
    spine_mm: float = 12.0,
    width: int = 400,
    height: int = 300,
    copies: int = 1,
    density: int | None = None,
    speed: int | None = None,
    mac: str | None = None,
    gateway_host: str | None = None,
    print_remote: bool = True,
    save_preview_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render va in tem Wrap-L (12mm canh hong + 18mm om than) cho cuc USB-RS485 CH340."""
    img = render_rs485_stick_label(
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
    return _finalize_postprod_print(
        img,
        template="rs485_stick",
        meta={
            "port_code": port_code,
            "short_name": short_name,
            "hub_port_full": hub_port_full,
            "detail_line": detail_line,
            "device_id": device_id,
            "site_label": site_label,
            "spine_mm": spine_mm,
        },
        width=width,
        height=height,
        copies=copies,
        density=density,
        speed=speed,
        mac=mac,
        gateway_host=gateway_host,
        print_remote=print_remote,
        save_preview_path=save_preview_path,
    )


def parse_device_id_list(raw: str | Sequence[str]) -> list[str]:
    """Chuan hoa danh sach ma thiet bi (phan cach bang dau phay, xuong dong hoac khoang trang)."""
    if isinstance(raw, str):
        tokens = re.split(r"[,;\n\r\t ]+", raw)
    else:
        tokens = []
        for item in raw:
            tokens.extend(re.split(r"[,;\n\r\t ]+", str(item)))
    seen: set[str] = set()
    out: list[str] = []
    for tk in tokens:
        clean = tk.strip()
        if clean and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def record_clabel_device_print(
    db: Any,
    device_id: str,
    *,
    mfg_date: str | None = None,
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip",
    wifi_pass: str = "inut12345",
    batch_code: str = "",
    is_printed: bool = True,
) -> Any:
    """Ghi nhan hoac cap nhat trang thai da in tem le Clabel (400x300) cho 1 ma thiet bi trong CSDL."""
    from sqlalchemy import select
    from .db import SanxuatDeviceLabel

    clean_id = device_id.strip()
    resolved_date = mfg_date or datetime.now().strftime("%d/%m/%Y")
    now_utc = datetime.now(timezone.utc)
    row = db.scalar(select(SanxuatDeviceLabel).where(SanxuatDeviceLabel.device_id == clean_id))
    if row:
        if not row.mfg_date:
            row.mfg_date = resolved_date
        row.model_name = model_name
        if is_printed:
            row.is_clabel_printed = True
            row.clabel_print_count = int(row.clabel_print_count or 0) + 1
            row.clabel_printed_at = now_utc
        if batch_code:
            row.last_batch_code = batch_code
    else:
        row = SanxuatDeviceLabel(
            device_id=clean_id,
            model_name=model_name,
            wifi_pass=wifi_pass,
            mfg_date=resolved_date,
            is_clabel_printed=bool(is_printed),
            clabel_print_count=1 if is_printed else 0,
            clabel_printed_at=now_utc if is_printed else None,
            last_batch_code=batch_code,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return row


def generate_sanxuat_batch_70x100_pdf(
    items: Sequence[dict[str, Any]],
    *,
    batch_code: str,
    printed_at_str: str | None = None,
    title: str = "QUÁ TRÌNH SẢN XUẤT INUT DATA LOGGER V1.1",
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip",
    wifi_pass: str = "inut12345",
    apply_golden_ratio: bool = False,
) -> bytes:
    """Tao file PDF Bang In Tong Hop Lo San Xuat 70x100 (7cm x 10cm) in tron ven tren may in nhiet TP732H @ inut-dev.
    - Co Logo iNut + icon ® & ©, thong tin Cong ty INUT JSC, MAKE IN VIETNAM
    - Co Ngay gio in to phieu batch (DD/MM/YYYY HH:MM:SS)
    - Liet ke toan bo thiet bi inut tung dong kem Ngay san xuat (NSX) va trang thai tem Clabel
    - Co Ma QR chua danh sach cac ma inut cach nhau bang dau phay (vd: inut_207_153,inut_207_159,...)
    - Nen trang 100% + vien den & chu den sac net.
    """
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas as rl_canvas
    from .spx import scale_pdf_golden_ratio

    font_reg = "Helvetica"
    font_bold = "Helvetica-Bold"
    font_mono = "Courier-Bold"
    try:
        if os.path.exists(FONT_REGULAR_PATH):
            pdfmetrics.registerFont(TTFont("DejaVuSans", FONT_REGULAR_PATH))
            pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", FONT_BOLD_PATH))
            font_reg = "DejaVuSans"
            font_bold = "DejaVuSans-Bold"
        if os.path.exists(FONT_MONO_BOLD_PATH):
            pdfmetrics.registerFont(TTFont("DejaVuSansMono-Bold", FONT_MONO_BOLD_PATH))
            font_mono = "DejaVuSansMono-Bold"
    except Exception:
        pass

    if not printed_at_str:
        vn_tz = timezone(timedelta(hours=7))
        printed_at_str = datetime.now(vn_tz).strftime("%d/%m/%Y %H:%M:%S")

    # Kich thuoc trang 70x130 (70mm x 130mm), nhung toan bo khung thiet ke nam gon trong 70x80 o phan tren (y: 51.0mm -> 128.5mm)
    page_w = 70.0 * mm
    page_h = 130.0 * mm
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(page_w, page_h))
    c.setTitle(f"Batch_SanXuat_{batch_code}")

    def fit_font(f_name: str, text_str: str, start_pt: float, max_w_pt: float, min_pt: float = 3.2) -> float:
        sz = float(start_pt)
        while sz > min_pt and c.stringWidth(text_str, f_name, sz) > max_w_pt:
            sz = round(sz - 0.15, 2)
        return sz

    m_x = 2.0 * mm
    m_top = 1.5 * mm
    m_bot = 51.0 * mm  # Khung in nằm gọn trong đúng 70x80 ở phía trên của khổ 70x130 (cao 77.5mm)
    inner_w = page_w - 2 * m_x
    inner_h = page_h - m_top - m_bot  # 77.5 mm (nằm trọn trong vùng 70x80)

    # Khung vien ngoai (nen trang, vien den)
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.black)
    c.setLineWidth(1.0)
    c.roundRect(m_x, m_bot, inner_w, inner_h, 1.5 * mm, fill=0, stroke=1)

    # =========================================================================
    # 1. HEADER: LOGO INUT + THÔNG TIN CÔNG TY + MAKE IN VIETNAM (Cao 10.6mm)
    # =========================================================================
    y_top = page_h - m_top
    logo_mm = 8.4 * mm
    logo_x = m_x + 1.1 * mm
    logo_y = y_top - logo_mm - 1.1 * mm

    try:
        mono_logo = render_monochrome_image(
            get_settings().logo_path,
            width=160,
            height=160,
            threshold=172,
            preserve_outline=True,
        )
        logo_buf = io.BytesIO()
        mono_logo.save(logo_buf, format="PNG")
        logo_buf.seek(0)
        c.drawImage(ImageReader(logo_buf), logo_x, logo_y, width=logo_mm, height=logo_mm, mask="auto")
    except Exception:
        c.rect(logo_x, logo_y, logo_mm, logo_mm, fill=0, stroke=1)

    # Icon ® goc tren phai cua logo
    c.setFillColor(colors.white)
    c.setLineWidth(0.5)
    c.circle(logo_x + logo_mm - 0.6 * mm, logo_y + logo_mm - 0.6 * mm, 1.05 * mm, fill=1, stroke=1)
    c.setFillColor(colors.black)
    c.setFont(font_bold, 3.8)
    c.drawCentredString(logo_x + logo_mm - 0.6 * mm, logo_y + logo_mm - 1.05 * mm, "R")

    # Thong tin Cong ty ben phai logo (auto-fit khong bao gio loi ra khoi header)
    tx = logo_x + logo_mm + 1.3 * mm
    hdr_max_w = (page_w - m_x - 1.1 * mm) - tx
    comp_str = "CÔNG TY CP ĐT & PT CÔNG NGHỆ INUT ®"
    c.setFont(font_bold, fit_font(font_bold, comp_str, 4.9, hdr_max_w))
    c.drawString(tx, y_top - 2.7 * mm, comp_str)

    addr_str = "MST: 4401053694 · 161 Trường Chinh, Tuy Hòa, Đắk Lắk"
    c.setFont(font_reg, fit_font(font_reg, addr_str, 4.2, hdr_max_w))
    c.drawString(tx, y_top - 4.7 * mm, addr_str)

    web_str = "ĐT: 0972.768.491 · Web: https://inut.vn · DN KH&CN ©"
    c.setFont(font_reg, fit_font(font_reg, web_str, 4.2, hdr_max_w))
    c.drawString(tx, y_top - 6.6 * mm, web_str)

    # Huy hieu ★ MAKE IN VIETNAM + Tong so bo (nen trang, vien den)
    c.setLineWidth(0.6)
    miv_w = 35.5 * mm
    c.roundRect(tx, y_top - 9.8 * mm, miv_w, 2.6 * mm, 0.6 * mm, fill=0, stroke=1)
    c.setFont(font_bold, 4.0)
    c.drawCentredString(tx + miv_w / 2, y_top - 9.0 * mm, "★ MAKE IN VIETNAM · v1.1 ®")

    qty_x = tx + miv_w + 0.9 * mm
    qty_w = page_w - m_x - qty_x - 1.1 * mm
    c.roundRect(qty_x, y_top - 9.8 * mm, qty_w, 2.6 * mm, 0.6 * mm, fill=0, stroke=1)
    c.setFont(font_bold, 4.1)
    c.drawCentredString(qty_x + qty_w / 2, y_top - 9.0 * mm, f"SL: {len(items)} BỘ")

    y_h_sep = y_top - 10.6 * mm
    c.setLineWidth(0.75)
    c.line(m_x, y_h_sep, page_w - m_x, y_h_sep)

    # =========================================================================
    # 2. TIÊU ĐỀ PHIẾU & MÃ LÔ / NGÀY GIỜ IN TỜ BATCH (TÁCH 2 DÒNG RIÊNG, Cao 9.8mm)
    # =========================================================================
    title_str = title.upper()
    c.setFont(font_bold, fit_font(font_bold, title_str, 5.6, inner_w - 2.2 * mm))
    c.drawCentredString(page_w / 2, y_h_sep - 2.5 * mm, title_str)

    sp_str = f"SP: {model_name}"
    c.setFont(font_bold, fit_font(font_bold, sp_str, 4.6, inner_w - 2.2 * mm))
    c.drawCentredString(page_w / 2, y_h_sep - 4.5 * mm, sp_str)

    # Khung Ma lo & Ngay gio in phieu (2 DÒNG RIÊNG BIỆT)
    meta_h = 4.9 * mm
    meta_y = y_h_sep - 5.2 * mm - meta_h
    c.setLineWidth(0.55)
    c.roundRect(m_x + 1.0 * mm, meta_y, inner_w - 2.0 * mm, meta_h, 0.7 * mm, fill=0, stroke=1)
    c.setFont(font_bold, 4.4)
    c.drawString(m_x + 1.8 * mm, meta_y + 2.8 * mm, f"• Mã lô sản xuất: {batch_code}")
    c.drawString(m_x + 1.8 * mm, meta_y + 0.8 * mm, f"• Ngày giờ in phiếu: {printed_at_str}")

    y_tbl_top = meta_y - 0.8 * mm

    # =========================================================================
    # 3. BẢNG LIỆT KÊ TOÀN BỘ THIẾT BỊ INUT TỪNG DÒNG
    # =========================================================================
    # Cụm QR ở đáy: tự động cân đối theo số dòng (10 dòng: 21.0mm, 12+ dòng: 19.5mm để bảng 12 dòng rộng thoáng)
    n_rows = max(1, len(items))
    qr_sec_h = 21.0 * mm if n_rows <= 10 else 19.4 * mm
    y_qr_section_top = m_bot + qr_sec_h
    avail_tbl_h = y_tbl_top - y_qr_section_top - 0.7 * mm
    header_row_h = 2.8 * mm if n_rows <= 10 else 2.55 * mm
    row_h = min(3.2 * mm, max(2.0 * mm, (avail_tbl_h - header_row_h) / n_rows))
    total_tbl_h = header_row_h + n_rows * row_h
    y_tbl_bottom = y_tbl_top - total_tbl_h

    tbl_x = m_x + 1.0 * mm
    tbl_w = inner_w - 2.0 * mm
    col_stt_w = 6.2 * mm
    col_id_w = 27.8 * mm
    col_nsx_w = 16.0 * mm

    x_col1 = tbl_x + col_stt_w
    x_col2 = x_col1 + col_id_w
    x_col3 = x_col2 + col_nsx_w

    # Viền ngoài bảng
    c.setLineWidth(0.7)
    c.rect(tbl_x, y_tbl_bottom, tbl_w, total_tbl_h, fill=0, stroke=1)

    # Dòng tiêu đề bảng
    y_hdr_line = y_tbl_top - header_row_h
    c.setLineWidth(0.65)
    c.line(tbl_x, y_hdr_line, tbl_x + tbl_w, y_hdr_line)
    c.setFont(font_bold, 4.3 if n_rows > 10 else 4.4)
    hdr_text_y = y_hdr_line + (header_row_h - 1.4 * mm) / 2 + 0.15 * mm
    c.drawCentredString(tbl_x + col_stt_w / 2, hdr_text_y, "STT")
    c.drawCentredString(x_col1 + col_id_w / 2, hdr_text_y, "MÃ THIẾT BỊ (SN / ID)")
    c.drawCentredString(x_col2 + col_nsx_w / 2, hdr_text_y, "NGÀY SX")
    c.drawCentredString((x_col3 + tbl_x + tbl_w) / 2, hdr_text_y, "CLABEL")

    # Các đường kẻ dọc của bảng
    c.setLineWidth(0.4)
    c.line(x_col1, y_tbl_bottom, x_col1, y_tbl_top)
    c.line(x_col2, y_tbl_bottom, x_col2, y_tbl_top)
    c.line(x_col3, y_tbl_bottom, x_col3, y_tbl_top)

    # Từng dòng thiết bị
    row_font_size = 4.9 if n_rows <= 10 else (4.45 if n_rows <= 13 else 3.9)
    for idx, it in enumerate(items):
        ry_top = y_hdr_line - idx * row_h
        ry_bot = ry_top - row_h
        if idx > 0:
            c.setLineWidth(0.3)
            c.line(tbl_x, ry_top, tbl_x + tbl_w, ry_top)

        text_y = ry_bot + (row_h - 1.25 * mm) / 2 + 0.12 * mm
        stt_str = f"{idx + 1:02d}"
        dev_id = str(it.get("device_id", ""))
        mfg_date = str(it.get("mfg_date", ""))
        action = str(it.get("clabel_action", "already_printed"))
        st_str = "Đã in [✓]" if action == "already_printed" else "Auto [✓]"

        c.setFont(font_bold, row_font_size - 0.2)
        c.drawCentredString(tbl_x + col_stt_w / 2, text_y, stt_str)
        c.setFont(font_mono, row_font_size + 0.2)
        c.drawCentredString(x_col1 + col_id_w / 2, text_y, dev_id)
        c.setFont(font_bold, row_font_size - 0.2)
        c.drawCentredString(x_col2 + col_nsx_w / 2, text_y, mfg_date)
        c.setFont(font_reg, row_font_size - 0.5)
        c.drawCentredString((x_col3 + tbl_x + tbl_w) / 2, text_y, st_str)

    # =========================================================================
    # 4. CỤM MÃ QR DANH SÁCH CÁC MÃ INUT (CÁCH NHAU DẤU PHẨY) & KIỂM ĐẾM
    # =========================================================================
    c.setLineWidth(0.7)
    c.line(m_x, y_qr_section_top, page_w - m_x, y_qr_section_top)

    csv_payload = ",".join(str(it.get("device_id", "")).strip() for it in items if it.get("device_id"))
    qr_mm = 17.5 * mm if n_rows <= 10 else 16.2 * mm
    qr_x = m_x + 1.0 * mm
    qr_y = m_bot + 2.5 * mm

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=1,
    )
    qr.add_data(csv_payload or "inut")
    qr.make(fit=True)
    qr_pil = qr.make_image(fill_color="black", back_color="white").convert("1")
    qr_buf = io.BytesIO()
    qr_pil.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    c.drawImage(ImageReader(qr_buf), qr_x, qr_y, width=qr_mm, height=qr_mm)
    c.setLineWidth(0.5)
    c.rect(qr_x, qr_y, qr_mm, qr_mm, fill=0, stroke=1)

    c.setFont(font_bold, 3.6)
    c.drawCentredString(qr_x + qr_mm / 2, m_bot + 0.85 * mm, f"QR LIST ({len(items)} MÃ)")

    # Cột phải cạnh QR: Hiển thị chuỗi CSV & Thống kê kiểm đếm
    rx = qr_x + qr_mm + 1.2 * mm
    rw = page_w - m_x - rx - 1.0 * mm
    ry_top = y_qr_section_top - 1.85 * mm

    c.setFont(font_bold, 4.1)
    c.drawString(rx, ry_top, "CHUỖI MÃ QR LÔ SẢN XUẤT (CSV):")

    # Box chứa chuỗi CSV
    csv_box_h = 10.6 * mm if n_rows <= 10 else 9.6 * mm
    csv_box_y = ry_top - csv_box_h - 0.45 * mm
    c.setLineWidth(0.45)
    c.roundRect(rx, csv_box_y, rw, csv_box_h, 0.6 * mm, fill=0, stroke=1)

    csv_font_sz = 3.9 if n_rows <= 10 else 3.45
    max_chars_per_line = 35 if n_rows <= 10 else 41
    c.setFont(font_mono, csv_font_sz)
    csv_lines: list[str] = []
    cur_line = ""
    for part in csv_payload.split(","):
        piece = part if not cur_line else f",{part}"
        if len(cur_line) + len(piece) <= max_chars_per_line:
            cur_line += piece
        else:
            if cur_line:
                csv_lines.append(cur_line + ",")
            cur_line = part
    if cur_line:
        csv_lines.append(cur_line)

    line_step = 1.85 * mm if len(csv_lines) <= 5 else 1.5 * mm
    cy = csv_box_y + csv_box_h - 1.65 * mm
    for ln in csv_lines[:6]:
        c.drawString(rx + 0.9 * mm, cy, ln)
        cy -= line_step
    # Khung thống kê kiểm đếm dưới cùng bên phải
    already_cnt = sum(1 for it in items if it.get("clabel_action") == "already_printed")
    auto_cnt = len(items) - already_cnt
    stat_y = m_bot + 0.9 * mm
    stat_h = csv_box_y - stat_y - 0.5 * mm
    c.setLineWidth(0.45)
    c.roundRect(rx, stat_y, rw, stat_h, 0.6 * mm, fill=0, stroke=1)

    stat1 = f"• Kiểm đếm: Đủ {len(items)}/{len(items)} TB · Wi-Fi: {wifi_pass}"
    c.setFont(font_bold, fit_font(font_bold, stat1, 3.9, rw - 1.8 * mm))
    c.drawString(rx + 0.9 * mm, stat_y + stat_h - 1.9 * mm, stat1)

    stat2 = f"• Clabel 40x30: Đã in {already_cnt} | Auto {auto_cnt} · KCS ĐẠT v1.1 ® ©"
    c.setFont(font_bold, fit_font(font_bold, stat2, 3.8, rw - 1.8 * mm))
    c.drawString(rx + 0.9 * mm, stat_y + 0.9 * mm, stat2)

    c.showPage()
    c.save()
    raw_pdf = buf.getvalue()

    if not apply_golden_ratio:
        return raw_pdf
    return scale_pdf_golden_ratio(raw_pdf)


def print_pdf_on_inut_dev(
    pdf_path: str | Path,
    *,
    win_file_name: str,
    host: str = "192.168.1.10",
    printer_name: str = "TP732H",
) -> dict[str, Any]:
    """SCP file PDF sang may inut-dev (Windows host) va goi Foxit Reader CLI in ra may in nhiet TP732H."""
    import base64
    from .host_discovery import resolve_windows_host
    from .security_utils import (
        build_powershell_encoded_command,
        validate_allowed_host,
        validate_safe_token_str,
    )

    target_host = "192.168.1.10" if host in ("inut-dev", "", None) else host
    clean_host = validate_allowed_host(target_host, _allowed_inut_dev_hosts())
    clean_printer = validate_safe_token_str(
        printer_name, pattern=r"^[A-Za-z0-9 _.-]{1,64}$", field="printer_name"
    )
    clean_file = validate_safe_token_str(
        win_file_name, pattern=r"^[A-Za-z0-9_.-]{1,120}$", field="win_file_name"
    )
    try:
        resolved_host = resolve_windows_host(clean_host, probe_port=445)
    except TypeError:
        resolved_host = resolve_windows_host(clean_host)

    scp_cmd = [
        "scp",
        "-O",
        "-i",
        "/home/ksp/.ssh/id_ed25519",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ProxyCommand=none",
        "-o",
        "ConnectTimeout=60",
        str(pdf_path),
        f"Administrator@{resolved_host}:C:/ksp/{clean_file}",
    ]
    scp_proc = subprocess.run(scp_cmd, capture_output=True, text=True, timeout=120)
    if scp_proc.returncode != 0:
        raise RuntimeError(f"Loi chuyen file PDF sang may inut-dev ({resolved_host}): {scp_proc.stderr}")

    file_b64 = base64.b64encode(f"C:\\ksp\\{clean_file}".encode("utf-8")).decode("ascii")
    printer_b64 = base64.b64encode(clean_printer.encode("utf-8")).decode("ascii")
    ps_script = (
        "$ErrorActionPreference = 'Stop'\n"
        f"$f = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{file_b64}'))\n"
        f"$p = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String('{printer_b64}'))\n"
        "$proc = Start-Process -FilePath 'C:\\Program Files (x86)\\Foxit Software\\Foxit Reader\\FoxitReader.exe' -ArgumentList '/t', $f, $p -PassThru\n"
        "$proc.WaitForExit(15000)\n"
        "if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }\n"
    )
    encoded_ps = build_powershell_encoded_command(ps_script)
    foxit_cmd = f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded_ps}"
    ssh_print_cmd = [
        "ssh",
        "-n",
        "-i",
        "/home/ksp/.ssh/id_ed25519",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ProxyCommand=none",
        "-o",
        "ConnectTimeout=60",
        f"Administrator@{resolved_host}",
        foxit_cmd,
    ]
    print_proc = subprocess.run(ssh_print_cmd, capture_output=True, text=True, timeout=90)
    if print_proc.returncode != 0:
        raise RuntimeError(f"Loi thuc thi lenh in Foxit tren inut-dev ({resolved_host}): {print_proc.stderr}")

    return {
        "success": True,
        "resolved_host": resolved_host,
        "printer_name": clean_printer,
        "remote_file": f"C:\\ksp\\{clean_file}",
    }


def run_sanxuat_batch_printer(
    db: Any,
    device_ids: str | Sequence[str],
    *,
    batch_code: str | None = None,
    title: str = "Quá trình sản xuất iNut Data Logger v1.1",
    model_name: str = "iNut Smartcity - Data Logger v1.1 - Rockchip",
    product_line: str = "Rockchip · Xuất xưởng v1.1 ©",
    wifi_pass: str = "inut12345",
    auto_print_missing_clabel: bool = True,
    force_reprint_clabel: bool = False,
    print_batch_sheet_remote: bool = True,
    inut_dev_host: str = "inut-dev",
    inut_dev_printer: str = "TP732H",
    clabel_gateway_host: str | None = None,
    clabel_mac: str | None = None,
) -> dict[str, Any]:
    """Quy trinh khép kín 'Quá trình sản xuất iNut Data Logger v1.1':
    1. Nhận danh sách mã thiết bị (VD: 10 con inut_207_153,inut_207_159,...).
    2. Kiểm tra từng mã trong CSDL (`sanxuat_device_labels`):
       - Nếu ĐÃ in tem lẻ Clabel trước đó: lấy nguyên Ngày sản xuất (`mfg_date`) đã lưu, KHÔNG in lại Clabel.
       - Nếu CHƯA từng in tem lẻ Clabel: tự động gọi Clabel BLE (`CT221B-X420`) in tem 400x300 trước, rồi lưu `mfg_date` hôm nay vào CSDL.
    3. Tạo bảng tổng hợp 70x100 (`generate_sanxuat_batch_70x100_pdf`) có:
       - Logo iNut, thông tin công ty, ngày giờ in tờ batch
       - Bảng liệt kê từng dòng thiết bị kèm ngày sản xuất
       - Mã QR chứa danh sách các mã inut cách nhau bằng dấu phẩy (`inut_207_153,inut_207_159,...`)
    4. Lưu vào `ksp-pdfsign` (`Document` + `Share` + `SanxuatBatchSheet`) và gửi lệnh in sang máy in nhiệt `TP732H` trên `inut-dev`.
    """
    import json
    import secrets
    from sqlalchemy import select
    from . import storage
    from .db import Document, SanxuatBatchSheet, SanxuatDeviceLabel, Share, init_db
    from .security_utils import validate_allowed_host, validate_safe_token_str

    # Validate remote host / printer / gateway parameters upfront BEFORE any DB or subprocess work
    target_inut_host = "192.168.1.10" if inut_dev_host in ("inut-dev", "", None) else inut_dev_host
    inut_dev_host = validate_allowed_host(target_inut_host, _allowed_inut_dev_hosts())
    inut_dev_printer = validate_safe_token_str(
        inut_dev_printer, pattern=r"^[A-Za-z0-9 _.-]{1,64}$", field="printer_name"
    )
    if clabel_gateway_host:
        clabel_gateway_host = validate_allowed_host(clabel_gateway_host, _allowed_ble_hosts())
    if clabel_mac and not re.match(r"^[0-9A-Fa-f:]{17}$", clabel_mac.strip()):
        raise ValueError(f"Dia chi MAC Clabel khong hop le: {clabel_mac}")

    init_db()
    clean_ids = parse_device_id_list(device_ids)
    if not clean_ids:
        raise ValueError("Danh sach ma thiet bi trong.")

    vn_tz = timezone(timedelta(hours=7))
    now_vn = datetime.now(vn_tz)
    today_str = now_vn.strftime("%d/%m/%Y")
    printed_at_str = now_vn.strftime("%d/%m/%Y %H:%M:%S")

    if not batch_code:
        batch_code = f"SX-V1.1-{now_vn.strftime('%Y%m%d-%H%M%S')}"

    existing_rows = {
        r.device_id: r
        for r in db.scalars(
            select(SanxuatDeviceLabel).where(SanxuatDeviceLabel.device_id.in_(clean_ids))
        ).all()
    }

    missing_ids: list[str] = []
    already_ids: list[str] = []
    for did in clean_ids:
        row = existing_rows.get(did)
        if row and row.is_clabel_printed and row.mfg_date and not force_reprint_clabel:
            already_ids.append(did)
        else:
            missing_ids.append(did)

    clabel_batch_result: dict[str, Any] | None = None
    if missing_ids and auto_print_missing_clabel:
        payloads: list[bytes] = []
        for did in missing_ids:
            im_i = render_sanxuat_v1_1_label(
                device_id=did,
                mfg_date=today_str,
                model_name=model_name,
                product_line=product_line,
                wifi_pass=wifi_pass,
                qr_data=did,
                qr_logo=True,
            )
            payloads.append(build_label_tspl(im_i))
        gw = ClabelBLEGateway(host=clabel_gateway_host or get_settings().ble_gateway_host)
        clabel_batch_result = gw.send_tspl_batch(payloads, labels=missing_ids, mac=clabel_mac)
        for did in missing_ids:
            rec = record_clabel_device_print(
                db,
                did,
                mfg_date=today_str,
                model_name=model_name,
                wifi_pass=wifi_pass,
                batch_code=batch_code,
            )
            existing_rows[did] = rec

    items: list[dict[str, Any]] = []
    for idx, did in enumerate(clean_ids):
        row = existing_rows.get(did)
        if row and did in already_ids:
            row.last_batch_code = batch_code
            mfg_val = row.mfg_date or today_str
            action = "already_printed"
        else:
            mfg_val = row.mfg_date if row and row.mfg_date else today_str
            action = "auto_printed" if auto_print_missing_clabel else "pending_clabel"
            if not row:
                rec = record_clabel_device_print(
                    db,
                    did,
                    mfg_date=mfg_val,
                    model_name=model_name,
                    wifi_pass=wifi_pass,
                    batch_code=batch_code,
                    is_printed=auto_print_missing_clabel,
                )
                existing_rows[did] = rec
        items.append({
            "stt": idx + 1,
            "device_id": did,
            "mfg_date": mfg_val,
            "clabel_action": action,
        })
    db.commit()

    pdf_bytes = generate_sanxuat_batch_70x100_pdf(
        items,
        batch_code=batch_code,
        printed_at_str=printed_at_str,
        title=title,
        model_name=model_name,
        wifi_pass=wifi_pass,
        apply_golden_ratio=False,
    )

    doc_id = storage.save_upload(pdf_bytes, suffix=".pdf")
    csv_str = ",".join(clean_ids)
    now_utc = datetime.now(timezone.utc)

    doc = Document(
        doc_id=doc_id,
        filename=f"SanXuat_Batch_70x100_{batch_code}.pdf",
        signer_name="INUT JSC — Sản xuất v1.1",
        signed=False,
        note=f"{title} ({len(clean_ids)} thiết bị: {csv_str[:160]}) · Lô {batch_code}",
        doc_type="xuat_xuong",
        source_system="sanxuat_v1.1",
        source_external_id=batch_code,
        source_synced_at=now_utc,
    )
    db.add(doc)
    db.flush()

    token = secrets.token_urlsafe(24)
    share = Share(
        token=token,
        document_id=doc.id,
        expires_at=now_utc.replace(tzinfo=None) + timedelta(days=90),
    )
    db.add(share)

    sheet = SanxuatBatchSheet(
        batch_code=batch_code,
        title=title,
        model_name=model_name,
        device_ids_csv=csv_str,
        device_count=len(clean_ids),
        auto_clabel_printed_csv=",".join(missing_ids) if auto_print_missing_clabel else "",
        already_clabel_printed_csv=",".join(already_ids),
        items_json=json.dumps(items, ensure_ascii=False),
        pdf_doc_id=doc_id,
        share_token=token,
        printer_host=inut_dev_host,
        printer_name=inut_dev_printer,
        is_printed=False,
    )
    db.add(sheet)
    db.commit()
    db.refresh(sheet)

    print_info: dict[str, Any] = {}
    if print_batch_sheet_remote:
        pdf_path = storage.path_for(doc_id)
        win_name = f"batch_{re.sub(r'[^A-Za-z0-9_-]', '_', batch_code)}.pdf"
        print_info = print_pdf_on_inut_dev(
            pdf_path,
            win_file_name=win_name,
            host=inut_dev_host,
            printer_name=inut_dev_printer,
        )
        sheet.is_printed = True
        sheet.printed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(sheet)

    base_url = get_settings().public_base_url.rstrip("/")
    return {
        "success": True,
        "batch_id": sheet.id,
        "batch_code": batch_code,
        "title": title,
        "model_name": model_name,
        "printed_at_display": printed_at_str,
        "device_count": len(clean_ids),
        "device_ids_csv": csv_str,
        "already_clabel_printed": already_ids,
        "auto_clabel_printed": missing_ids if auto_print_missing_clabel else [],
        "clabel_batch_result": clabel_batch_result,
        "items": items,
        "document_id": doc.id,
        "pdf_doc_id": doc_id,
        "share_token": token,
        "share_url": f"{base_url}/s/{token}",
        "view_url": f"{base_url}/api/share/{token}/view",
        "download_url": f"{base_url}/api/share/{token}/download",
        "is_printed": sheet.is_printed,
        "print_info": print_info,
    }
