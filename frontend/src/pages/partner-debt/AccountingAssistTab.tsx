import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  type AccountingPaymentTimingResp,
  type MisaReconcileFinding,
  type MisaReconcileResp,
  type PaymentTimingInvoiceItem,
} from "../../api";
import {
  AppButton,
  AppIcon,
  AppModal,
  EmptyState,
  InlineAlert,
  KpiStrip,
  SectionCard,
  StatusBadge,
  type StatusBadgeTone,
} from "../../components/ui";
import { fmtDateVn, fmtVnd } from "./helpers";

interface AccountingAssistTabProps {
  fromDate: string;
  toDate: string;
  onOpenPartner: (mst: string, ledgerType: "ar_131" | "ap_331") => void;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
  onBadgeCountChange?: (count: number) => void;
}

type TimingFilter =
  | "actionable"
  | "late_needs_contract"
  | "weekend_cutoff_ok"
  | "unpaid_ge5m"
  | "all_ge5m"
  | "cash_under5m";

type MisaFilter =
  | "issues"
  | "misa_error"
  | "cash_settled"
  | "after_and_fx"
  | "needs_confirmation"
  | "all";

function complianceBadge(status: PaymentTimingInvoiceItem["compliance_status"]): {
  label: string;
  tone: StatusBadgeTone;
} {
  switch (status) {
    case "late_needs_contract":
      return { label: "Cần HĐ trả chậm", tone: "danger" };
    case "late_over_contract_term":
      return { label: "Trễ vượt hạn HĐ", tone: "danger" };
    case "cash_violation_ge5m":
      return { label: "Rủi ro TM ≥ 5tr", tone: "danger" };
    case "unpaid_ge5m":
      return { label: "Chưa thấy CK ≥ 5tr", tone: "warning" };
    case "weekend_cutoff_ok":
      return { label: "Bấm CK cùng ngày (T7/CN/tối)", tone: "info" };
    case "unpaid_ge5m_with_contract":
      return { label: "Chờ CK (đã có HĐ)", tone: "info" };
    case "late_compliant":
      return { label: "Trả chậm · Đã có HĐ", tone: "success" };
    case "ok_same_day_or_prepaid":
      return { label: "CK trước / cùng ngày", tone: "success" };
    case "cash_ok_under5m":
      return { label: "Tiền mặt < 5tr (hợp lệ)", tone: "info" };
    case "unpaid_under5m":
      return { label: "< 5tr chưa khớp", tone: "warning" };
    case "exempt":
      return { label: "Đã xử lý / Miễn", tone: "neutral" };
    default:
      return { label: status, tone: "neutral" };
  }
}

