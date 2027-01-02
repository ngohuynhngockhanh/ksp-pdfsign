import type { WebLeadStatus } from "../../api";
import type { IconName, StatusBadgeTone } from "../../components/ui";

export const WEB_VAT_RATE = 10;

export const STATUS_META: Record<
  WebLeadStatus,
  { label: string; tone: StatusBadgeTone; icon: IconName }
> = {
  new: { label: "Mới", tone: "info", icon: "sparkles" },
  contacted: { label: "Đã liên hệ", tone: "warning", icon: "phone" },
  quoted: { label: "Đã báo giá", tone: "brand", icon: "file-text" },
  won: { label: "Chốt đơn", tone: "success", icon: "check-circle" },
  lost: { label: "Hủy", tone: "neutral", icon: "ban" },
};

export const STATUS_ORDER: WebLeadStatus[] = [
  "new",
  "contacted",
  "quoted",
  "won",
  "lost",
];

export const PRODUCT_OPTIONS = [
  { value: "", label: "Tất cả sản phẩm" },
  { value: "datalogger", label: "iNut Datalogger" },
  { value: "rs485", label: "iNut RS485 Gateway" },
] as const;

export const DAY_OPTIONS = [7, 30, 90] as const;

export const CANONICAL_SKUS: ReadonlyArray<{
  sku: string;
  productKey: string;
  label: string;
  retailPriceVnd: number | null;
  contactForPrice?: boolean;
}> = [
  {
    sku: "INUT-SC-DL10",
    productKey: "datalogger",
    label: "Data Logger V1 (Giá liên hệ)",
    retailPriceVnd: null,
    contactForPrice: true,
  },
  {
    sku: "INUT-SC-DL11",
    productKey: "datalogger",
    label: "Data Logger V1.1 (Phổ biến)",
    retailPriceVnd: 6_525_000,
  },
  {
    sku: "INUT-SC-DL20",
    productKey: "datalogger",
    label: "Data Logger V2 (Cao cấp)",
    retailPriceVnd: 9_135_000,
  },
  {
    sku: "INUT-SC-R4WF",
    productKey: "rs485",
    label: "RS485 Gateway WiFi",
    retailPriceVnd: 2_350_000,
  },
  {
    sku: "INUT-SC-R4WF4G",
    productKey: "rs485",
    label: "RS485 Gateway WiFi + 4G",
    retailPriceVnd: 3_295_000,
  },
];

export const CHANNEL_META: Record<
  string,
  { label: string; subtitle: string; tone: StatusBadgeTone; icon: IconName }
> = {
  youtube: {
    label: "YouTube",
    subtitle: "Video & liên kết mô tả YouTube",
    tone: "danger",
    icon: "video",
  },
  google_ads: {
    label: "Google Ads",
    subtitle: "Quảng cáo Google / GCLID",
    tone: "warning",
    icon: "megaphone",
  },
  google_organic: {
    label: "Google Organic",
    subtitle: "Tìm kiếm tự nhiên Google",
    tone: "success",
    icon: "search",
  },
  ai_search: {
    label: "AI Search / ChatGPT",
    subtitle: "ChatGPT, Perplexity, Claude, Gemini",
    tone: "brand",
    icon: "sparkles",
  },
  facebook_paid: {
    label: "Facebook Ads",
    subtitle: "Quảng cáo Facebook / Meta",
    tone: "info",
    icon: "megaphone",
  },
  facebook: {
    label: "Facebook Organic",
    subtitle: "Bài đăng & giới thiệu Facebook",
    tone: "info",
    icon: "share",
  },
  zalo: {
    label: "Zalo",
    subtitle: "Zalo OA / tin nhắn Zalo",
    tone: "brand",
    icon: "message-square",
  },
  referral: {
    label: "Referral",
    subtitle: "Liên kết từ website bên ngoài",
    tone: "neutral",
    icon: "external-link",
  },
  direct: {
    label: "Trực tiếp (Direct)",
    subtitle: "Nhập URL trực tiếp / không có referrer",
    tone: "neutral",
    icon: "compass",
  },
};

export const SECTION_META: Record<
  string,
  { label: string; pathHint: string; tone: StatusBadgeTone; icon: IconName }
