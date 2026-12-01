import { useState } from "react";
import { api, type PartnerDebtDetailResp } from "../../api";
import {
  AppButton,
  DataView,
  DetailDrawer,
  EmptyState,
  FormField,
  FormGrid,
  InlineAlert,
  ResponsiveTabs,
  SectionCard,
  StatusBadge,
} from "../../components/ui";
import {
  MANUAL_KIND_LABELS,
  debtClosingAmtClass,
  debtStatusBadge,
  fmtDateVn,
  fmtVnd,
  openingBasisLabel,
  openingBasisShort,
} from "./helpers";

export type LedgerDrawerTab = "ledger" | "invoices" | "aliases" | "export";

interface PartnerLedgerDrawerProps {
  open: boolean;
  onClose: () => void;
  detail: PartnerDebtDetailResp | null;
  loading: boolean;
  fromDate: string;
  toDate: string;
  onSwitchLedger: (ledgerType: "ar_131" | "ap_331") => void;
  onRefresh: () => Promise<void>;
  onSignDocument?: (doc: {
    document_id: number;
    doc_id: string;
    filename: string;
    customer_id: number | null;
  }) => void;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
}

export function PartnerLedgerDrawer({
  open,
  onClose,
  detail,
  loading,
  fromDate,
  toDate,
  onSwitchLedger,
  onRefresh,
  onSignDocument,
  onNotify,
}: PartnerLedgerDrawerProps) {
  const [subTab, setSubTab] = useState<LedgerDrawerTab>("ledger");
  const [busy, setBusy] = useState(false);

  // Opening balance form state
  const [showOpeningForm, setShowOpeningForm] = useState(false);
  const [obDate, setObDate] = useState("2025-12-31");
  const [obDebit, setObDebit] = useState("0");
  const [obCredit, setObCredit] = useState("0");
  const [obNote, setObNote] = useState("");

  // Manual entry form state
  const [showManualForm, setShowManualForm] = useState(false);
  const [meDate, setMeDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [meKind, setMeKind] = useState<
    "cash_receipt" | "cash_payment" | "offset_131_331" | "adjustment_debit" | "adjustment_credit"
  >("cash_receipt");
  const [meAmount, setMeAmount] = useState("");
  const [meRef, setMeRef] = useState("");
  const [meDesc, setMeDesc] = useState("");
  const [meMirror, setMeMirror] = useState(true);

  // Alias form state
  const [aliasType, setAliasType] = useState<"account" | "name" | "keyword">("account");
  const [aliasValue, setAliasValue] = useState("");
  const [aliasBank, setAliasBank] = useState("");

  // Export PDF note
  const [pdfNote, setPdfNote] = useState("");

  const s = detail?.summary;
  const p = detail?.partner;
  const ledgerType = detail?.ledger_type || "ar_131";
  const smallUnpaidInvs = detail
    ? detail.invoices.filter((inv) => inv.remaining_amount > 0 && inv.amount < 5_000_000)
    : [];

  const handleSaveOpening = async () => {
    if (!p) return;
    setBusy(true);
    try {
      await api.partnerDebtUpsertOpening(p.mst_norm, {
        ledger_type: ledgerType,
        as_of_date: obDate,
        opening_debit: Math.max(0, Math.round(Number(obDebit) || 0)),
        opening_credit: Math.max(0, Math.round(Number(obCredit) || 0)),
        source: "manual",
        note: obNote,
        locked: true,
      });
      setShowOpeningForm(false);
      await onRefresh();
      onNotify("Đã lưu mốc chốt số dư đầu kỳ", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateManual = async () => {
    if (!p) return;
    const amt = Math.round(Number(meAmount) || 0);
    if (amt <= 0) {
      onNotify("Số tiền bút toán phải lớn hơn 0", "danger");
      return;
    }
    setBusy(true);
    try {
      await api.partnerDebtCreateManual(p.mst_norm, {
        ledger_type: ledgerType,
        entry_date: meDate,
        entry_kind: meKind,
        amount: amt,
        ref_code: meRef,
        description: meDesc,
        mirror_other_ledger: meKind === "offset_131_331" ? meMirror : false,
      });
      setShowManualForm(false);
      setMeAmount("");
      setMeRef("");
      setMeDesc("");
      await onRefresh();
      onNotify("Đã ghi nhận bút toán bổ sung", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteManual = async (id: number) => {
    setBusy(true);
    try {
      await api.partnerDebtDeleteManual(id);
      await onRefresh();
      onNotify("Đã xóa bút toán thủ công", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleAutoReconcile = async () => {
    if (!p) return;
    setBusy(true);
    try {
      const res = await api.partnerDebtAutoReconcile(p.mst_norm, {
        ledger_type: ledgerType,
        from_date: fromDate,
        to_date: toDate,
      });
      await onRefresh();
      onNotify(`Đã lưu ${res.created_allocations} liên kết đối trừ hóa đơn`, "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleSettleSmallCash = async (invoiceIds?: number[]) => {
    if (!p) return;
    setBusy(true);
    try {
      const res = await api.partnerDebtSettleCashSmall(p.mst_norm, {
        ledger_type: ledgerType,
        from_date: fromDate,
        to_date: toDate,
        invoice_ids: invoiceIds,
      });
      await onRefresh();
      if (res.settled_count > 0) {
        onNotify(
          `Đã hạch toán tiền mặt ${res.settled_count} hóa đơn (< 5tr) — tổng ${fmtVnd(res.settled_total)}`,
          "success",
        );
      } else {
        onNotify("Không còn hóa đơn dưới 5 triệu nào chưa thanh toán", "success");
      }
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAllocation = async (allocId: number) => {
    setBusy(true);
    try {
      await api.partnerDebtDeleteAllocation(allocId);
      await onRefresh();
      onNotify("Đã gỡ liên kết phân bổ hóa đơn", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleAddAlias = async (type = aliasType, value = aliasValue, bank = aliasBank) => {
    if (!p || !value.trim()) return;
    setBusy(true);
    try {
      await api.partnerDebtCreateAlias(p.mst_norm, {
        alias_type: type,
        alias_value: value.trim(),
        bank_name: bank.trim(),
        run_rematch: true,
      });
      if (value === aliasValue) {
        setAliasValue("");
        setAliasBank("");
      }
      await onRefresh();
      onNotify("Đã lưu nhận diện & tự động ghép lại sao kê", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAlias = async (aliasId: number) => {
    setBusy(true);
    try {
      await api.partnerDebtDeleteAlias(aliasId);
      await onRefresh();
      onNotify("Đã xóa alias nhận diện", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleExportPdf = async (goSign: boolean) => {
    if (!p) return;
    setBusy(true);
    try {
      const res = await api.partnerDebtExportPdf(p.mst_norm, {
        ledger_type: ledgerType,
        from_date: fromDate,
        to_date: toDate,
        note: pdfNote,
      });
      onNotify(`Đã tạo biên bản PDF: ${res.filename}`, "success");
      if (goSign && onSignDocument) {
        onClose();
        onSignDocument(res);
      }
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const stBadge = s ? debtStatusBadge(ledgerType, s.status) : null;
  const closingAmtCls = s ? debtClosingAmtClass(ledgerType, s.closing_net) : "";
  const unmappedKnownAccounts = detail
    ? detail.seen_bank_accounts.filter(
        (acct) =>
          !detail.aliases.some(
            (a) => a.alias_type === "account" && a.alias_value_norm === acct.replace(/\s+/g, ""),
          ),
      )
    : [];

  return (
    <DetailDrawer
      open={open}
      onClose={onClose}
      size="lg"
      className="pd-drawer"
      title={p ? p.name : "Đang tải sổ công nợ..."}
      subtitle={
        p && s ? (
          <span>
            MST <strong>{p.mst_display}</strong> ·{" "}
            {ledgerType === "ar_131" ? "TK 131 (Phải thu)" : "TK 331 (Phải trả)"} ·{" "}
            {fmtDateVn(s.from_date)} – {fmtDateVn(s.to_date || toDate)}
          </span>
        ) : undefined
      }
      headerActions={
        p && detail ? (
          <div className="ui-row">
            {(p.is_customer || ledgerType === "ap_331") &&
              (p.is_supplier || detail.other_ledger_summary.invoices_total !== 0) && (
                <AppButton
                  size="sm"
                  variant="secondary"
                  onClick={() => onSwitchLedger(ledgerType === "ar_131" ? "ap_331" : "ar_131")}
                >
                  Đổi {ledgerType === "ar_131" ? "TK 331 (Mua)" : "TK 131 (Bán)"}
                </AppButton>
              )}
            <a
              href={api.partnerDebtExportExcelUrl({
                mst: p.mst_norm,
                ledger_type: ledgerType,
                from_date: fromDate,
                to_date: toDate,
              })}
              className="ui-btn ui-btn--secondary ui-btn--sm"
              download
            >
              Excel
            </a>
          </div>
        ) : undefined
      }
    >
      {loading || !detail || !s || !p ? (
        <div className="ui-pad-3 ui-muted">Đang tổng hợp sổ chi tiết hóa đơn & sao kê ngân hàng...</div>
      ) : (
        <div className="ui-stack--md">
          {/* 2x2 Responsive KPI Grid inside Drawer (never clips at 640px desktop or 360px mobile) */}
          <div className="pd-drawer-kpi-grid">
            <div className="pd-drawer-kpi">
              <div className="ui-kicker">Dư đầu kỳ</div>
              <div className="pd-drawer-kpi-val">{fmtVnd(s.opening_net)}</div>
              <div className="pd-drawer-kpi-sub">{openingBasisShort(s.opening_basis, s.anchor_date)}</div>
            </div>
            <div className="pd-drawer-kpi">
              <div className="ui-kicker">Hóa đơn trong kỳ</div>
              <div className="pd-drawer-kpi-val">{fmtVnd(s.invoices_total)}</div>
              <div className="pd-drawer-kpi-sub">{s.invoice_count} hóa đơn hợp lệ</div>
            </div>
            <div className="pd-drawer-kpi">
              <div className="ui-kicker">Thanh toán ròng</div>
              <div className="pd-drawer-kpi-val">{fmtVnd(s.net_paid)}</div>
              <div className="pd-drawer-kpi-sub">
                {s.refunds_total > 0
                  ? `Thu ${fmtVnd(s.gross_paid)} − Hoàn ${fmtVnd(s.refunds_total)}`
                  : `Tổng thu/chi ${fmtVnd(s.gross_paid)}`}
              </div>
            </div>
            <div className={`pd-drawer-kpi ${stBadge ? `pd-drawer-kpi--${stBadge.heroTone}` : ""}`}>
              <div className="ui-kicker">Dư cuối kỳ</div>
              <div className={`pd-drawer-kpi-val ${closingAmtCls}`}>{fmtVnd(s.closing_net)}</div>
              {stBadge && (
                <div className="pd-drawer-badge-row">
                  <StatusBadge tone={stBadge.tone} size="sm">
                    {stBadge.label}
                  </StatusBadge>
                </div>
              )}
            </div>
          </div>

          {detail.other_ledger_summary.closing_net !== 0 && (
            <InlineAlert
              tone="info"
              title={`Đối tác hai chiều (${detail.other_ledger_summary.ledger_type === "ap_331" ? "TK 331 Phải trả" : "TK 131 Phải thu"})`}
            >
              Số dư bên{" "}
              {detail.other_ledger_summary.ledger_type === "ap_331"
                ? "Phải trả NCC (TK 331)"
                : "Phải thu KH (TK 131)"}{" "}
              hiện là <strong>{fmtVnd(detail.other_ledger_summary.closing_net)}</strong>. Có thể lập bút toán bù trừ 131↔331 ngay trong tab Sổ chi tiết.
            </InlineAlert>
          )}

          <ResponsiveTabs<LedgerDrawerTab>
            variant="segmented"
            active={subTab}
            onChange={setSubTab}
            tabs={[
              { id: "ledger", label: "Sổ chi tiết", icon: "file-text", badge: detail.ledger_rows.length },
              {
                id: "invoices",
                label: "Đối chiếu HĐ & Cảnh báo",
                icon: "alert-triangle",
                badge: detail.alerts.length || undefined,
              },
              { id: "aliases", label: "STK & Alias", icon: "link", badge: detail.aliases.length },
              { id: "export", label: "Xuất & Ký số", icon: "file-signature" },
            ]}
          />

          {subTab === "ledger" && (
            <div className="ui-stack--md">
              <div className="ui-row">
                <AppButton
                  size="sm"
                  variant="secondary"
                  leftIcon="edit"
                  onClick={() => setShowOpeningForm((v) => !v)}
                >
                  Chốt số dư đầu kỳ
                </AppButton>
                <AppButton
                  size="sm"
                  variant="primary"
                  leftIcon="plus"
                  onClick={() => setShowManualForm((v) => !v)}
                >
                  Thêm bút toán
                </AppButton>
              </div>

              {showOpeningForm && (
                <SectionCard title="Chốt mốc số dư đầu kỳ (Ghi đè auto-anchor)" padding="compact" tone="subtle">
                  <FormGrid cols={2}>
                    <FormField label="Ngày chốt (VD: 2025-12-31)">
                      <input type="date" className="ui-input" value={obDate} onChange={(e) => setObDate(e.target.value)} />
                    </FormField>
                    <FormField label="Ghi chú căn cứ (BCTC / Biên bản)">
                      <input
                        type="text"
                        className="ui-input"
                        value={obNote}
                        onChange={(e) => setObNote(e.target.value)}
                        placeholder="VD: Số dư chốt sổ 31/12/2025"
                      />
                    </FormField>
                    <FormField label={ledgerType === "ar_131" ? "Dư Nợ đầu kỳ (Khách nợ)" : "Dư Nợ đầu kỳ (Trả trước NCC)"}>
                      <input type="number" min={0} className="ui-input" value={obDebit} onChange={(e) => setObDebit(e.target.value)} />
                    </FormField>
                    <FormField label={ledgerType === "ar_131" ? "Dư Có đầu kỳ (Khách ứng trước)" : "Dư Có đầu kỳ (Nợ NCC)"}>
                      <input type="number" min={0} className="ui-input" value={obCredit} onChange={(e) => setObCredit(e.target.value)} />
                    </FormField>
                  </FormGrid>
                  <div className="ui-row-end ui-mt-3">
                    <AppButton size="sm" variant="ghost" onClick={() => setShowOpeningForm(false)}>
                      Đóng
                    </AppButton>
                    <AppButton size="sm" variant="primary" loading={busy} onClick={handleSaveOpening}>
                      Lưu mốc chốt sổ
                    </AppButton>
                  </div>
                </SectionCard>
              )}

              {showManualForm && (
                <SectionCard title="Thêm bút toán bổ sung ngoài sao kê" padding="compact" tone="subtle">
                  <FormGrid cols={2}>
                    <FormField label="Ngày chứng từ">
                      <input type="date" className="ui-input" value={meDate} onChange={(e) => setMeDate(e.target.value)} />
                    </FormField>
                    <FormField label="Loại bút toán">
                      <select
                        className="ui-select"
                        value={meKind}
                        onChange={(e) => setMeKind(e.target.value as typeof meKind)}
                      >
                        {Object.entries(MANUAL_KIND_LABELS).map(([k, lbl]) => (
                          <option key={k} value={k}>
                            {lbl}
                          </option>
                        ))}
                      </select>
                    </FormField>
                    <FormField label="Số tiền (VNĐ)" required>
                      <input
                        type="number"
                        min={1}
                        className="ui-input"
                        value={meAmount}
                        onChange={(e) => setMeAmount(e.target.value)}
                        placeholder="VD: 10000000"
                      />
                    </FormField>
                    <FormField label="Số chứng từ">
                      <input
                        type="text"
                        className="ui-input"
                        value={meRef}
                        onChange={(e) => setMeRef(e.target.value)}
                        placeholder="VD: PT-01 / BBBT-02"
                      />
                    </FormField>
                    <FormField label="Diễn giải" fullWidth>
                      <input
                        type="text"
                        className="ui-input"
                        value={meDesc}
                        onChange={(e) => setMeDesc(e.target.value)}
                        placeholder="Mô tả nội dung chứng từ..."
                      />
                    </FormField>
                  </FormGrid>
                  {meKind === "offset_131_331" && (
                    <label className="ui-inline ui-mt-2 ui-text-xs">
                      <input type="checkbox" checked={meMirror} onChange={(e) => setMeMirror(e.target.checked)} />
                      <span>
                        Tự động ghi giảm đối ứng ở sổ còn lại ({ledgerType === "ar_131" ? "TK 331" : "TK 131"})
                      </span>
                    </label>
                  )}
                  <div className="ui-row-end ui-mt-3">
                    <AppButton size="sm" variant="ghost" onClick={() => setShowManualForm(false)}>
                      Hủy
                    </AppButton>
                    <AppButton size="sm" variant="primary" loading={busy} onClick={handleCreateManual}>
                      Ghi bút toán
                    </AppButton>
                  </div>
                </SectionCard>
              )}

              <DataView
                tableClassName="ui-table-scroll-wrap"
                desktop={
                  <table className="ui-table pd-table pd-drawer-table">
                    <thead>
                      <tr>
                        <th>Ngày / Chứng từ</th>
                        <th className="pd-drawer-desc-col">Diễn giải</th>
                        <th className="col-num">Nợ (+)</th>
                        <th className="col-num">Có (−)</th>
                        <th className="col-num">Lũy kế</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr className="ui-subpanel--1">
                        <td className="ui-nowrap">{fmtDateVn(s.from_date)}</td>
                        <td className="ui-text-semibold">
                          Số dư đầu kỳ ({openingBasisLabel(s.opening_basis, s.anchor_date)})
                        </td>
                        <td className="col-num">—</td>
                        <td className="col-num">—</td>
                        <td className="col-num">
                          <span className="pd-amt pd-amt--strong">{fmtVnd(s.opening_net)}</span>
                        </td>
                      </tr>
                      {detail.ledger_rows.map((row, idx) => {
                        const runCls = debtClosingAmtClass(ledgerType, row.running_balance);
                        return (
                          <tr key={`${row.source}-${row.source_id}-${idx}`}>
                            <td className="ui-nowrap">
                              <div className="ui-text-semibold">{row.date_vn}</div>
                              <div className="ui-mt-1">
                                <StatusBadge
                                  tone={
                                    row.kind.includes("invoice")
                                      ? "neutral"
                                      : row.kind.includes("refund")
                                        ? "danger"
                                        : "success"
                                  }
                                  size="sm"
                                >
                                  {row.entry_type_label}
                                </StatusBadge>
                              </div>
                              {row.ref_code && <div className="ui-muted ui-mono ui-mt-1">{row.ref_code}</div>}
                            </td>
                            <td className="ui-wrap pd-drawer-desc-col">{row.description}</td>
                            <td className="col-num">
                              <span className="pd-amt">{row.debit > 0 ? fmtVnd(row.debit) : "—"}</span>
                            </td>
                            <td className="col-num">
                              <span className="pd-amt">{row.credit > 0 ? fmtVnd(row.credit) : "—"}</span>
                            </td>
                            <td className="col-num">
                              <span className={`pd-amt pd-amt--strong ${runCls}`}>
                                {fmtVnd(row.running_balance)}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                      <tr>
                        <td colSpan={2} className="ui-text-strong">
                          Tổng phát sinh trong kỳ & Dư cuối kỳ
                        </td>
                        <td className="col-num">
                          <span className="pd-amt pd-amt--strong">{fmtVnd(s.period_debit)}</span>
                        </td>
                        <td className="col-num">
                          <span className="pd-amt pd-amt--strong">{fmtVnd(s.period_credit)}</span>
                        </td>
                        <td className="col-num">
                          <span className={`pd-amt pd-amt--strong ${closingAmtCls}`}>
                            {fmtVnd(s.closing_net)}
                          </span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                }
                mobileCards={
                  <div className="pd-drawer-mobile-list">
                    <div className="pd-ledger-card pd-ledger-card--summary">
                      <div className="pd-ledger-card-top">
                        <span className="ui-text-semibold">Số dư đầu kỳ</span>
                        <span className="ui-muted">{fmtDateVn(s.from_date)}</span>
                      </div>
                      <div className="pd-ledger-card-nums">
                        <span className="ui-muted">{openingBasisShort(s.opening_basis, s.anchor_date)}</span>
                        <strong className="pd-amt">{fmtVnd(s.opening_net)}</strong>
                      </div>
                    </div>

                    {detail.ledger_rows.map((row, idx) => {
                      const runCls = debtClosingAmtClass(ledgerType, row.running_balance);
                      return (
                        <div key={`${row.source}-${row.source_id}-${idx}`} className="pd-ledger-card">
                          <div className="pd-ledger-card-top">
                            <span className="ui-inline">
                              <strong>{row.date_vn}</strong>
                              {row.ref_code && <span className="ui-muted ui-mono">· {row.ref_code}</span>}
                            </span>
                            <StatusBadge
                              tone={
                                row.kind.includes("invoice")
                                  ? "neutral"
                                  : row.kind.includes("refund")
                                    ? "danger"
                                    : "success"
                              }
                              size="sm"
                            >
                              {row.entry_type_label}
                            </StatusBadge>
                          </div>
                          <div className="pd-ledger-card-desc">{row.description}</div>
                          <div className="pd-ledger-card-nums">
                            <span className="pd-amt">
                              {row.debit > 0 ? (
                                <span className="pd-amt--warning">+{fmtVnd(row.debit)}</span>
                              ) : row.credit > 0 ? (
                                <span className="pd-amt--success">−{fmtVnd(row.credit)}</span>
                              ) : (
                                "—"
                              )}
                            </span>
                            <span className="ui-inline">
                              <span className="ui-muted">Lũy kế:</span>
                              <strong className={`pd-amt ${runCls}`}>{fmtVnd(row.running_balance)}</strong>
                            </span>
                          </div>
                        </div>
                      );
                    })}

                    <div className="pd-ledger-card pd-ledger-card--summary">
                      <div className="pd-ledger-card-top">
                        <strong className="ui-text-strong">Dư cuối kỳ</strong>
                        <strong className={`pd-amt ${closingAmtCls}`}>{fmtVnd(s.closing_net)}</strong>
                      </div>
                      <div className="pd-ledger-card-nums ui-muted">
                        <span>Nợ: {fmtVnd(s.period_debit)}</span>
                        <span>Có: {fmtVnd(s.period_credit)}</span>
                      </div>
                    </div>
                  </div>
                }
              />

              {detail.manual_entries.length > 0 && (
                <SectionCard title="Bút toán thủ công đã nhập" padding="compact" tone="subtle">
                  <div className="ui-stack--xs">
                    {detail.manual_entries.map((me) => (
                      <div key={me.id} className="ui-row-between">
                        <span className="ui-text-sm">
                          {fmtDateVn(me.entry_date)} ·{" "}
                          <strong>{MANUAL_KIND_LABELS[me.entry_kind] || me.entry_kind}</strong> ·{" "}
                          {fmtVnd(me.amount)} ({me.description})
                        </span>
                        <AppButton
                          size="sm"
                          variant="ghost"
                          iconOnly
                          leftIcon="trash"
                          aria-label={`Xóa bút toán ${me.id}`}
                          onClick={() => handleDeleteManual(me.id)}
                        />
                      </div>
                    ))}
                  </div>
                </SectionCard>
              )}
            </div>
          )}

          {subTab === "invoices" && (
            <div className="ui-stack--md">
              {detail.alerts.map((al, i) => (
                <InlineAlert
                  key={`${al.code}-${i}`}
                  tone={al.severity === "danger" ? "danger" : al.severity === "warning" ? "warning" : "info"}
                  title={al.title}
                >
                  {al.detail}
                </InlineAlert>
              ))}

              <div className="ui-row-between">
                <div className="ui-muted">
                  Tự động ghép 1:1, phát hiện sai lệch đảo số và phân bổ FIFO các hóa đơn sau mốc chốt sổ.
                </div>
                <div className="ui-row ui-row--sm">
                  {smallUnpaidInvs.length > 0 && (
                    <AppButton
                      size="sm"
                      variant="secondary"
                      leftIcon="banknote"
                      loading={busy}
                      onClick={() => handleSettleSmallCash()}
                    >
                      Tất toán TM (&lt; 5tr)
                    </AppButton>
                  )}
                  <AppButton
                    size="sm"
                    variant="primary"
                    leftIcon="check-circle"
                    loading={busy}
                    onClick={handleAutoReconcile}
                  >
                    Lưu đối chiếu tự động
                  </AppButton>
                </div>
              </div>

              {detail.invoices.length === 0 ? (
                <EmptyState icon="file-text" title="Không có hóa đơn nào trong phạm vi đối chiếu" compact />
              ) : (
                <DataView
                  tableClassName="ui-table-scroll-wrap"
                  desktop={
                    <table className="ui-table pd-table pd-drawer-table">
                      <thead>
                        <tr>
                          <th>Hóa đơn</th>
                          <th className="col-num">Giá trị HĐ</th>
                          <th className="col-num">Đã khớp</th>
                          <th className="col-num">Còn lại</th>
                          <th>Trạng thái & Tham chiếu</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.invoices.map((inv) => (
                          <tr key={`${inv.source}-${inv.source_id}`}>
                            <td className="ui-nowrap">
                              <div className="ui-mono ui-text-semibold">{inv.ref_code}</div>
                              <div className="ui-muted">{fmtDateVn(inv.date)}</div>
                            </td>
                            <td className="col-num">
                              <span className="pd-amt">{fmtVnd(inv.amount)}</span>
                            </td>
                            <td className="col-num">
                              <span className="pd-amt">{fmtVnd(inv.paid_amount)}</span>
                            </td>
                            <td className="col-num">
                              <span
                                className={`pd-amt pd-amt--strong ${
                                  inv.remaining_amount > 0 ? "pd-amt--warning" : "pd-amt--success"
                                }`}
                              >
                                {fmtVnd(inv.remaining_amount)}
                              </span>
                            </td>
                            <td>
                              <div className="ui-stack--xs">
                                <StatusBadge
                                  tone={
                                    inv.match_kind === "near_mismatch"
                                      ? "danger"
                                      : inv.status === "paid"
                                        ? "success"
                                        : inv.status === "partial"
                                          ? "warning"
                                          : "neutral"
                                  }
                                  size="sm"
                                >
                                  {inv.status === "paid"
                                    ? "Đã TT đủ"
                                    : inv.status === "partial"
                                      ? "TT một phần / Lệch"
                                      : "Chưa TT"}
                                </StatusBadge>
                                {inv.matched_refs.length > 0 && (
                                  <span className="ui-muted">{inv.matched_refs.join(", ")}</span>
                                )}
                                {inv.shortfall_note && (
                                  <span className="pd-amt--danger ui-text-xs">{inv.shortfall_note}</span>
                                )}
                                {inv.remaining_amount > 0 && inv.amount < 5_000_000 && (
                                  <div>
                                    <AppButton
                                      size="sm"
                                      variant="secondary"
                                      loading={busy}
                                      onClick={() => handleSettleSmallCash([inv.source_id])}
                                    >
                                      TT tiền mặt
                                    </AppButton>
                                  </div>
                                )}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  }
                  mobileCards={
                    <div className="pd-drawer-mobile-list">
                      {detail.invoices.map((inv) => (
                        <div key={`${inv.source}-${inv.source_id}`} className="pd-ledger-card">
                          <div className="pd-ledger-card-top">
                            <span className="ui-inline">
                              <strong className="ui-mono">{inv.ref_code}</strong>
                              <span className="ui-muted">· {fmtDateVn(inv.date)}</span>
                            </span>
                            <StatusBadge
                              tone={
                                inv.match_kind === "near_mismatch"
                                  ? "danger"
                                  : inv.status === "paid"
                                    ? "success"
                                    : inv.status === "partial"
                                      ? "warning"
                                      : "neutral"
                              }
                              size="sm"
                            >
                              {inv.status === "paid"
                                ? "Đã TT đủ"
                                : inv.status === "partial"
                                  ? "TT một phần / Lệch"
                                  : "Chưa TT"}
                            </StatusBadge>
                          </div>
                          <div className="pd-card-stats">
                            <div className="pd-stat-cell">
                              <span className="pd-stat-label">Giá trị HĐ</span>
                              <strong className="pd-stat-val">{fmtVnd(inv.amount)}</strong>
                            </div>
                            <div className="pd-stat-cell">
                              <span className="pd-stat-label">Đã khớp</span>
                              <strong className="pd-stat-val">{fmtVnd(inv.paid_amount)}</strong>
                            </div>
                            <div className="pd-stat-cell">
                              <span className="pd-stat-label">Còn lại</span>
                              <strong
                                className={`pd-stat-val ${
                                  inv.remaining_amount > 0 ? "pd-amt--warning" : "pd-amt--success"
                                }`}
                              >
                                {fmtVnd(inv.remaining_amount)}
                              </strong>
                            </div>
                          </div>
                          {inv.matched_refs.length > 0 && (
                            <div className="ui-muted">{inv.matched_refs.join(", ")}</div>
                          )}
                          {inv.shortfall_note && (
                            <div className="pd-amt--danger ui-text-xs">{inv.shortfall_note}</div>
                          )}
                          {inv.remaining_amount > 0 && inv.amount < 5_000_000 && (
                            <div className="pd-card-foot">
                              <span className="ui-muted ui-text-xs">HĐ &lt; 5 triệu</span>
                              <AppButton
                                size="sm"
                                variant="secondary"
                                loading={busy}
                                onClick={() => handleSettleSmallCash([inv.source_id])}
                              >
                                TT tiền mặt
                              </AppButton>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  }
                />
              )}

              {detail.allocations.length > 0 && (
                <SectionCard title="Liên kết phân bổ đã lưu" padding="compact" tone="subtle">
                  <div className="ui-stack--xs">
                    {detail.allocations.map((al) => (
                      <div key={al.id} className="ui-row-between">
                        <span className="ui-text-sm">
                          HĐ #{al.invoice_id} ↔ {al.settlement_source === "bank_tx" ? "GD NH" : "BT"} #{al.settlement_id}:{" "}
                          <strong>{fmtVnd(al.allocated_amount)}</strong> ({al.match_mode})
                        </span>
                        <AppButton
                          size="sm"
                          variant="ghost"
                          iconOnly
                          leftIcon="trash"
                          aria-label={`Xóa phân bổ ${al.id}`}
                          onClick={() => handleDeleteAllocation(al.id)}
                        />
                      </div>
                    ))}
                  </div>
                </SectionCard>
              )}
            </div>
          )}

          {subTab === "aliases" && (
            <div className="ui-stack--md">
              {unmappedKnownAccounts.length > 0 && (
                <SectionCard
                  title="Số tài khoản đã thấy trong giao dịch NH (chưa lưu alias cố định)"
                  padding="compact"
                  tone="subtle"
                >
                  <div className="ui-row">
                    {unmappedKnownAccounts.map((acct) => (
                      <AppButton
                        key={acct}
                        size="sm"
                        variant="secondary"
                        leftIcon="plus"
                        loading={busy}
                        onClick={() => handleAddAlias("account", acct, "")}
                      >
                        Ghi nhớ STK {acct}
                      </AppButton>
                    ))}
                  </div>
                </SectionCard>
              )}

              <SectionCard title="Thêm quy tắc nhận diện tự động về MST này" padding="compact">
                <FormGrid cols={3}>
                  <FormField label="Loại nhận diện">
                    <select
                      className="ui-select"
                      value={aliasType}
                      onChange={(e) => setAliasType(e.target.value as typeof aliasType)}
                    >
                      <option value="account">Số tài khoản NH</option>
                      <option value="name">Tên TK đối ứng</option>
                      <option value="keyword">Từ khóa tên/diễn giải</option>
                    </select>
                  </FormField>
                  <FormField label="Giá trị nhận diện" required>
                    <input
                      type="text"
                      className="ui-input"
                      value={aliasValue}
                      onChange={(e) => setAliasValue(e.target.value)}
                      placeholder={aliasType === "account" ? "VD: 14021809266869" : "VD: TPC JOIN STOCK"}
                    />
                  </FormField>
                  <FormField label="Ngân hàng (tùy chọn)">
                    <input
                      type="text"
                      className="ui-input"
                      value={aliasBank}
                      onChange={(e) => setAliasBank(e.target.value)}
                      placeholder="VD: Techcombank / VCB"
                    />
                  </FormField>
                </FormGrid>
                <div className="ui-row-end ui-mt-2">
                  <AppButton
                    size="sm"
                    variant="primary"
                    leftIcon="plus"
                    loading={busy}
                    onClick={() => handleAddAlias()}
                  >
                    Lưu alias & Ghép lại sao kê
                  </AppButton>
                </div>
              </SectionCard>

              <SectionCard title={`Danh sách nhận diện đang áp dụng (${detail.aliases.length})`} padding="compact">
                {detail.aliases.length === 0 ? (
                  <EmptyState icon="link" title="Chưa có alias STK/tên nào cho MST này" compact />
                ) : (
                  <div className="ui-stack--xs">
                    {detail.aliases.map((al) => (
                      <div key={al.id} className="ui-row-between">
                        <div>
                          <StatusBadge tone="neutral" size="sm">
                            {al.alias_type}
                          </StatusBadge>{" "}
                          <span className="ui-mono">{al.alias_display}</span>
                          {al.bank_name ? <span className="ui-muted"> ({al.bank_name})</span> : null}
                          <span className="ui-muted"> · nguồn: {al.source}</span>
                        </div>
                        <AppButton
                          size="sm"
                          variant="ghost"
                          iconOnly
                          leftIcon="trash"
                          aria-label={`Xóa alias ${al.alias_display}`}
                          onClick={() => handleDeleteAlias(al.id)}
                        />
                      </div>
                    ))}
                  </div>
                )}
              </SectionCard>
            </div>
          )}

          {subTab === "export" && (
            <div className="ui-stack--md">
              <SectionCard title="Xuất Biên bản Đối chiếu Công nợ & Ký số" icon="file-signature" padding="compact">
                <div className="ui-stack--md">
                  <FormField label="Ghi chú in trên Biên bản PDF (tùy chọn)">
                    <textarea
                      className="ui-input"
                      rows={3}
                      value={pdfNote}
                      onChange={(e) => setPdfNote(e.target.value)}
                      placeholder="VD: Đề nghị Quý công ty kiểm tra số dư trả dư và xác nhận cấn trừ cho đơn hàng tiếp theo..."
                    />
                  </FormField>
                  <div className="ui-row">
                    <AppButton
                      variant="primary"
                      leftIcon="file-signature"
                      loading={busy}
                      onClick={() => handleExportPdf(true)}
                    >
                      Xuất PDF & Chuyển sang Ký số ngay
                    </AppButton>
                    <AppButton
                      variant="secondary"
                      leftIcon="file-text"
                      loading={busy}
                      onClick={() => handleExportPdf(false)}
                    >
                      Lưu PDF vào Kho hồ sơ
                    </AppButton>
                    <a
                      href={api.partnerDebtExportExcelUrl({
                        mst: p.mst_norm,
                        ledger_type: ledgerType,
                        from_date: fromDate,
                        to_date: toDate,
                      })}
                      className="ui-btn ui-btn--secondary ui-btn--md"
                      download
                    >
                      Tải Excel (Tổng hợp + Sổ chi tiết)
                    </a>
                  </div>
                </div>
              </SectionCard>
            </div>
          )}
        </div>
      )}
    </DetailDrawer>
  );
}