export function AccountingAssistTab({
  fromDate,
  toDate,
  onOpenPartner,
  onNotify,
  onBadgeCountChange,
}: AccountingAssistTabProps) {
  const [timing, setTiming] = useState<AccountingPaymentTimingResp | null>(null);
  const [timingLoading, setTimingLoading] = useState(false);
  const [timingFilter, setTimingFilter] = useState<TimingFilter>("actionable");
  const [timingQuery, setTimingQuery] = useState("");

  // Agreement modal
  const [editItem, setEditItem] = useState<PaymentTimingInvoiceItem | null>(null);
  const [agStatus, setAgStatus] = useState<"needed" | "has_contract" | "weekend_cutoff_ok" | "exempt">("has_contract");
  const [agNumber, setAgNumber] = useState("");
  const [agDate, setAgDate] = useState("");
  const [agDays, setAgDays] = useState("7");
  const [agDue, setAgDue] = useState("");
  const [agDocId, setAgDocId] = useState("");
  const [agNote, setAgNote] = useState("");
  const [agSaving, setAgSaving] = useState(false);

  // MISA upload & reconciliation
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [misaFiles, setMisaFiles] = useState<File[]>([]);
  const [misaLoading, setMisaLoading] = useState(false);
  const [misaDownloading, setMisaDownloading] = useState(false);
  const [misaResp, setMisaResp] = useState<MisaReconcileResp | null>(null);
  const [misaFilter, setMisaFilter] = useState<MisaFilter>("issues");
  const [showReply, setShowReply] = useState(false);

  const loadTiming = useCallback(async () => {
    setTimingLoading(true);
    try {
      const resp = await api.accountingPaymentTiming({
        from_date: fromDate,
        to_date: toDate,
        include_under_threshold: true,
      });
      setTiming(resp);
      onBadgeCountChange?.(
        resp.kpi.late_needs_contract_count + resp.kpi.cash_violation_count,
      );
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setTimingLoading(false);
    }
  }, [fromDate, toDate, onBadgeCountChange, onNotify]);

  useEffect(() => {
    loadTiming();
  }, [loadTiming]);

  const openAgreementModal = (item: PaymentTimingInvoiceItem) => {
    setEditItem(item);
    const ag = item.agreement;
    setAgStatus(ag?.agreement_status || "has_contract");
    setAgNumber(ag?.contract_number || "");
    setAgDate(ag?.contract_date || item.invoice_date);
    setAgDays(String(ag?.agreed_term_days || Math.max(7, item.days_late_txn + 3)));
    setAgDue(ag?.agreed_due_date || "");
    setAgDocId(ag?.doc_id || "");
    setAgNote(ag?.note || "");
  };

  const handleSaveAgreement = async () => {
    if (!editItem) return;
    setAgSaving(true);
    try {
      await api.accountingUpsertAgreement(editItem.purchase_id, {
        agreement_status: agStatus,
        contract_number: agNumber.trim(),
        contract_date: agDate.trim(),
        agreed_term_days: Math.max(0, Number.parseInt(agDays, 10) || 0),
        agreed_due_date: agDue.trim(),
        doc_id: agDocId.trim(),
        note: agNote.trim(),
      });
      onNotify(`Đã lưu thỏa thuận trả chậm cho HĐ ${editItem.ref_code}`, "success");
      setEditItem(null);
      await loadTiming();
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setAgSaving(false);
    }
  };

  const handleDeleteAgreement = async () => {
    if (!editItem || !editItem.agreement) return;
    setAgSaving(true);
    try {
      await api.accountingDeleteAgreement(editItem.purchase_id);
      onNotify(`Đã gỡ thông tin HĐ trả chậm của HĐ ${editItem.ref_code}`, "success");
      setEditItem(null);
      await loadTiming();
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setAgSaving(false);
    }
  };

  const filteredTiming = useMemo(() => {
    if (!timing) return [];
    const q = timingQuery.trim().toLowerCase();
    return timing.items.filter((it) => {
      if (q) {
        const hay = `${it.partner_name} ${it.partner_mst_display} ${it.ref_code} ${it.invoice_date_vn}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      switch (timingFilter) {
        case "actionable":
          return (
            it.compliance_status === "late_needs_contract" ||
            it.compliance_status === "late_over_contract_term" ||
            it.compliance_status === "cash_violation_ge5m" ||
            it.compliance_status === "unpaid_ge5m" ||
            it.compliance_status === "weekend_cutoff_ok"
          );
        case "late_needs_contract":
          return (
            it.compliance_status === "late_needs_contract" ||
            it.compliance_status === "late_over_contract_term" ||
            it.compliance_status === "late_compliant"
          );
        case "weekend_cutoff_ok":
          return it.compliance_status === "weekend_cutoff_ok";
        case "unpaid_ge5m":
          return (
            it.compliance_status === "unpaid_ge5m" ||
            it.compliance_status === "unpaid_ge5m_with_contract"
          );
        case "all_ge5m":
          return it.requires_noncash;
        case "cash_under5m":
          return it.compliance_status === "cash_ok_under5m" || it.compliance_status === "unpaid_under5m";
        default:
          return true;
      }
    });
  }, [timing, timingFilter, timingQuery]);

  const handleRunMisaReconcile = async (selectedFiles?: File[]) => {
    const list = selectedFiles ?? misaFiles;
    if (!list.length) {
      onNotify("Vui lòng chọn ít nhất 1 file Excel công nợ MISA (.xlsx)", "danger");
      return;
    }
    setMisaLoading(true);
    try {
      const resp = await api.accountingReconcileMisa(list);
      setMisaResp(resp);
      setMisaFilter("issues");
      onNotify(
        `Đã đối chiếu ${resp.uploaded_files.length} file MISA (${resp.kpi.total_partners} đối tác): phát hiện ${resp.kpi.misa_error_count} lỗi MISA, ${resp.kpi.cash_settled_count} đối tác tiền mặt < 5tr.`,
        "success",
      );
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setMisaLoading(false);
    }
  };

  const handleDownloadAnnotated = async () => {
    if (!misaFiles.length) return;
    setMisaDownloading(true);
    try {
      const { blob, filename } = await api.accountingDownloadAnnotatedMisa(misaFiles);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      onNotify(`Đã tải bộ file Excel đã ghi chú: ${filename}`, "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setMisaDownloading(false);
    }
  };

  const handleCopyReply = async () => {
    if (!misaResp?.reply_message) return;
    try {
      await navigator.clipboard.writeText(misaResp.reply_message);
      onNotify("Đã copy tin nhắn đối chiếu gửi Kế toán!", "success");
    } catch {
      onNotify("Trình duyệt chặn copy tự động — hãy bấm Mở xem tin nhắn để copy tay.", "danger");
    }
  };

  const filteredMisaFindings = useMemo(() => {
    if (!misaResp) return [];
    return misaResp.findings.filter((f: MisaReconcileFinding) => {
      switch (misaFilter) {
        case "issues":
          return f.category !== "matched_zero";
        case "misa_error":
          return f.category === "misa_misposted_partner" || f.category === "misa_missed_bank_tx";
        case "cash_settled":
          return f.category === "cash_settled";
        case "after_and_fx":
          return f.category === "settled_after_period" || f.category === "foreign_fx_or_transit";
        case "needs_confirmation":
          return f.category === "needs_confirmation" || f.category === "rounding";
        default:
          return true;
      }
    });
  }, [misaResp, misaFilter]);

  const kpi = timing?.kpi;
  const exportUrl = api.accountingPaymentTimingExportUrl({
    from_date: fromDate,
    to_date: toDate,
  });

  return (
    <div className="ui-stack--md">
      <InlineAlert tone="info" title="Tóm tắt quy định thuế Kế toán đang yêu cầu (NĐ 181/2025 · NĐ 320/2025 · NĐ 144/2026)">
        <ul style={{ margin: "4px 0 0 18px", padding: 0, lineHeight: 1.55 }}>
          <li>
            <strong>Ngưỡng 5 triệu đồng:</strong> Mọi hóa đơn mua vào <strong>≥ 5.000.000 đ</strong> (hoặc mua nhiều lần trong cùng 1 ngày của cùng 1 NCC tổng ≥ 5 triệu) bắt buộc <strong>chuyển khoản không dùng tiền mặt</strong> mới được khấu trừ GTGT và tính chi phí TNDN.
          </li>
          <li>
            <strong>Trả chậm sau ngày hóa đơn:</strong> Nếu ngày CK <em>sau</em> ngày hóa đơn (với HĐ ≥ 5 triệu), bắt buộc có <strong>Hợp đồng / Đơn đặt hàng / Thỏa thuận trả chậm</strong> ghi rõ thời hạn thanh toán, và ngày CK phải nằm trong hạn đó.
          </li>
          <li>
            <strong>Hóa đơn &lt; 5 triệu:</strong> Được phép thu/chi bằng <strong>tiền mặt</strong> bình thường — chỉ cần đối chiếu &amp; note lại gửi Kế toán hạch toán tất toán sổ 331/131.
          </li>
        </ul>
      </InlineAlert>

      {/* SECTION 1: MISA EXCEL UPLOAD & AUTO-RECONCILIATION */}
      <SectionCard
        title="1. Đối chiếu File Excel Công nợ MISA Kế toán gửi (331 & 131)"
        subtitle="Tải lên 1–4 file Excel MISA (Tổng hợp / Chi tiết 331 & 131). Hệ thống tự bắt lỗi Kế toán sót sao kê / nhầm đối tượng, tách sẵn khoản Tiền mặt < 5tr và xuất lại bộ Excel đã ghi chú."
        actions={
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx"
              multiple
              style={{ display: "none" }}
              onChange={(e) => {
                const picked = Array.from(e.target.files || []);
                if (picked.length) {
                  setMisaFiles(picked);
                  void handleRunMisaReconcile(picked);
                }
                e.currentTarget.value = "";
              }}
            />
            <AppButton
              size="sm"
              variant="primary"
              leftIcon="cloud-upload"
              loading={misaLoading}
              onClick={() => fileInputRef.current?.click()}
            >
              Tải file Excel MISA (.xlsx)
            </AppButton>
            {misaResp && (
              <>
                <AppButton
                  size="sm"
                  variant="secondary"
                  leftIcon="cloud-download"
                  loading={misaDownloading}
                  onClick={handleDownloadAnnotated}
                >
                  Tải bộ Excel đã ghi chú
                </AppButton>
                <AppButton
                  size="sm"
                  variant="secondary"
                  leftIcon="clipboard-check"
                  onClick={handleCopyReply}
                >
                  Copy tin nhắn gửi KT
                </AppButton>
                <AppButton
                  size="sm"
                  variant="ghost"
                  leftIcon="message-square"
                  onClick={() => setShowReply((v) => !v)}
                >
                  {showReply ? "Ẩn tin nhắn" : "Xem tin nhắn"}
                </AppButton>
              </>
            )}
          </div>
        }
      >
        {!misaResp ? (
          <EmptyState
            icon="file-spreadsheet"
            title="Chưa nạp file Excel công nợ MISA"
            description="Chọn cùng lúc 4 file MISA kế toán vừa gửi (TONG_HOP / CHI_TIET 331 & 131) để hệ thống tự đối chiếu với sao kê Techcombank, sổ tiền mặt < 5tr và hóa đơn iHOADON."
            action={
              <AppButton
                size="sm"
                variant="primary"
                leftIcon="cloud-upload"
                loading={misaLoading}
                onClick={() => fileInputRef.current?.click()}
              >
                Chọn 1–4 file Excel MISA
              </AppButton>
            }
          />
        ) : (
          <div className="ui-stack--sm">
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", fontSize: 13 }}>
              <StatusBadge tone="brand">
                Kỳ MISA: {fmtDateVn(misaResp.period_from)} – {fmtDateVn(misaResp.period_to)}
              </StatusBadge>
              {misaResp.uploaded_files.map((uf) => (
                <StatusBadge key={uf.filename} tone="neutral">
                  {uf.ledger_type === "ap_331" ? "331" : "131"} · {uf.report_kind === "tong_hop" ? "Tổng hợp" : "Chi tiết"} ({uf.partner_count})
                </StatusBadge>
              ))}
            </div>

            <KpiStrip
              columns={4}
              items={[
                {
                  label: "Lỗi MISA (Sót CK / Nhầm mã)",
                  value: String(misaResp.kpi.misa_error_count),
                  sub: `${misaResp.kpi.misa_missed_bank_count} sót CK · ${misaResp.kpi.misa_misposted_count} nhầm đối tượng`,
                  icon: "alert-triangle",
                  tone: misaResp.kpi.misa_error_count > 0 ? "danger" : "success",
                  active: misaFilter === "misa_error",
                  onClick: () => setMisaFilter(misaFilter === "misa_error" ? "issues" : "misa_error"),
                },
                {
                  label: "Thu/Chi Tiền mặt (< 5tr)",
                  value: `${misaResp.kpi.cash_settled_count} đối tác`,
                  sub: fmtVnd(misaResp.kpi.cash_settled_amount),
                  icon: "banknote",
                  tone: "info",
                  active: misaFilter === "cash_settled",
                  onClick: () => setMisaFilter(misaFilter === "cash_settled" ? "issues" : "cash_settled"),
                },
                {
                  label: "Đã CK Q4 & Nhập khẩu",
                  value: String(misaResp.kpi.settled_after_period_count + misaResp.kpi.foreign_fx_count),
                  sub: `${misaResp.kpi.settled_after_period_count} CK sau kỳ · ${misaResp.kpi.foreign_fx_count} NCC nước ngoài`,
                  icon: "check-circle",
                  tone: "brand",
                  active: misaFilter === "after_and_fx",
                  onClick: () => setMisaFilter(misaFilter === "after_and_fx" ? "issues" : "after_and_fx"),
                },
                {
                  label: "Cần GĐ xác nhận",
                  value: String(misaResp.kpi.needs_confirmation_count),
                  sub: `Đã khớp 0đ: ${misaResp.kpi.matched_zero_count}`,
                  icon: "help-circle",
                  tone: misaResp.kpi.needs_confirmation_count > 0 ? "warning" : "success",
                  active: misaFilter === "needs_confirmation",
                  onClick: () => setMisaFilter(misaFilter === "needs_confirmation" ? "issues" : "needs_confirmation"),
                },
              ]}
            />

            {showReply && (
              <div style={{ background: "var(--surface-2, #f8fafc)", border: "1px solid var(--border, #e2e8f0)", borderRadius: 10, padding: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <strong style={{ fontSize: 13 }}>Tin nhắn copy gửi Zalo / Email cho Kế toán</strong>
                  <AppButton size="sm" variant="secondary" leftIcon="clipboard-check" onClick={handleCopyReply}>
                    Copy
                  </AppButton>
                </div>
                <textarea
                  readOnly
                  value={misaResp.reply_message}
                  rows={12}
                  style={{ width: "100%", fontFamily: "inherit", fontSize: 13, lineHeight: 1.5, padding: 10, borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
                />
              </div>
            )}

            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {(
                [
                  ["issues", `Cần xem (${misaResp.findings.filter((x) => x.category !== "matched_zero").length})`],
                  ["misa_error", `Lỗi MISA (${misaResp.kpi.misa_error_count})`],
                  ["cash_settled", `Tiền mặt <5tr (${misaResp.kpi.cash_settled_count})`],
                  ["after_and_fx", `CK Q4 & NK (${misaResp.kpi.settled_after_period_count + misaResp.kpi.foreign_fx_count})`],
                  ["needs_confirmation", `Cần xác nhận (${misaResp.kpi.needs_confirmation_count})`],
                  ["all", `Tất cả (${misaResp.findings.length})`],
                ] as [MisaFilter, string][]
              ).map(([k, lbl]) => (
                <AppButton
                  key={k}
                  size="sm"
                  variant={misaFilter === k ? "primary" : "secondary"}
                  onClick={() => setMisaFilter(k)}
                >
                  {lbl}
                </AppButton>
              ))}
            </div>

            <div style={{ overflowX: "auto" }}>
              <table className="ui-table" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>TK / Mã</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Đối tác</th>
                    <th style={{ textAlign: "right", padding: "8px 10px" }}>Dư cuối MISA</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Phân loại INUT</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Ghi chú đối chiếu cho Kế toán</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredMisaFindings.map((f) => {
                    const bal = f.end_debit > 0 ? `Nợ ${fmtVnd(f.end_debit)}` : f.end_credit > 0 ? `Có ${fmtVnd(f.end_credit)}` : "0 đ";
                    return (
                      <tr key={`${f.ledger_type}-${f.partner_name}`} style={{ borderTop: "1px solid var(--border, #e2e8f0)" }}>
                        <td style={{ padding: "8px 10px", whiteSpace: "nowrap" }}>
                          <StatusBadge tone={f.ledger_type === "ap_331" ? "warning" : "brand"}>
                            {f.ledger_type === "ap_331" ? "331" : "131"}
                          </StatusBadge>
                          <div style={{ fontSize: 11, color: "var(--muted, #64748b)", marginTop: 2 }}>{f.misa_code || "—"}</div>
                        </td>
                        <td style={{ padding: "8px 10px", minWidth: 200 }}>
                          {f.partner_mst ? (
                            <button
                              type="button"
                              onClick={() => onOpenPartner(f.partner_mst, f.ledger_type)}
                              style={{ background: "none", border: "none", padding: 0, textAlign: "left", cursor: "pointer", fontWeight: 600, color: "var(--primary, #1d4ed8)" }}
                            >
                              {f.partner_name}
                            </button>
                          ) : (
                            <strong>{f.partner_name}</strong>
                          )}
                          {f.partner_mst && (
                            <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>MST: {f.partner_mst}</div>
                          )}
                        </td>
                        <td style={{ padding: "8px 10px", textAlign: "right", whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                          {bal}
                        </td>
                        <td style={{ padding: "8px 10px", whiteSpace: "nowrap" }}>
                          <StatusBadge tone={f.severity === "danger" ? "danger" : f.severity === "warning" ? "warning" : f.severity === "info" ? "info" : "success"}>
                            {f.category_label}
                          </StatusBadge>
                        </td>
                        <td style={{ padding: "8px 10px", minWidth: 320, lineHeight: 1.45 }}>
                          {f.note_for_accountant}
                          {f.evidence_refs.length > 0 && (
                            <div style={{ marginTop: 4, fontSize: 11, color: "var(--muted, #475569)" }}>
                              Chứng từ: <code>{f.evidence_refs.join(", ")}</code>
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </SectionCard>

      {/* SECTION 2: PAYMENT TIMING & DEFERRED CONTRACT CONTROL (>= 5M VND) */}
      <SectionCard
        title="2. Kiểm soát Hóa đơn Mua vào Trả chậm ≥ 5 triệu (TK 331)"
        subtitle={`Tự động so sánh Ngày hóa đơn mua vào với Ngày hạch toán NH & Giờ bấm lệnh CK thực tế (${fmtDateVn(fromDate)} – ${fmtDateVn(toDate)}).`}
        actions={
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <AppButton
              size="sm"
              variant="secondary"
              leftIcon="rotate-ccw"
              loading={timingLoading}
              onClick={loadTiming}
            >
              Quét lại
            </AppButton>
            <a
              href={exportUrl}
              target="_blank"
              rel="noreferrer"
              style={{ textDecoration: "none" }}
            >
              <AppButton size="sm" variant="secondary" leftIcon="file-spreadsheet">
                Xuất Excel Kiểm soát
              </AppButton>
            </a>
          </div>
        }
      >
        <div className="ui-stack--sm">
          <KpiStrip
            columns={4}
            loading={!timing && timingLoading}
            items={[
              {
                label: "Cần HĐ trả chậm (≥ 5tr)",
                value: String(kpi?.late_needs_contract_count ?? 0),
                sub: fmtVnd(kpi?.late_needs_contract_amount ?? 0),
                icon: "shield-alert",
                tone: (kpi?.late_needs_contract_count ?? 0) > 0 ? "danger" : "success",
                active: timingFilter === "late_needs_contract",
                onClick: () => setTimingFilter("late_needs_contract"),
              },
              {
                label: "Bấm CK cùng ngày (T7/CN/tối)",
                value: String(kpi?.weekend_cutoff_count ?? 0),
                sub: "Lưu UNC có giờ bấm lệnh",
                icon: "check-circle",
                tone: "info",
                active: timingFilter === "weekend_cutoff_ok",
                onClick: () => setTimingFilter("weekend_cutoff_ok"),
              },
              {
                label: "Chưa thấy CK ≥ 5tr",
                value: String(kpi?.unpaid_ge5m_count ?? 0),
                sub: fmtVnd(kpi?.unpaid_ge5m_amount ?? 0),
                icon: "alert-circle",
                tone: (kpi?.unpaid_ge5m_count ?? 0) > 0 ? "warning" : "success",
                active: timingFilter === "unpaid_ge5m",
                onClick: () => setTimingFilter("unpaid_ge5m"),
              },
              {
                label: "Chi Tiền mặt < 5tr (Hợp lệ)",
                value: `${kpi?.cash_under5m_count ?? 0} HĐ`,
                sub: fmtVnd(kpi?.cash_under5m_amount ?? 0),
                icon: "shield-check",
                tone: "success",
                active: timingFilter === "cash_under5m",
                onClick: () => setTimingFilter("cash_under5m"),
              },
            ]}
          />

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {(
                [
                  ["actionable", "Cần chú ý"],
                  ["late_needs_contract", `Trả chậm ≥ 5tr (${(kpi?.late_needs_contract_count ?? 0) + (kpi?.late_compliant_count ?? 0)})`],
                  ["weekend_cutoff_ok", `Cuối tuần/tối (${kpi?.weekend_cutoff_count ?? 0})`],
                  ["unpaid_ge5m", `Chưa khớp CK ≥ 5tr (${kpi?.unpaid_ge5m_count ?? 0})`],
                  ["all_ge5m", `Tất cả ≥ 5tr (${kpi?.ge5m_total_count ?? 0})`],
                  ["cash_under5m", `Tiền mặt < 5tr (${kpi?.cash_under5m_count ?? 0})`],
                ] as [TimingFilter, string][]
              ).map(([k, lbl]) => (
                <AppButton
                  key={k}
                  size="sm"
                  variant={timingFilter === k ? "primary" : "secondary"}
                  onClick={() => setTimingFilter(k)}
                >
                  {lbl}
                </AppButton>
              ))}
            </div>
            <input
              type="search"
              placeholder="Tìm NCC, MST, số HĐ..."
              value={timingQuery}
              onChange={(e) => setTimingQuery(e.target.value)}
              style={{ minWidth: 220, padding: "6px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)", fontSize: 13 }}
            />
          </div>

          {filteredTiming.length === 0 ? (
            <EmptyState
              icon="shield-check"
              title="Không có hóa đơn nào trong nhóm lọc này"
              description="Tất cả hóa đơn mua vào ≥ 5 triệu trong mục đang chọn đều đạt điều kiện thanh toán không dùng tiền mặt."
            />
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table className="ui-table" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Ngày HĐ / Số HĐ</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Nhà cung cấp</th>
                    <th style={{ textAlign: "right", padding: "8px 10px" }}>Giá trị HĐ</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Ngày CK thực tế</th>
                    <th style={{ textAlign: "left", padding: "8px 10px" }}>Tuân thủ &amp; HĐ trả chậm</th>
                    <th style={{ textAlign: "right", padding: "8px 10px" }}>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTiming.map((it) => {
                    const badge = complianceBadge(it.compliance_status);
                    const ftRefs = it.settlements.filter((s) => s.source === "bank_tx").map((s) => s.ref_code);
                    return (
                      <tr key={it.purchase_id} style={{ borderTop: "1px solid var(--border, #e2e8f0)" }}>
                        <td style={{ padding: "8px 10px", whiteSpace: "nowrap" }}>
                          <strong>{it.invoice_date_vn}</strong>
                          <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>{it.ref_code}</div>
                        </td>
                        <td style={{ padding: "8px 10px", minWidth: 200 }}>
                          <button
                            type="button"
                            onClick={() => onOpenPartner(it.partner_mst_norm, "ap_331")}
                            style={{ background: "none", border: "none", padding: 0, textAlign: "left", cursor: "pointer", fontWeight: 600, color: "var(--primary, #1d4ed8)" }}
                          >
                            {it.partner_name}
                          </button>
                          <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>MST: {it.partner_mst_display}</div>
                        </td>
                        <td style={{ padding: "8px 10px", textAlign: "right", whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                          <strong>{fmtVnd(it.amount)}</strong>
                          {it.same_day_count > 1 && (
                            <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>
                              Gộp ngày ({it.same_day_count} HĐ): {fmtVnd(it.same_day_total)}
                            </div>
                          )}
                        </td>
                        <td style={{ padding: "8px 10px", whiteSpace: "nowrap" }}>
                          {it.latest_txn_date ? (
                            <>
                              <div>
                                <strong>{it.latest_txn_date_vn}</strong>
                                {it.days_late_txn > 0 && (
                                  <span style={{ marginLeft: 6, fontSize: 11, fontWeight: 600, color: it.compliance_status === "weekend_cutoff_ok" ? "#0369a1" : "#b91c1c" }}>
                                    +{it.days_late_txn} ngày
                                  </span>
                                )}
                              </div>
                              {it.latest_requesting_at && (
                                <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>
                                  Bấm lệnh: {it.latest_requesting_at}
                                </div>
                              )}
                              {ftRefs.length > 0 && (
                                <div style={{ fontSize: 11, color: "var(--muted, #64748b)" }}>
                                  <code>{ftRefs.join(", ")}</code>
                                </div>
                              )}
                            </>
                          ) : it.cash_amount > 0 ? (
                            <span style={{ color: "#0369a1" }}>Tiền mặt ({fmtVnd(it.cash_amount)})</span>
                          ) : (
                            <span style={{ color: "#b45309" }}>Chưa có trên sao kê</span>
                          )}
                        </td>
                        <td style={{ padding: "8px 10px", minWidth: 260, lineHeight: 1.4 }}>
                          <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
                          {it.agreement?.contract_number && (
                            <div style={{ fontSize: 12, marginTop: 4 }}>
                              HĐ: <strong>{it.agreement.contract_number}</strong>
                              {it.agreed_deadline && ` · Hạn TT: ${fmtDateVn(it.agreed_deadline)}`}
                            </div>
                          )}
                          <div style={{ fontSize: 11, color: "var(--muted, #475569)", marginTop: 3 }}>{it.action_hint}</div>
                        </td>
                        <td style={{ padding: "8px 10px", textAlign: "right", whiteSpace: "nowrap" }}>
                          {it.requires_noncash && (
                            <AppButton
                              size="sm"
                              variant={it.agreement ? "secondary" : "primary"}
                              leftIcon="pen-tool"
                              onClick={() => openAgreementModal(it)}
                            >
                              {it.agreement ? "Sửa HĐ" : "Gắn HĐ"}
                            </AppButton>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </SectionCard>

      {/* MODAL: ATTACH / EDIT DEFERRED PAYMENT AGREEMENT */}
      <AppModal
        open={Boolean(editItem)}
        onClose={() => !agSaving && setEditItem(null)}
        title="Hồ sơ Hợp đồng / Thỏa thuận Trả chậm"
        subtitle={
          editItem
            ? `${editItem.partner_name} · HĐ ${editItem.ref_code} ngày ${editItem.invoice_date_vn} (${fmtVnd(editItem.amount)})`
            : undefined
        }
        size="md"
        footer={
          <div style={{ display: "flex", justifyContent: "space-between", width: "100%", gap: 8 }}>
            <div>
              {editItem?.agreement && (
                <AppButton size="sm" variant="danger" loading={agSaving} onClick={handleDeleteAgreement}>
                  Gỡ hồ sơ
                </AppButton>
              )}
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <AppButton size="sm" variant="secondary" disabled={agSaving} onClick={() => setEditItem(null)}>
                Đóng
              </AppButton>
              <AppButton size="sm" variant="primary" loading={agSaving} onClick={handleSaveAgreement}>
                Lưu thỏa thuận
              </AppButton>
            </div>
          </div>
        }
      >
        {editItem && (
          <div className="ui-stack--sm" style={{ fontSize: 13 }}>
            <InlineAlert tone={editItem.days_late_txn > 0 ? "warning" : "info"}>
              Ngày HĐ: <strong>{editItem.invoice_date_vn}</strong> · Ngày CK thực tế:{" "}
              <strong>{editItem.latest_txn_date_vn || "Chưa có trên sao kê"}</strong>
              {editItem.days_late_txn > 0 ? ` (sau ngày HĐ +${editItem.days_late_txn} ngày)` : ""}.
            </InlineAlert>

            <label style={{ display: "grid", gap: 4 }}>
              <strong>Trạng thái hồ sơ trả chậm</strong>
              <select
                value={agStatus}
                onChange={(e) => setAgStatus(e.target.value as typeof agStatus)}
                style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
              >
                <option value="has_contract">Đã có Hợp đồng / Đơn đặt hàng / Thỏa thuận trả chậm</option>
                <option value="needed">Đang chờ bổ sung Hợp đồng trả chậm</option>
                <option value="weekend_cutoff_ok">Chuyển khoản cùng ngày (nghỉ cuối tuần/ngoài giờ NH)</option>
                <option value="exempt">Đã xử lý riêng / Không thuộc diện cần HĐ</option>
              </select>
            </label>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <label style={{ display: "grid", gap: 4 }}>
                <strong>Số Hợp đồng / Đơn đặt hàng</strong>
                <input
                  type="text"
                  placeholder="VD: 01H-07-2026 / ĐĐH-0908"
                  value={agNumber}
                  onChange={(e) => setAgNumber(e.target.value)}
                  style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
                />
              </label>
              <label style={{ display: "grid", gap: 4 }}>
                <strong>Ngày ký Hợp đồng</strong>
                <input
                  type="date"
                  value={agDate}
                  onChange={(e) => setAgDate(e.target.value)}
                  style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
                />
              </label>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <label style={{ display: "grid", gap: 4 }}>
                <strong>Thời hạn thanh toán (số ngày)</strong>
                <input
                  type="number"
                  min={0}
                  max={3650}
                  value={agDays}
                  onChange={(e) => setAgDays(e.target.value)}
                  style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
                />
              </label>
              <label style={{ display: "grid", gap: 4 }}>
                <strong>Hoặc Hạn thanh toán cố định</strong>
                <input
                  type="date"
                  value={agDue}
                  onChange={(e) => setAgDue(e.target.value)}
                  style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
                />
              </label>
            </div>

            <label style={{ display: "grid", gap: 4 }}>
              <strong>Mã tài liệu lưu trữ KSP Vault (doc_id, tùy chọn)</strong>
              <input
                type="text"
                placeholder="VD: ab12cd34..."
                value={agDocId}
                onChange={(e) => setAgDocId(e.target.value)}
                style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)" }}
              />
            </label>

            <label style={{ display: "grid", gap: 4 }}>
              <strong>Ghi chú cho Kế toán / Thanh tra thuế</strong>
              <textarea
                rows={3}
                placeholder="VD: Đã ký HĐ 01H-07-2026 điều khoản cọc 10,2tr & thanh toán phần còn lại trong 7 ngày sau giao hàng..."
                value={agNote}
                onChange={(e) => setAgNote(e.target.value)}
                style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border, #cbd5e1)", fontFamily: "inherit" }}
              />
            </label>
          </div>
        )}
      </AppModal>
    </div>
  );
}