> = {
  home: {
    label: "Trang chủ",
    pathHint: "/",
    tone: "neutral",
    icon: "home",
  },
  landing_datalogger: {
    label: "Landing Datalogger",
    pathHint: "/solutions/p/datalogger-cong-nghiep",
    tone: "brand",
    icon: "cpu",
  },
  landing_rs485: {
    label: "Landing RS485",
    pathHint: "/solutions/p/rs485-gateway",
    tone: "info",
    icon: "radio",
  },
  smartcity: {
    label: "Smartcity",
    pathHint: "/smartcity",
    tone: "brand",
    icon: "building-2",
  },
  solutions: {
    label: "Giải pháp khác",
    pathHint: "/solutions/*",
    tone: "info",
    icon: "layers",
  },
  news: {
    label: "Tin tức & Bài viết",
    pathHint: "/news/*",
    tone: "success",
    icon: "book-open",
  },
  tour: {
    label: "Tour 3D",
    pathHint: "/tour/*",
    tone: "warning",
    icon: "compass",
  },
  lab: {
    label: "Lab & Demo",
    pathHint: "/lab/*",
    tone: "info",
    icon: "activity",
  },
  platform: {
    label: "Nền tảng iNut",
    pathHint: "/platform/*",
    tone: "brand",
    icon: "layout-dashboard",
  },
  case_studies: {
    label: "Dự án thực tế",
    pathHint: "/case-studies/*",
    tone: "success",
    icon: "briefcase",
  },
  resources: {
    label: "Tài liệu & Tài nguyên",
    pathHint: "/resources/*",
    tone: "neutral",
    icon: "folder-open",
  },
  contact: {
    label: "Liên hệ",
    pathHint: "/contact/*",
    tone: "warning",
    icon: "phone",
  },
  trust_partners: {
    label: "Đối tác & Tin cậy",
    pathHint: "/partners, /trust",
    tone: "neutral",
    icon: "shield-check",
  },
  other: {
    label: "Trang khác",
    pathHint: "Khác",
    tone: "neutral",
    icon: "globe",
  },
};

export function resolveChannelMeta(channel: string) {
  return (
    CHANNEL_META[channel] ?? {
      label: channel || "Khác",
      subtitle: "",
      tone: "neutral" as StatusBadgeTone,
      icon: "globe" as IconName,
    }
  );
}

export function resolveSectionMeta(section: string) {
  return (
    SECTION_META[section] ?? {
      label: section || "Trang khác",
      pathHint: "",
      tone: "neutral" as StatusBadgeTone,
      icon: "globe" as IconName,
    }
  );
}

export const EVENT_META: Record<
  string,
  { icon: IconName; label: string; tone: StatusBadgeTone }
> = {
  pageview: { icon: "globe", label: "Xem trang", tone: "neutral" },
  view_price: { icon: "dollar-sign", label: "Xem bảng giá (#price)", tone: "warning" },
  select_sku: { icon: "package", label: "Chọn model SKU", tone: "info" },
  apply_coupon: { icon: "tag", label: "Áp mã ưu đãi", tone: "brand" },
  click_call: { icon: "phone", label: "Bấm nút Gọi", tone: "success" },
  click_zalo: { icon: "message-square", label: "Bấm nút Zalo", tone: "brand" },
  submit_lead: { icon: "file-text", label: "Gửi form nhận báo giá", tone: "success" },
};

export interface SkuDemandRow {
  sku: string;
  label: string;
  productKey: string;
  retailPriceVnd?: number | null;
  contactForPrice?: boolean;
  selects: number;
  leads: number;
  totalQuantity: number;
  estimatedRevenue: number;
}

export function fmtVnd(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value) || value <= 0) return "—";
  return `${Math.round(value).toLocaleString("vi-VN")} đ`;
}

export function fmtLeadPrice(
  value: number | null | undefined,
  sku?: string | null,
): string {
  if (value != null && Number.isFinite(value) && value > 0) {
    return fmtVnd(value);
  }
  const normSku = (sku || "").trim().toUpperCase();
  const spec = CANONICAL_SKUS.find((item) => item.sku === normSku);
  if (spec?.contactForPrice) {
    return "Giá liên hệ";
  }
  return "—";
}

export function fmtPct(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "0.0%";
  return `${value.toFixed(1)}%`;
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function phoneDigits(phone: string | null | undefined): string {
  const digits = (phone || "").replace(/\D/g, "");
  if (digits.startsWith("84") && digits.length >= 10) {
    return `0${digits.slice(2)}`;
  }
  return digits;
}

export function zaloUrl(phone: string | null | undefined): string | null {
  const d = phoneDigits(phone);
  return d.length >= 8 ? `https://zalo.me/${d}` : null;
}

export function extractAiAnswerText(raw: unknown): string {
  if (!raw) return "";
  if (typeof raw === "string") return raw;
  let current: unknown = raw;
  for (let i = 0; i < 3; i += 1) {
    if (!current || typeof current !== "object") break;
    const obj = current as Record<string, unknown>;
    if (typeof obj.answer === "string") return obj.answer;
    if (typeof obj.text === "string") return obj.text;
    current = obj.answer;
  }
  return "";
}

export function resolveLeadStatus(status: string | undefined): WebLeadStatus {
  if (status && status in STATUS_META) {
    return status as WebLeadStatus;
  }
  return "new";
}
