"""Cau hinh ung dung, doc tu bien moi truong / file .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Thu muc goc cua repo (…/ksp-pdfsign)
REPO_ROOT = Path(__file__).resolve().parents[2]


def normalize_scanner_vision_model(raw: str | None) -> str:
    """Chuan hoa ten model Vision cho agy-bu (tu dong bo tien to cu `agycli/`)."""
    val = str(raw or "").strip()
    if val.lower().startswith("agycli/"):
        val = val[len("agycli/") :].strip()
    return val or "gemini-4-hydrogen-low"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Dang nhap trang web
    app_admin_username: str = "admin"
    app_admin_password: str = ""

    # JWT
    jwt_secret: str = "change-me-to-a-long-random-string"
    jwt_ttl_minutes: int = 480

    # CORS / Security hardening
    app_dev_cors: bool = False
    mail_api_token: str = ""
    mail_hmac_secret: str = ""
    loopback_service_token_file: str = ""
    inut_crm_backend_token_file: str = ""
    agent_ca_bundle: str = ""
    allow_software_piecework_sign: bool = False
    allowed_ssh_hosts: str = ""
    token_pin: str = ""

    # Ky so - mac dinh
    default_location: str = "Đắk Lắk"

    # Chia se file: URL goc dung de tao link + so ngay het han mac dinh
    public_base_url: str = "https://ksp-pdf-signer.p2p.inut.io.vn"
    share_default_days: int = 7

    # BBBG - thong tin Ben A (ben ban/ban giao) mac dinh (INUT), cho sua
    bbbg_company: str = "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT"
    bbbg_address: str = "161 Trường Chinh, Phường Tuy Hòa, Tỉnh Đắk Lắk, Việt Nam"
    bbbg_mst: str = "4401053694"
    bbbg_phone: str = "0972768491"
    bbbg_rep: str = "NGÔ HUỲNH NGỌC KHÁNH"
    bbbg_rep_title: str = "Giám đốc"

    # De nghi thanh toan - letterhead rieng (khac BBBG: TP.HCM / Tong giam doc)
    dntt_noi_lap: str = "TP.HCM"
    dntt_email: str = "khanhnhn@inut.vn"
    dntt_website: str = "inut.vn"
    dntt_rep: str = "NGÔ HUỲNH NGỌC KHÁNH"
    dntt_rep_title: str = "Tổng giám đốc"

    # Tai khoan nhan thanh toan (sau nay mo rong BANK_ACCOUNTS nhieu STK)
    bank_account_name: str = "CÔNG TY CỔ PHẦN ĐẦU TƯ VÀ PHÁT TRIỂN CÔNG NGHỆ INUT"
    bank_account_number: str = "79713"
    bank_name: str = "Techcombank - Ngân hàng Thương mại Cổ phần Kỹ Thương Việt Nam"

    # AI (endpoint tuong thich OpenAI) - mac dinh 9router local
    ai_enabled: bool = False
    ai_base_url: str = "http://127.0.0.1:20128/v1"
    ai_api_key: str = "public"
    ai_model: str = "opencode/big-pickle"
    ai_max_tokens: int = 3500
    ai_timeout: float = 120.0

    # iNut Training proxy. Mat khau chi dung server-to-server, UI khong hoi lai.
    training_base_url: str = "http://127.0.0.1:8090"
    training_password: str = ""
    training_timeout: float = 180.0
    training_rate_limit_per_minute: int = 100
    training_rate_window_seconds: int = 60
    training_share_days: int = 30

    # Facebook Messenger webhook. Secrets must stay in the server environment.
    facebook_enabled: bool = False
    facebook_page_id: str = "1698631723787176"
    facebook_page_name: str = "INUT JSC - IoT and Edge Computing"
    facebook_verify_token: str = ""
    facebook_app_secret: str = ""
    facebook_page_access_token: str = ""
    facebook_graph_base_url: str = "https://graph.facebook.com"
    facebook_graph_version: str = "v23.0"
    facebook_timeout: float = 20.0
    facebook_reply_enabled: bool = True
    # Retained for config compatibility; Facebook never sends Messenger history to Hermes.
    facebook_context_turns: int = 0
    facebook_retention_days: int = 365

    # Telegram notifications. The bot token is only read from the server env.
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_bot_username: str = "Webinut_bot"
    telegram_api_base_url: str = "https://api.telegram.org"
    telegram_poll_timeout: int = 25
    telegram_connect_ttl_seconds: int = 600
    telegram_notify_enabled: bool = True

    # Trợ lý công khai trên inut.vn. Secret chỉ dùng server-to-server qua BFF.
    public_training_enabled: bool = False
    public_training_hmac_secret: str = ""
    public_training_client_id: str = "inut-website"
    public_training_retention_days: int = 365
    public_training_rate_limit: int = 100
    public_training_rate_window_seconds: int = 60

    # Dong bo NAS (SMB) - backup ho so 1 chieu app -> NAS
    nas_enabled: bool = True
    nas_host: str = "172.32.0.100"
    nas_share: str = "inut"
    nas_user: str = "ksp"
    nas_password: str = ""
    nas_base_path: str = "ho-so"
    nas_timeout: int = 10

    # Bang luong: dong bo file Excel tu Google Drive qua rclone.
    payroll_drive_remote: str = "vnmap-drive:"
    payroll_drive_folder_id: str = "1FSWhB8T_yWB2MD6ig181qgM_NnEX3GvI"
    payroll_rclone_bind: str = "0.0.0.0"

    # Ho so nhap khau: Drive chi doc, folder ID luu theo nam trong DB.
    customs_drive_remote: str = "vnmap-drive:"
    customs_drive_bind: str = "0.0.0.0"


    # Ke toan Google Drive (VAT, Hoa don theo quy, Hop dong giao khoan theo quy)
    accountant_drive_remote: str = "vnmap-drive:"
    accountant_drive_root_folder_id: str = "168L8F2mu4RH7CURvCFXc-zRdQu2nYxyM"
    accountant_drive_bind: str = "0.0.0.0"
    # ECUS attachments: snapshot DB qua SCP, khong mo ECUS hay ky/gui lai VNACCS.
    ecus_drive_sync_enabled: bool = False
    ecus_ssh_host: str = "192.168.1.10"
    ecus_ssh_user: str = "Administrator"

    ecus_ssh_key_path: str = "/home/ksp/.ssh/id_ed25519"
    ecus_db_path: str = "C:/pro/ECUSSIGN_PRO/Database/ECUSSIGN_DN_4401053694.DB"
    ecus_ssh_timeout: int = 60

    # iHOADON - chi dong bo va tao hoa don GHI_TAM, khong ky/phat hanh.
    ihoadon_enabled: bool = False
    ihoadon_base_url: str = "https://ihoadon.com.vn"
    ihoadon_tax_code: str = "4401053694"
    ihoadon_username: str = "4401053694"
    ihoadon_password: str = ""
    ihoadon_timeout: float = 30.0

    # TQC CNHQ lookup. The API key is optional and never exposed to clients.
    tqc_cnhq_base_url: str = "https://api-cnhq.tqc.gov.vn"
    tqc_cnhq_api_key: str = ""
    tqc_cnhq_timeout: float = 15.0
    tqc_cnhq_cache_ttl_seconds: int = 86400
    tqc_cnhq_rate_limit_per_minute: int = 450

    # Zoho Mail Sync (đồng bộ hóa đơn PDF/XML từ email qua REST API OAuth 2.0 hoặc IMAP)
    zoho_sync_mode: str = "rest_api"  # "rest_api" | "imap"
    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_refresh_token: str = ""
    zoho_accounts_url: str = "https://accounts.zoho.com"
    zoho_mail_api_url: str = "https://mail.zoho.com"
    zoho_imap_enabled: bool = True
    zoho_imap_server: str = "imappro.zoho.com"
    zoho_imap_port: int = 993
    zoho_imap_username: str = "khanhnhn@inut.vn"
    zoho_imap_password: str = ""
    zoho_imap_mailbox: str = "INBOX"
    zoho_imap_days: int = 30
    zoho_imap_timeout: float = 20.0

    # Email canh bao job thue
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""

    # Windows agent (may cam token)
    agent_default_ip: str = "192.168.1.10"
    agent_port: int = 8443
    agent_scheme: str = "https"
    agent_admin_password: str = ""
    agent_verify_tls: bool = False

    # Che do ky: "ssh" (SSH + PowerShell + kho chung thu Windows, KHONG can cai
    # gi tren may Windows) hoac "agent" (goi HTTP toi Windows Agent da cai).
    signing_mode: str = "ssh"
    ssh_user: str = "Administrator"
    ssh_connect_timeout: int = 15
    ssh_command_timeout: int = 300

    # Ky so
    tsa_url: str = ""
    enable_ltv: bool = False

    # Hinh thuc chu ky (appearance)
    signature_font: str = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    logo_opacity: float = 0.12  # do mo cua logo chim

    # Kiem tra chu ky: co thu tai OCSP/CRL khi kiem tra khong (can Internet).
    verify_allow_fetching: bool = False

    # LIO Signer API (ky so tu xa HKD Cong nghe LIO - CAS CERT / CMC-CA)
    lio_signer_enabled: bool = True
    lio_signer_base_url: str = "https://signer.liotech.vn"
    lio_signer_api_key: str = ""
    lio_signer_webhook_secret: str = ""
    lio_signer_webhook_url: str = "https://ksp-pdf-signer.p2p.inut.io.vn/api/lio-signer/webhook"
    lio_signer_poll_interval_seconds: int = 20
    lio_signer_timeout: float = 60.0

    # BLE Gateway (inut-ble) & May in nhan Clabel CT221B
    ble_gateway_host: str = "77.88.207.23"
    ble_gateway_user: str = "root"
    ble_gateway_port: int = 22
    ble_gateway_ssh_key_path: str = "/home/ksp/.ssh/id_ed25519"
    ble_gateway_timeout: int = 30
    clabel_printer_name: str = "CT221B-X420"
    clabel_printer_mac: str = "03:22:32:84:D6:7F"
    clabel_default_width: int = 400  # 400x300 (0.1mm) = 40mm x 30mm = 320x240 dots @ 203dpi
    clabel_default_height: int = 300
    clabel_default_density: int = 8
    clabel_default_speed: int = 3
    clabel_default_gap_mm: int = 2

    # TTS Tieng Viet (Kokoro / VNMap TTS + AppHub 9Router Google & Microsoft fallback) & Loa BLE (77.88.207.23:8080)
    tts_enabled: bool = True
    tts_kokoro_base_url: str = "https://kokoro.p2p.inut.io.vn"
    tts_kokoro_api_key: str = ""
    tts_vnmap_base_url: str = "https://vnmap-tts.a.inut.vn"
    tts_vnmap_api_key: str = ""
    tts_default_provider: str = "auto"
    tts_default_voice: str = "diem_trinh"
    tts_default_speed: int = 0
    tts_9router_base_url: str = ""
    tts_9router_api_key: str = ""
    tts_google_model: str = "google-tts/vi"
    tts_microsoft_model: str = "edge-tts/vi-VN-HoaiMyNeural"
    ble_speaker_enabled: bool = True
    ble_speaker_base_url: str = "http://77.88.207.23:8080"
    ble_speaker_timeout: float = 20.0
    telegram_tts_speaker_enabled: bool = True
    telegram_tts_filter_enabled: bool = True
    telegram_tts_regex: str = r"RK\s*Burner"
    telegram_tts_alarm_sound: str = "auto"

    # May scan tu xa (AArch64 SANE HTTP Gateway, vd 77.88.207.29:14129)
    scanner_enabled: bool = True
    scanner_base_url: str = "http://77.88.207.29:14129"
    scanner_allowed_hosts: str = "77.88.207.29,127.0.0.1,localhost"
    scanner_api_token: str = ""
    scanner_default_dpi: int = 300
    scanner_default_source: str = "adf_duplex"
    scanner_default_color_mode: str = "color"
    scanner_blank_threshold: float = 0.003
    scanner_agy_bin: str = "/home/ksp/.local/bin/agy-bu"
    scanner_agy_account: str = "nguyenhuuthoksp@gmail.com"
    scanner_vision_model: str = "gemini-4-hydrogen-low"
    scanner_ocr_use_ai: bool = True
    scanner_auto_deskew: bool = True
    scanner_timeout: float = 20.0

    @field_validator("scanner_vision_model", mode="before")
    @classmethod
    def _normalize_scanner_vision_model(cls, v: object) -> str:
        return normalize_scanner_vision_model(None if v is None else str(v))

    # VNeID SMS OTP Webhook (iPhone Shortcuts -> Arm/Wait & Orphan Intrusion Alarm)
    vneid_otp_webhook_key: str = ""
    vneid_otp_default_ttl_seconds: int = 180

    # Zalo Web Bridge qua Chrome tren MacBook Pro (SSH + osascript, khong trich xuat cookie/token)
    zalo_enabled: bool = True
    zalo_mac_host: str = "192.168.30.77"
    zalo_mac_user: str = "macbookpro"
    zalo_ssh_key_path: str = "/home/ksp/.ssh/id_rsa_inut"
    zalo_ssh_timeout: int = 30
    zalo_allowed_hosts: str = "192.168.30.77,macbookpro,macbook"
    zalo_allowed_thread_ids: str = ""
    zalo_min_send_interval_seconds: float = 2.0
    zalo_max_sends_per_minute: int = 12
    zalo_max_file_bytes: int = 15 * 1024 * 1024

    # Luu tru
    data_dir: str = "./backend/data"

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = REPO_ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        try:
            p.chmod(0o700)
        except OSError:
            pass
        return p

    @property
    def trust_path(self) -> Path:
        return REPO_ROOT / "backend" / "app" / "trust"

    @property
    def default_logo_path(self) -> Path:
        return REPO_ROOT / "backend" / "app" / "assets" / "logo.png"

    @property
    def logo_path(self) -> Path:
        """Logo dang dung: uu tien logo do admin tai len, neu khong dung mac dinh."""
        uploaded = self.data_path / "logo.png"
        return uploaded if uploaded.exists() else self.default_logo_path

    def effective_jwt_secret(self) -> str:
        """Bi mat ky JWT thuc su dung. Neu con de MAC DINH (cong khai trong repo),
        tu sinh mot secret ngau nhien manh va luu lai — dong lo hong gia mao token
        role=admin ngay ca khi nguoi dung chua cau hinh JWT_SECRET.
        """
        if "change-me" not in self.jwt_secret and len(self.jwt_secret) >= 24:
            return self.jwt_secret
        keyfile = self.data_path / "jwt_secret.key"
        if keyfile.exists():
            return keyfile.read_text().strip()
        import secrets

        s = secrets.token_urlsafe(48)
        keyfile.write_text(s)
        keyfile.chmod(0o600)
        return s

    @property
    def using_default_secrets(self) -> bool:
        """True neu con dung mat khau/bi mat yeu hoac chua cau hinh (de canh bao tren UI)."""
        # JWT secret duoc tu sinh (effective_jwt_secret) nen khong tinh vao day.
        import hashlib

        _legacy_weak_hashes = {
            "e7a3478b8144fb5318fb51d1bd5b28c5c19973240f194b49a9c8e6cf7e59326a",
            "8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92",
        }
        adm_hash = hashlib.sha256(self.app_admin_password.encode("utf-8")).hexdigest() if self.app_admin_password else ""
        agt_hash = hashlib.sha256(self.agent_admin_password.encode("utf-8")).hexdigest() if self.agent_admin_password else ""
        return (
            not self.app_admin_password
            or len(self.app_admin_password) < 10
            or not self.agent_admin_password
            or adm_hash in _legacy_weak_hashes
            or agt_hash in _legacy_weak_hashes
            or "change-me" in self.app_admin_password.lower()
            or "change-me" in self.agent_admin_password.lower()
        )


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    # Ap override cau hinh dong (AI/NAS) tu DB len tren gia tri .env.
    # Import tre de tranh vong lap (settings_store -> db -> config).
    try:
        from . import settings_store

        settings_store.apply_overrides(s)
    except Exception:
        pass
    return s
