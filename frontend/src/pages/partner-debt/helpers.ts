import type { StatusBadgeTone } from "../../components/ui";

export function fmtVnd(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "0\u00A0đ";
  return `${Math.round(val).toLocaleString("vi-VN")}\u00A0đ`;
}

export function fmtNum(val: number | null | undefined): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "0";
  return Math.round(val).toLocaleString("vi-VN");
}

export function fmtDateVn(iso: string | null | undefined): string {
  const s = (iso || "").trim();
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return s || "—";
  return `${m[3]}/${m[2]}/${m[1]}`;
}

export const LEDGER_LABELS: Record<"all" | "ar_131" | "ap_331", string> = {
  all: "Tất cả sổ (131 & 331)",
  ar_131: "TK 131 · Phải thu khách hàng",
  ap_331: "TK 331 · Phải trả người bán",
};

export const TX_CATEGORY_LABELS: Record<string, string> = {
  unclassified: "Chưa phân loại / Chờ khớp MST",
  partner_ar: "Thu tiền khách hàng (TK 131)",
  partner_refund_out: "Hoàn tiền thừa cho khách (TK 131)",
  partner_ap: "Chi trả nhà cung cấp (TK 331)",
  partner_refund_in: "NCC hoàn tiền lại (TK 331)",
  internal_transfer: "Chuyển khoản nội bộ / Giám đốc / Nhầm",
  term_deposit: "Tiền gửi có kỳ hạn / Quỹ dự phòng",
  tax_customs: "Nộp thuế / Hải quan / BHXH / CĐ",
  payroll: "Chi lương / Thưởng",
  card_refund: "Hoàn tiền thẻ / Lệnh gốc",
  bank_fee: "Phí & VAT ngân hàng",
  bank_interest: "Lãi tiền gửi ngân hàng",
  director_loan: "Vay / Hoàn ứng giám đốc",
  other_expense: "Chi phí khác ngoài đối tác",
};

export const MANUAL_KIND_LABELS: Record<string, string> = {
  cash_receipt: "Thu tiền mặt / Bù trừ ngoài sao kê",
  cash_payment: "Chi tiền mặt trả NCC",
  offset_131_331: "Bù trừ công nợ 131 ↔ 331",
  adjustment_debit: "Điều chỉnh tăng Nợ",
  adjustment_credit: "Điều chỉnh tăng Có",
};

export function debtStatusBadge(
  ledgerType: "ar_131" | "ap_331",
  status: "owing" | "credit" | "settled" | string,
): { label: string; tone: StatusBadgeTone } {
  if (status === "settled") {
    return { label: "Đã tất toán", tone: "success" };
  }
  if (ledgerType === "ar_131") {
    if (status === "owing") return { label: "Khách còn nợ", tone: "warning" };
    return { label: "Khách trả dư / Ứng trước", tone: "info" };
  }
  if (status === "owing") return { label: "INUT còn nợ NCC", tone: "danger" };
  return { label: "INUT trả trước NCC", tone: "brand" };
}

export function txCategoryTone(category: string): StatusBadgeTone {
  if (category === "partner_ar" || category === "partner_refund_in") return "success";
  if (category === "partner_ap" || category === "partner_refund_out") return "brand";
  if (category === "unclassified") return "danger";
  if (category === "tax_customs" || category === "payroll") return "warning";
  return "neutral";
}

export function openingBasisLabel(basis: string, anchorDate: string): string {
  const vn = fmtDateVn(anchorDate);
  if (basis === "locked_anchor") return `Chốt sổ tại ${vn}`;
  if (basis === "auto_from_statements_start") return `Lũy kế từ sao kê ${vn}`;
  if (basis === "all_history") return "Toàn bộ lịch sử";
  if (basis === "custom_history_from") return `Lũy kế từ ${vn}`;
  return "Chưa có sao kê";
}
