import { useEffect, useState } from "react";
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
  fmtNum,
  fmtVnd,
  openingBasisLabel,
  openingBasisShort,
} from "./helpers";

export type LedgerDrawerTab = "ledger" | "invoices" | "internal" | "aliases" | "export";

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

  // Internal sheet (2-book tracking) state
  const [internalUrl, setInternalUrl] = useState("");
  const [internalTab, setInternalTab] = useState("");
  const [internalNote, setInternalNote] = useState("");
  const [internalRowFilter, setInternalRowFilter] = useState<"all" | "issues" | "payments">("all");

  useEffect(() => {
    const sh = detail?.internal_sheet;
    setInternalUrl(sh?.sheet_url || "");
    setInternalTab(sh?.sheet_tab || "");
    setInternalNote(sh?.note || "");
    setInternalRowFilter("all");
  }, [detail?.partner?.mst_norm, detail?.ledger_type, detail?.internal_sheet?.sheet_url, detail?.internal_sheet?.sheet_tab]);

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

  const handleSyncInternalSheet = async () => {
    if (!p || !internalUrl.trim()) return;
    setBusy(true);
    try {
      const rep = await api.partnerDebtSyncInternalSheet(p.mst_norm, {
        sheet_url: internalUrl.trim(),
        sheet_tab: internalTab.trim(),
        ledger_type: ledgerType,
        note: internalNote.trim(),
        from_date: fromDate,
        to_date: toDate,
      });
      await onRefresh();
      onNotify(
        `Đã đồng bộ Sổ Nội bộ (${rep.sheet_tab}): ${rep.kpi.row_count} dòng · Thực tính ${fmtVnd(rep.kpi.true_closing_balance)}`,
        rep.kpi.formula_discrepancy !== 0 ? "danger" : "success",
      );
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleUnlinkInternalSheet = async () => {
    if (!p) return;
    setBusy(true);
    try {
      await api.partnerDebtDeleteInternalSheet(p.mst_norm, ledgerType);
      setInternalUrl("");
      setInternalTab("");
      setInternalNote("");
      await onRefresh();
      onNotify("Đã gỡ liên kết Google Sheet Sổ Nội bộ", "success");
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
              {
                id: "internal",
                label: "Sổ Nội bộ",
                icon: "file-spreadsheet",
                badge: detail.internal_sheet
                  ? detail.internal_sheet.audit_issues.length || "OK"
                  : undefined,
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

          {subTab === "internal" && (() => {
            const sh = detail.internal_sheet;
            const bridge = sh?.two_book_bridge;
            const shRows = sh?.rows ?? [];
            const filteredRows = shRows.filter((r) => {
              if (internalRowFilter === "issues") return r.has_formula_bug || r.row_kind === "unpriced_item" || r.discrepancy !== 0 && r.discrepancy !== null;
              if (internalRowFilter === "payments") return r.payment > 0 || r.row_kind === "refund_out";
              return true;
            });
            const rowKindMeta = (kind: string): { label: string; tone: "neutral" | "brand" | "success" | "warning" | "danger" | "info" } => {
              if (kind === "opening_debt") return { label: "Dư cũ", tone: "info" };
              if (kind === "payment_bank") return { label: "CK NH CTY", tone: "success" };
              if (kind === "payment_cash") return { label: "TT Tiền mặt", tone: "brand" };
              if (kind === "refund_out") return { label: "Hoàn lại", tone: "warning" };
              if (kind === "unpriced_item") return { label: "Chưa có giá", tone: "danger" };
              return { label: "Giao hàng", tone: "neutral" };
            };

            return (
              <div className="ui-stack--md">
                <SectionCard title="Liên kết Google Sheet Theo dõi Nội bộ (2 sổ)" icon="file-spreadsheet" padding="compact">
                  <div className="ui-stack--sm">
                    <FormGrid cols={2}>
                      <FormField label="Link Google Sheet" required>
                        <input
                          type="url"
                          className="ui-input"
                          value={internalUrl}
                          onChange={(e) => setInternalUrl(e.target.value)}
                          placeholder="https://docs.google.com/spreadsheets/d/..."
                        />
                      </FormField>
                      <FormField label="Tên Tab (để trống = tự nhận tab Công nợ)">
                        <input
                          type="text"
                          className="ui-input"
                          value={internalTab}
                          onChange={(e) => setInternalTab(e.target.value)}
                          placeholder="VD: Công nợ Tân Thanh Phương 2026 -"
                          list="pd-internal-tab-list"
                        />
                        {sh && sh.available_tabs.length > 0 && (
                          <datalist id="pd-internal-tab-list">
                            {sh.available_tabs.map((t) => (
                              <option key={t} value={t} />
                            ))}
                          </datalist>
                        )}
                      </FormField>
                    </FormGrid>
                    <FormField label="Ghi chú nội bộ (tùy chọn)">
                      <input
                        type="text"
                        className="ui-input"
                        value={internalNote}
                        onChange={(e) => setInternalNote(e.target.value)}
                        placeholder="VD: Sổ thực tế theo dõi 2 bên + bù trừ tiền mặt"
                      />
                    </FormField>
                    <div className="ui-row-between">
                      <div className="ui-row ui-row--sm">
                        <AppButton
                          size="sm"
                          variant="primary"
                          leftIcon="refresh"
                          loading={busy}
                          onClick={handleSyncInternalSheet}
                        >
                          Đồng bộ & Kiểm toán Sheet
                        </AppButton>
                        {sh && (
                          <a
                            href={sh.sheet_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="ui-btn ui-btn--secondary ui-btn--sm"
                          >
                            Mở Google Sheet
                          </a>
                        )}
                      </div>
                      {sh && (
                        <AppButton
                          size="sm"
                          variant="ghost"
                          loading={busy}
                          onClick={handleUnlinkInternalSheet}
                        >
                          Gỡ liên kết
                        </AppButton>
                      )}
                    </div>
                    {sh?.last_synced_at && (
                      <div className="ui-text-xs ui-muted">
                        Tab: <strong className="ui-text-body">{sh.sheet_tab}</strong> · Cập nhật lúc{" "}
                        {new Date(sh.last_synced_at).toLocaleString("vi-VN")} ({sh.updated_by || "admin"})
                      </div>
                    )}
                  </div>
                </SectionCard>

                {!sh ? (
                  <EmptyState
                    icon="file-spreadsheet"
                    title="Chưa liên kết Sổ Nội bộ cho đối tác này"
                    description="Dán link Google Sheet theo dõi thực tế (gồm hàng chưa xuất VAT & thanh toán tiền mặt) rồi bấm Đồng bộ để hệ thống tự động kiểm toán công thức và đối chiếu 2 sổ."
                    compact
                  />
                ) : (
                  <>
                    <div className="pd-drawer-kpi-grid">
                      <div className="pd-drawer-kpi">
                        <div className="ui-kicker">Sổ Thuế (HĐ + Sao kê)</div>
                        <div className={`pd-drawer-kpi-val ${closingAmtCls}`}>
                          {fmtVnd(bridge?.tax_closing_net ?? s.closing_net)}
                        </div>
                        <div className="pd-drawer-kpi-sub">
                          HĐ 2026: {fmtVnd(bridge?.tax_invoices_total ?? s.invoices_total)}
                        </div>
                      </div>
                      <div
                        className={`pd-drawer-kpi ${
                          sh.kpi.true_closing_balance > 0 ? "pd-drawer-kpi--owing-ar" : "pd-drawer-kpi--settled"
                        }`}
                      >
                        <div className="ui-kicker">Sổ Nội bộ (Thực tính)</div>
                        <div className="pd-drawer-kpi-val pd-amt--warning">
                          {fmtVnd(sh.kpi.true_closing_balance)}
                        </div>
                        <div className="pd-drawer-kpi-sub">
                          Sheet báo: {fmtVnd(sh.kpi.sheet_claimed_closing)}
                          {sh.kpi.formula_discrepancy !== 0
                            ? ` (Lệch ${fmtVnd(sh.kpi.formula_discrepancy)})`
                            : " (Khớp 100%)"}
                        </div>
                      </div>
                      <div className="pd-drawer-kpi">
                        <div className="ui-kicker">CK NH CTY (2 sổ)</div>
                        <div className="pd-drawer-kpi-val pd-amt--success">
                          {fmtVnd(sh.kpi.bank_payments_total)}
                        </div>
                        <div className="pd-drawer-kpi-sub">
                          {bridge && bridge.bank_in_diff === 0 && bridge.refund_diff === 0
                            ? `Khớp 100% TCB · Hoàn ${fmtVnd(sh.kpi.refund_out_total)}`
                            : `Lệch NH: ${fmtVnd(bridge?.bank_in_diff ?? 0)}`}
                        </div>
                      </div>
                      <div className="pd-drawer-kpi">
                        <div className="ui-kicker">Thu TM / Ngoài TK CTY</div>
                        <div className="pd-drawer-kpi-val pd-amt--brand">
                          {fmtVnd(sh.kpi.cash_payments_total)}
                        </div>
                        <div className="pd-drawer-kpi-sub">
                          Cần xuất thêm HĐ VAT: {fmtVnd(bridge?.vat_needed_current_bank ?? 0)}
                        </div>
                      </div>
                    </div>

                    {sh.audit_issues.map((iss, idx) => (
                      <InlineAlert
                        key={`${iss.code}-${iss.row}-${idx}`}
                        tone={iss.severity === "danger" ? "danger" : iss.severity === "warning" ? "warning" : "info"}
                        title={iss.title}
                      >
                        {iss.detail}
                      </InlineAlert>
                    ))}

                    {bridge?.alerts.map((al, idx) => (
                      <InlineAlert
                        key={`${al.code}-${idx}`}
                        tone={al.severity === "warning" ? "warning" : "info"}
                        title={al.title}
                      >
                        {al.detail}
                      </InlineAlert>
                    ))}

                    <div className="ui-row-between">
                      <div className="pd-chip-row" role="group" aria-label="Lọc dòng Sổ Nội bộ">
                        <button
                          type="button"
                          className={`pd-chip${internalRowFilter === "all" ? " is-active" : ""}`}
                          onClick={() => setInternalRowFilter("all")}
                        >
                          Tất cả ({shRows.length})
                        </button>
                        <button
                          type="button"
                          className={`pd-chip${internalRowFilter === "issues" ? " is-active" : ""}`}
                          onClick={() => setInternalRowFilter("issues")}
                        >
                          Lỗi / Chưa giá (
                          {
                            shRows.filter(
                              (r) =>
                                r.has_formula_bug ||
                                r.row_kind === "unpriced_item" ||
                                (r.discrepancy !== 0 && r.discrepancy !== null),
                            ).length
                          }
                          )
                        </button>
                        <button
                          type="button"
                          className={`pd-chip${internalRowFilter === "payments" ? " is-active" : ""}`}
                          onClick={() => setInternalRowFilter("payments")}
                        >
                          Thanh toán / Hoàn ({shRows.filter((r) => r.payment > 0 || r.row_kind === "refund_out").length})
                        </button>
                      </div>
                    </div>

                    <DataView
                      tableClassName="ui-table-scroll-wrap"
                      empty={
                        filteredRows.length === 0 ? (
                          <EmptyState icon="check-circle" title="Không có dòng nào khớp bộ lọc" compact />
                        ) : undefined
                      }
                      desktop={
                        <table className="ui-table pd-table pd-drawer-table">
                          <thead>
                            <tr>
                              <th>Dòng</th>
                              <th>Nội dung hàng hóa / Thanh toán</th>
                              <th className="col-num">Phát sinh (+)</th>
                              <th className="col-num">Thanh toán (−)</th>
                              <th className="col-num">Thực tính / Sheet</th>
                            </tr>
                          </thead>
                          <tbody>
                            {filteredRows.map((row) => {
                              const meta = rowKindMeta(row.row_kind);
                              const hasGap = row.has_formula_bug || (row.discrepancy !== null && row.discrepancy !== 0);
                              return (
                                <tr key={row.row_num} className={hasGap ? "ui-subpanel--1" : undefined}>
                                  <td className="ui-nowrap">
                                    <div className="ui-mono ui-text-semibold">D{row.row_num}</div>
                                    {row.date_vn && <div className="ui-muted">{row.date_vn}</div>}
                                  </td>
                                  <td>
                                    <div className="ui-row ui-row--xs">
                                      <StatusBadge tone={meta.tone} size="sm">
                                        {meta.label}
                                      </StatusBadge>
                                      {row.qty > 0 && row.unit_price > 0 && (
                                        <span className="ui-muted ui-text-xs">
                                          SL {fmtNum(row.qty)} × {fmtVnd(row.unit_price)}
                                        </span>
                                      )}
                                      {row.row_kind === "unpriced_item" && row.qty > 0 && (
                                        <span className="pd-amt--danger ui-text-xs">SL {fmtNum(row.qty)} (chưa đơn giá)</span>
                                      )}
                                    </div>
                                    <div className="ui-text-sm">{row.description}</div>
                                    {row.note && <div className="ui-muted ui-text-xs">{row.note}</div>}
                                    {row.formula_bug_note && (
                                      <div className="pd-amt--danger ui-text-xs">{row.formula_bug_note}</div>
                                    )}
                                  </td>
                                  <td className="col-num">
                                    {row.charge > 0 ? <span className="pd-amt pd-amt--warning">{fmtVnd(row.charge)}</span> : "—"}
                                  </td>
                                  <td className="col-num">
                                    {row.payment > 0 ? <span className="pd-amt pd-amt--success">{fmtVnd(row.payment)}</span> : "—"}
                                  </td>
                                  <td className="col-num">
                                    <div className="pd-amt pd-amt--strong">{fmtVnd(row.true_balance)}</div>
                                    {row.sheet_balance === null ? (
                                      <div className="pd-amt--danger ui-text-xs">Sheet: Trống!</div>
                                    ) : row.discrepancy !== 0 && row.discrepancy !== null ? (
                                      <div className="pd-amt--danger ui-text-xs">
                                        Sheet: {fmtVnd(row.sheet_balance)}
                                      </div>
                                    ) : null}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      }
                      mobileCards={
                        <div className="pd-drawer-mobile-list">
                          {filteredRows.map((row) => {
                            const meta = rowKindMeta(row.row_kind);
                            return (
                              <div key={row.row_num} className="pd-ledger-card">
                                <div className="pd-ledger-card-top">
                                  <span className="ui-inline">
                                    <strong className="ui-mono">D{row.row_num}</strong>
                                    {row.date_vn && <span className="ui-muted">· {row.date_vn}</span>}
                                  </span>
                                  <StatusBadge tone={meta.tone} size="sm">
                                    {meta.label}
                                  </StatusBadge>
                                </div>
                                <div className="pd-ledger-card-desc">{row.description}</div>
                                {row.note && <div className="ui-muted ui-text-xs">{row.note}</div>}
                                {row.formula_bug_note && (
                                  <div className="pd-amt--danger ui-text-xs">{row.formula_bug_note}</div>
                                )}
                                <div className="pd-ledger-card-nums">
                                  <span className="pd-amt">
                                    {row.charge > 0 ? (
                                      <span className="pd-amt--warning">+{fmtVnd(row.charge)}</span>
                                    ) : row.payment > 0 ? (
                                      <span className="pd-amt--success">−{fmtVnd(row.payment)}</span>
                                    ) : (
                                      `SL ${fmtNum(row.qty)}`
                                    )}
                                  </span>
                                  <span className="ui-inline">
                                    <span className="ui-muted">Thực tính:</span>
                                    <strong className="pd-amt">{fmtVnd(row.true_balance)}</strong>
                                  </span>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      }
                    />
                  </>
                )}
              </div>
            );
          })()}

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
