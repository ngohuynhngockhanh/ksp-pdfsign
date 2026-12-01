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
  payroll: "Chi lương / Thưởng HĐLĐ (TK 334)",
  payroll_refund: "Hoàn trả lương chuyển nhầm (TK 334)",
  piecework: "Thanh toán HĐ Giao khoán / Cá nhân",
  personal_sale_ar: "Thu tiền HĐ Mua bán cá nhân",
  card_payment: "Chi tiêu thẻ doanh nghiệp (POS / Internet)",
  card_refund: "Hoàn tiền giao dịch thẻ",
  import_payment: "Thanh toán nhập khẩu ngoại tệ (TT / USD)",
  bank_fee: "Phí & VAT ngân hàng",
  bank_interest: "Lãi tiền gửi ngân hàng",
  director_loan: "Vay / Hoàn ứng giám đốc",
  other_expense: "Chi phí khác ngoài đối tác",
};

export const TX_CATEGORY_SHORT_LABELS: Record<string, string> = {
  unclassified: "Chưa khớp MST",
  partner_ar: "Thu KH (131)",
  partner_refund_out: "Hoàn KH (131)",
  partner_ap: "Chi NCC (331)",
  partner_refund_in: "NCC hoàn (331)",
  internal_transfer: "Nội bộ",
  term_deposit: "Tiền gửi kỳ hạn",
  tax_customs: "Thuế / HQ / BH",
  payroll: "Lương HĐLĐ (334)",
  payroll_refund: "Hoàn lương nhầm",
  piecework: "HĐ Giao khoán",
  personal_sale_ar: "Thu bán cá nhân",
  card_payment: "Chi thẻ POS/Net",
  card_refund: "Hoàn thẻ",
  import_payment: "TT Nhập khẩu",
  bank_fee: "Phí ngân hàng",
  bank_interest: "Lãi tiền gửi",
  director_loan: "Vay / HƯ GĐ",
  other_expense: "Chi phí khác",
};

export const MANUAL_KIND_LABELS: Record<string, string> = {
  cash_receipt: "Thu tiền mặt / Bù trừ ngoài sao kê",
  cash_payment: "Chi tiền mặt trả NCC",
  offset_131_331: "Bù trừ công nợ 131 ↔ 331",
  adjustment_debit: "Điều chỉnh tăng Nợ",
  adjustment_credit: "Điều chỉnh tăng Có",
};

export type DebtHeroTone = "owing-ar" | "owing-ap" | "credit-ar" | "credit-ap" | "settled";

export function debtStatusBadge(
  ledgerType: "ar_131" | "ap_331",
  status: "owing" | "credit" | "settled" | string,
): { label: string; tone: StatusBadgeTone; amtClass: string; heroTone: DebtHeroTone } {
  if (status === "settled") {
    return {
      label: "Đã tất toán",
      tone: "success",
      amtClass: "pd-amt--success",
      heroTone: "settled",
    };
  }
  if (ledgerType === "ar_131") {
    if (status === "owing") {
      return {
        label: "Khách còn nợ",
        tone: "warning",
        amtClass: "pd-amt--warning",
        heroTone: "owing-ar",
      };
    }
    return {
      label: "Khách trả dư",
      tone: "info",
      amtClass: "pd-amt--info",
      heroTone: "credit-ar",
    };
  }
  if (status === "owing") {
    return {
      label: "INUT còn nợ NCC",
      tone: "danger",
      amtClass: "pd-amt--danger",
      heroTone: "owing-ap",
    };
  }
  return {
    label: "Trả trước NCC",
    tone: "brand",
    amtClass: "pd-amt--brand",
    heroTone: "credit-ap",
  };
}

export function debtClosingAmtClass(ledgerType: "ar_131" | "ap_331", amount: number): string {
  if (amount > 0) {
    return ledgerType === "ap_331" ? "pd-amt--danger" : "pd-amt--warning";
  }
  if (amount < 0) {
    return ledgerType === "ar_131" ? "pd-amt--info" : "pd-amt--brand";
  }
  return "pd-amt--success";
}

export function txCategoryTone(category: string): StatusBadgeTone {
  if (
    category === "partner_ar" ||
    category === "partner_refund_in" ||
    category === "payroll_refund" ||
    category === "card_refund" ||
    category === "personal_sale_ar"
  ) {
    return "success";
  }
  if (
    category === "partner_ap" ||
    category === "partner_refund_out" ||
    category === "piecework" ||
    category === "import_payment"
  ) {
    return "brand";
  }
  if (category === "card_payment") return "info";
  if (category === "unclassified") return "danger";
  if (category === "tax_customs" || category === "payroll") return "warning";
  return "neutral";
}

export function txCategoryShortLabel(category: string): string {
  return TX_CATEGORY_SHORT_LABELS[category] || TX_CATEGORY_LABELS[category] || category;
}

export function openingBasisLabel(basis: string, anchorDate: string): string {
  const vn = fmtDateVn(anchorDate);
  if (basis === "locked_anchor") return `Chốt sổ tại ${vn}`;
  if (basis === "auto_from_statements_start") return `Lũy kế từ sao kê ${vn}`;
  if (basis === "all_history") return "Toàn bộ lịch sử";
  if (basis === "custom_history_from") return `Lũy kế từ ${vn}`;
  return "Chưa có sao kê";
}

export function openingBasisShort(basis: string, anchorDate: string): string {
  const vn = fmtDateVn(anchorDate);
  if (basis === "locked_anchor") return `Chốt ${vn}`;
  if (basis === "auto_from_statements_start") return `Từ SK ${vn}`;
  if (basis === "all_history") return "Toàn lịch sử";
  if (basis === "custom_history_from") return `Từ ${vn}`;
  return "Chưa có SK";
}
