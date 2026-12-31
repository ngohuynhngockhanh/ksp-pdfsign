import { useCallback, useEffect, useState } from "react";
import {
  api,
  type FinancialRevenueNoteItem,
  type FinancialRevenueNoteKind,
  type FinancialRevenueResp,
} from "../../api";
import {
  AppButton,
  AppModal,
  DataView,
  EmptyState,
  FormField,
  InlineAlert,
  SectionCard,
  StatusBadge,
  type StatusBadgeTone,
} from "../../components/ui";
import { fmtDateVn, fmtVnd } from "./helpers";

const NOTE_KIND_META: Record<
  FinancialRevenueNoteKind,
  { label: string; short: string; tone: StatusBadgeTone }
> = {
  demand_interest: {
    label: "Lãi tiền gửi không kỳ hạn (bổ sung)",
    short: "Lãi KKH",
    tone: "info",
  },
  term_deposit_interest: {
    label: "Lãi tiền gửi có kỳ hạn (bổ sung)",
    short: "Lãi CKH",
    tone: "success",
  },
  fx_gain: {
    label: "Lãi chênh lệch tỷ giá (TK 515)",
    short: "Chênh lệch TG",
    tone: "brand",
  },
  other_financial: {
    label: "Doanh thu tài chính khác (TK 515)",
    short: "DT TC khác",
    tone: "warning",
  },
  tx_note: {
    label: "Ghi chú giải trình giao dịch / sổ TK",
    short: "Ghi chú",
    tone: "neutral",
  },
};

interface FinancialRevenueSectionProps {
  fromDate?: string;
  toDate?: string;
  refreshKey?: number;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
}

type SubView = "settled" | "demand" | "active" | "notes";

function todayIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function FinancialRevenueSection({
  fromDate,
  toDate,
  refreshKey = 0,
  onNotify,
}: FinancialRevenueSectionProps) {
  const [data, setData] = useState<FinancialRevenueResp | null>(null);
  const [loading, setLoading] = useState(false);
  const [viewMode, setViewMode] = useState<SubView>("settled");
  const [showAllRows, setShowAllRows] = useState(false);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingNote, setEditingNote] = useState<FinancialRevenueNoteItem | null>(null);
  const [entryDate, setEntryDate] = useState("");
  const [kind, setKind] = useState<FinancialRevenueNoteKind>("tx_note");
  const [bankCode, setBankCode] = useState("TCB");
  const [accountNumber, setAccountNumber] = useState("79713");
  const [depositAccount, setDepositAccount] = useState("");
  const [bankTxId, setBankTxId] = useState<number | null>(null);
  const [amountStr, setAmountStr] = useState("0");
  const [includeInTotal, setIncludeInTotal] = useState(false);
  const [title, setTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await api.partnerDebtFinancialRevenue({
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
      });
      setData(resp);
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate, onNotify]);

  useEffect(() => {
    void loadData();
  }, [loadData, refreshKey]);

  const openCreateModal = (prefill?: {
    entryDate?: string;
    kind?: FinancialRevenueNoteKind;
    bankCode?: string;
    accountNumber?: string;
    depositAccount?: string;
    bankTxId?: number | null;
    amount?: number;
    includeInTotal?: boolean;
    title?: string;
    note?: string;
  }) => {
    setEditingNote(null);
    const k = prefill?.kind ?? "other_financial";
    setEntryDate(prefill?.entryDate || toDate || todayIso());
    setKind(k);
    setBankCode(prefill?.bankCode ?? "TCB");
    setAccountNumber(prefill?.accountNumber ?? "79713");
    setDepositAccount(prefill?.depositAccount ?? "");
    setBankTxId(prefill?.bankTxId ?? null);
    setAmountStr(String(prefill?.amount ?? 0));
    setIncludeInTotal(prefill?.includeInTotal ?? k !== "tx_note");
    setTitle(prefill?.title ?? "");
    setNoteBody(prefill?.note ?? "");
    setModalOpen(true);
  };

  const openEditModal = (item: FinancialRevenueNoteItem) => {
    setEditingNote(item);
    setEntryDate(item.entry_date);
    setKind(item.kind);
    setBankCode(item.bank_code || "");
    setAccountNumber(item.account_number || "");
    setDepositAccount(item.deposit_account || "");
    setBankTxId(item.bank_tx_id);
    setAmountStr(String(item.amount || 0));
    setIncludeInTotal(Boolean(item.include_in_total));
    setTitle(item.title || "");
    setNoteBody(item.note || "");
    setModalOpen(true);
  };

  const handleSave = async () => {
    const cleanTitle = title.trim();
    const cleanNote = noteBody.trim();
    if (!entryDate.trim()) {
      onNotify("Vui lòng chọn ngày ghi nhận.", "danger");
      return;
    }
    if (!cleanTitle && !cleanNote) {
      onNotify("Vui lòng nhập tiêu đề hoặc nội dung ghi chú.", "danger");
      return;
    }
    const parsedAmount = Math.round(Number(amountStr.replace(/[.,\s]/g, "")) || 0);
    setSaving(true);
    try {
      if (editingNote) {
        await api.partnerDebtUpdateFinancialRevenueNote(editingNote.id, {
          entry_date: entryDate.trim(),
          kind,
          bank_code: bankCode.trim().toUpperCase(),
          account_number: accountNumber.trim(),
          deposit_account: depositAccount.trim(),
          bank_tx_id: bankTxId ?? 0,
          amount: parsedAmount,
          include_in_total: includeInTotal,
          title: cleanTitle,
          note: cleanNote,
        });
        onNotify("Đã cập nhật ghi chú doanh thu tài chính.", "success");
      } else {
        await api.partnerDebtCreateFinancialRevenueNote({
          entry_date: entryDate.trim(),
          kind,
          bank_code: bankCode.trim().toUpperCase(),
          account_number: accountNumber.trim(),
          deposit_account: depositAccount.trim(),
          bank_tx_id: bankTxId,
          amount: parsedAmount,
          include_in_total: includeInTotal,
          title: cleanTitle,
          note: cleanNote,
        });
        onNotify("Đã lưu ghi chú doanh thu tài chính (TK 515).", "success");
      }
      setModalOpen(false);
      await loadData();
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (item: FinancialRevenueNoteItem) => {
    if (!window.confirm(`Xóa ghi chú "${item.title || item.note.slice(0, 40)}"?`)) return;
    setSaving(true);
    try {
      await api.partnerDebtDeleteFinancialRevenueNote(item.id);
      onNotify("Đã xóa ghi chú doanh thu tài chính.", "success");
      if (editingNote?.id === item.id) {
        setModalOpen(false);
      }
      await loadData();
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setSaving(false);
    }
  };

  const s = data?.summary;
  const settled = data?.settled_term_deposits ?? [];
  const demand = data?.demand_interest_items ?? [];
  const active = data?.active_term_deposits ?? [];
  const notes = data?.notes ?? [];
  const quarters = data?.by_quarter ?? [];

  const activeListLen =
    viewMode === "settled"
      ? settled.length
      : viewMode === "demand"
        ? demand.length
        : viewMode === "active"
          ? active.length
          : notes.length;

  const sliceLimit = showAllRows ? activeListLen : 8;
  const visibleSettled = settled.slice(0, sliceLimit);
  const visibleDemand = demand.slice(0, sliceLimit);
  const visibleActive = active.slice(0, sliceLimit);
  const visibleNotes = notes.slice(0, sliceLimit);

  const renderInlineNotes = (attached: FinancialRevenueNoteItem[]) => {
    if (!attached.length) return null;
    return (
      <div className="ui-stack--xs ui-mt-1">
        {attached.map((n) => (
          <button
            key={n.id}
            type="button"
            className="pd-chip"
            style={{ fontSize: 11, padding: "2px 8px", textAlign: "left" }}
            title="Nhấn để sửa ghi chú"
            onClick={() => openEditModal(n)}
          >
            {n.title || n.note.slice(0, 48)}
            {n.amount !== 0 ? ` (${n.include_in_total ? "+" : "memo "}${fmtVnd(n.amount)})` : ""}
          </button>
        ))}
      </div>
    );
  };

  return (
    <>
      <SectionCard
        title="Doanh thu Hoạt động Tài chính (TK 515) & Ghi chú"
        subtitle={
          fromDate && toDate
            ? `Tự động tính từ sao kê ngân hàng (${fmtDateVn(fromDate)} – ${fmtDateVn(toDate)}): lãi tiền gửi không kỳ hạn, lãi sổ tiết kiệm tất toán (kể cả sổ mở năm trước) & ghi chú bổ sung`
            : "Tự động tính lãi tiền gửi không kỳ hạn, lãi tiết kiệm có kỳ hạn đã tất toán và ghi chú bổ sung TK 515"
        }
        icon="trending-up"
        padding="flush"
        actions={
          <div className="ui-row ui-row--sm">
            <AppButton
              size="sm"
              variant="secondary"
              leftIcon="refresh"
              loading={loading}
              onClick={() => void loadData()}
            >
              Làm mới
            </AppButton>
            <AppButton
              size="sm"
              variant="primary"
              leftIcon="plus"
              onClick={() => openCreateModal()}
            >
              Ghi chú / Bổ sung TK 515
            </AppButton>
          </div>
        }
      >
        <div className="ui-pad-3 ui-stack--md">
          {s && (
            <>
              <div className="pd-substat-grid">
                <div className="pd-substat-box is-ok">
                  <span className="pd-substat-label">Tổng Doanh thu Tài chính (TK 515)</span>
                  <strong className="pd-substat-val pd-amt--success">
                    {fmtVnd(s.total_financial_revenue)}
                  </strong>
                  <span className="pd-substat-sub">
                    Từ sao kê: {fmtVnd(s.bank_financial_revenue_total)}
                    {s.manual_included_total !== 0
                      ? ` · Bổ sung: ${s.manual_included_total > 0 ? "+" : ""}${fmtVnd(s.manual_included_total)}`
                      : ""}
                  </span>
                </div>

                <div className="pd-substat-box">
                  <span className="pd-substat-label">Lãi Tiết kiệm Có kỳ hạn</span>
                  <strong className="pd-substat-val">{fmtVnd(s.term_deposit_interest_total)}</strong>
                  <span className="pd-substat-sub">
                    {s.term_deposit_settled_count} sổ tất toán · Gốc {fmtVnd(s.term_deposit_settled_principal)}
                  </span>
                </div>

                <div className="pd-substat-box">
                  <span className="pd-substat-label">Lãi Không kỳ hạn (KKH)</span>
                  <strong className="pd-substat-val">{fmtVnd(s.demand_interest_total)}</strong>
                  <span className="pd-substat-sub">
                    {s.demand_interest_count} giao dịch · Phí NH kỳ: {fmtVnd(s.bank_fee_total)}
                  </span>
                </div>

                <div className="pd-substat-box">
                  <span className="pd-substat-label">Tiền gửi Đang mở (TK 1281)</span>
                  <strong className="pd-substat-val">{fmtVnd(s.active_term_deposit_principal)}</strong>
                  <span className="pd-substat-sub">
                    {s.active_term_deposit_count} sổ chưa tất toán cuối kỳ
                  </span>
                </div>

                <div className="pd-substat-box is-ok">
                  <span className="pd-substat-label">Tổng Doanh thu (TK 511 + 515)</span>
                  <strong className="pd-substat-val pd-amt--brand">
                    {fmtVnd(s.grand_total_revenue_pre_vat)}
                  </strong>
                  <span className="pd-substat-sub">
                    TK 511 ({s.sales_invoice_count} HĐ): {fmtVnd(s.sales_revenue_pre_vat)} · Gồm VAT{" "}
                    {fmtVnd(s.grand_total_revenue_with_vat)}
                  </span>
                </div>
              </div>

              {quarters.length > 0 && (
                <div className="ui-row ui-row--sm" style={{ flexWrap: "wrap", alignItems: "center" }}>
                  <span className="ui-text-xs ui-muted ui-text-semibold">TK 515 theo quý:</span>
                  {quarters.map((qr) => (
                    <StatusBadge key={qr.quarter} tone="info" size="sm">
                      {qr.quarter}: {fmtVnd(qr.total)}
                    </StatusBadge>
                  ))}
                </div>
              )}

              {s.unmatched_settlement_count > 0 && (
                <InlineAlert tone="warning" title="Có khoản tất toán tiết kiệm chưa tìm thấy lệnh mở sổ gốc">
                  Phát hiện {s.unmatched_settlement_count} lệnh thu tất toán không có giao dịch mở sổ tương ứng trong sao kê đã nạp. Vui lòng nạp sao kê kỳ mở sổ hoặc bấm <strong>Ghi chú / Bổ sung TK 515</strong> để khai báo phần lãi.
                </InlineAlert>
              )}
            </>
          )}

          <div className="pd-card-recon-modes">
            <button
              type="button"
              className={`pd-chip${viewMode === "settled" ? " is-active pd-chip--success" : ""}`}
              onClick={() => {
                setViewMode("settled");
                setShowAllRows(false);
              }}
            >
              Sổ TK tất toán ({settled.length})
            </button>
            <button
              type="button"
              className={`pd-chip${viewMode === "demand" ? " is-active pd-chip--info" : ""}`}
              onClick={() => {
                setViewMode("demand");
                setShowAllRows(false);
              }}
            >
              Lãi không kỳ hạn ({demand.length})
            </button>
            <button
              type="button"
              className={`pd-chip${viewMode === "active" ? " is-active pd-chip--warning" : ""}`}
              onClick={() => {
                setViewMode("active");
                setShowAllRows(false);
              }}
            >
              Sổ đang gửi TK 1281 ({active.length})
            </button>
            <button
              type="button"
              className={`pd-chip${viewMode === "notes" ? " is-active pd-chip--brand" : ""}`}
              onClick={() => {
                setViewMode("notes");
                setShowAllRows(false);
              }}
            >
              Ghi chú &amp; Điều chỉnh ({notes.length})
            </button>
          </div>
        </div>

        {viewMode === "settled" && (
          <DataView
            tableClassName="ui-table-scroll-wrap pd-table-wrap"
            empty={
              visibleSettled.length === 0 ? (
                <EmptyState
                  icon="landmark"
                  title="Chưa có sổ tiết kiệm tất toán trong kỳ"
                  compact
                />
              ) : undefined
            }
            desktop={
              <table className="ui-table pd-table">
                <thead>
                  <tr>
                    <th>Số sổ (STK) / Ngân hàng</th>
                    <th>Thời gian gửi</th>
                    <th className="col-num">Tiền gốc</th>
                    <th className="col-num">Thu tất toán</th>
                    <th className="col-num">Lãi thực nhận (TK 515)</th>
                    <th>Ghi chú</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleSettled.map((dep) => (
                    <tr key={`${dep.deposit_account}-${dep.settle_tx_id}`}>
                      <td>
                        <div className="ui-mono ui-text-semibold">{dep.deposit_account}</div>
                        <div className="ui-text-xs ui-muted">
                          {dep.bank_code} · TK {dep.account_number}
                        </div>
                        <div className="ui-text-xs ui-muted ui-wrap" style={{ maxWidth: 280 }}>
                          {dep.open_description}
                        </div>
                      </td>
                      <td className="ui-nowrap">
                        <div>
                          {fmtDateVn(dep.open_date)} → <strong>{fmtDateVn(dep.settle_date)}</strong>
                        </div>
                        <div className="ui-text-xs ui-muted">
                          {dep.days_held} ngày · ~{dep.annual_rate_pct}%/năm
                        </div>
                      </td>
                      <td className="col-num pd-amt">{fmtVnd(dep.principal)}</td>
                      <td className="col-num pd-amt">{fmtVnd(dep.settled_amount)}</td>
                      <td className="col-num">
                        <strong className="pd-amt pd-amt--success">
                          +{fmtVnd(dep.interest_amount)}
                        </strong>
                      </td>
                      <td>
                        {renderInlineNotes(dep.notes)}
                        <AppButton
                          size="sm"
                          variant="ghost"
                          leftIcon="plus"
                          onClick={() =>
                            openCreateModal({
                              entryDate: dep.settle_date,
                              kind: "tx_note",
                              bankCode: dep.bank_code,
                              accountNumber: dep.account_number,
                              depositAccount: dep.deposit_account,
                              bankTxId: dep.settle_tx_id,
                              amount: 0,
                              includeInTotal: false,
                              title: `Ghi chú sổ TK ${dep.deposit_account}`,
                            })
                          }
                        >
                          Ghi chú
                        </AppButton>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            }
            mobileCards={
              <div className="pd-card-list">
                {visibleSettled.map((dep) => (
                  <article key={`${dep.deposit_account}-${dep.settle_tx_id}`} className="pd-card">
                    <div className="pd-card-top">
                      <span className="pd-mst-code">{dep.deposit_account}</span>
                      <StatusBadge tone="success" size="sm">
                        +{fmtVnd(dep.interest_amount)}
                      </StatusBadge>
                    </div>
                    <div className="ui-text-xs ui-muted">
                      {fmtDateVn(dep.open_date)} → {fmtDateVn(dep.settle_date)} ({dep.days_held} ngày · ~
                      {dep.annual_rate_pct}%/năm)
                    </div>
                    <div className="ui-text-xs ui-muted ui-wrap">{dep.open_description}</div>
                    <div className="pd-card-foot">
                      <span className="ui-muted">Gốc {fmtVnd(dep.principal)}</span>
                      <AppButton
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          openCreateModal({
                            entryDate: dep.settle_date,
                            kind: "tx_note",
                            bankCode: dep.bank_code,
                            accountNumber: dep.account_number,
                            depositAccount: dep.deposit_account,
                            bankTxId: dep.settle_tx_id,
                            includeInTotal: false,
                            title: `Ghi chú sổ TK ${dep.deposit_account}`,
                          })
                        }
                      >
                        + Ghi chú
                      </AppButton>
                    </div>
                    {renderInlineNotes(dep.notes)}
                  </article>
                ))}
              </div>
            }
          />
        )}

        {viewMode === "demand" && (
          <DataView
            tableClassName="ui-table-scroll-wrap pd-table-wrap"
            empty={
              visibleDemand.length === 0 ? (
                <EmptyState
                  icon="coins"
                  title="Chưa có giao dịch lãi không kỳ hạn trong kỳ"
                  compact
                />
              ) : undefined
            }
            desktop={
              <table className="ui-table pd-table">
                <thead>
                  <tr>
                    <th>Ngày</th>
                    <th>Ngân hàng / STK</th>
                    <th>Bút toán &amp; Diễn giải</th>
                    <th className="col-num">Số tiền lãi (TK 515)</th>
                    <th>Ghi chú</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleDemand.map((it) => (
                    <tr key={it.tx_id}>
                      <td className="ui-nowrap">{fmtDateVn(it.txn_date)}</td>
                      <td className="ui-nowrap">
                        <StatusBadge tone="info" size="sm">
                          {it.bank_code}
                        </StatusBadge>{" "}
                        <span className="ui-mono ui-text-xs">{it.account_number}</span>
                      </td>
                      <td className="ui-wrap">
                        <div className="ui-mono ui-text-xs ui-muted">{it.reference_number}</div>
                        <div>{it.description}</div>
                      </td>
                      <td className="col-num">
                        <strong className="pd-amt pd-amt--success">+{fmtVnd(it.amount)}</strong>
                      </td>
                      <td>
                        {renderInlineNotes(it.notes)}
                        <AppButton
                          size="sm"
                          variant="ghost"
                          leftIcon="plus"
                          onClick={() =>
                            openCreateModal({
                              entryDate: it.txn_date,
                              kind: "tx_note",
                              bankCode: it.bank_code,
                              accountNumber: it.account_number,
                              bankTxId: it.tx_id,
                              amount: 0,
                              includeInTotal: false,
                              title: `Ghi chú lãi KKH ${fmtDateVn(it.txn_date)}`,
                            })
                          }
                        >
                          Ghi chú
                        </AppButton>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            }
            mobileCards={
              <div className="pd-card-list">
                {visibleDemand.map((it) => (
                  <article key={it.tx_id} className="pd-card">
                    <div className="pd-card-top">
                      <span className="ui-mono ui-muted">
                        {fmtDateVn(it.txn_date)} · {it.bank_code} {it.account_number}
                      </span>
                      <strong className="pd-amt pd-amt--success">+{fmtVnd(it.amount)}</strong>
                    </div>
                    <div className="ui-text-sm ui-wrap">{it.description}</div>
                    {renderInlineNotes(it.notes)}
                    <div className="pd-card-foot">
                      <span className="ui-mono ui-text-xs ui-muted">{it.reference_number}</span>
                      <AppButton
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          openCreateModal({
                            entryDate: it.txn_date,
                            kind: "tx_note",
                            bankCode: it.bank_code,
                            accountNumber: it.account_number,
                            bankTxId: it.tx_id,
                            includeInTotal: false,
                            title: `Ghi chú lãi KKH ${fmtDateVn(it.txn_date)}`,
                          })
                        }
                      >
                        + Ghi chú
                      </AppButton>
                    </div>
                  </article>
                ))}
              </div>
            }
          />
        )}

        {viewMode === "active" && (
          <DataView
            tableClassName="ui-table-scroll-wrap pd-table-wrap"
            empty={
              visibleActive.length === 0 ? (
                <EmptyState
                  icon="landmark"
                  title="Không có sổ tiết kiệm đang mở tại cuối kỳ"
                  compact
                />
              ) : undefined
            }
            desktop={
              <table className="ui-table pd-table">
                <thead>
                  <tr>
                    <th>Số sổ (STK) / Ngân hàng</th>
                    <th>Ngày mở</th>
                    <th>Diễn giải / Quỹ mục đích</th>
                    <th className="col-num">Tiền gốc đang gửi (TK 1281)</th>
                    <th>Ghi chú</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleActive.map((dep) => (
                    <tr key={`${dep.deposit_account}-${dep.open_tx_id}`}>
                      <td>
                        <div className="ui-mono ui-text-semibold">{dep.deposit_account}</div>
                        <div className="ui-text-xs ui-muted">
                          {dep.bank_code} · TK {dep.account_number}
                        </div>
                      </td>
                      <td className="ui-nowrap">
                        <div>{fmtDateVn(dep.open_date)}</div>
                        <div className="ui-text-xs ui-muted">Đã gửi {dep.days_elapsed} ngày</div>
                      </td>
                      <td className="ui-wrap">{dep.description}</td>
                      <td className="col-num">
                        <strong className="pd-amt">{fmtVnd(dep.principal)}</strong>
                      </td>
                      <td>
                        {renderInlineNotes(dep.notes)}
                        <AppButton
                          size="sm"
                          variant="ghost"
                          leftIcon="plus"
                          onClick={() =>
                            openCreateModal({
                              entryDate: toDate || todayIso(),
                              kind: "tx_note",
                              bankCode: dep.bank_code,
                              accountNumber: dep.account_number,
                              depositAccount: dep.deposit_account,
                              bankTxId: dep.open_tx_id,
                              amount: 0,
                              includeInTotal: false,
                              title: `Ghi chú sổ đang gửi ${dep.deposit_account}`,
                            })
                          }
                        >
                          Ghi chú
                        </AppButton>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            }
            mobileCards={
              <div className="pd-card-list">
                {visibleActive.map((dep) => (
                  <article key={`${dep.deposit_account}-${dep.open_tx_id}`} className="pd-card">
                    <div className="pd-card-top">
                      <span className="pd-mst-code">{dep.deposit_account}</span>
                      <strong className="pd-amt">{fmtVnd(dep.principal)}</strong>
                    </div>
                    <div className="ui-text-xs ui-muted">
                      Mở {fmtDateVn(dep.open_date)} · Đã gửi {dep.days_elapsed} ngày
                    </div>
                    <div className="ui-text-sm ui-wrap">{dep.description}</div>
                    {renderInlineNotes(dep.notes)}
                  </article>
                ))}
              </div>
            }
          />
        )}

        {viewMode === "notes" && (
          <DataView
            tableClassName="ui-table-scroll-wrap pd-table-wrap"
            empty={
              visibleNotes.length === 0 ? (
                <EmptyState
                  icon="file-text"
                  title="Chưa có ghi chú doanh thu tài chính trong kỳ"
                  description="Ghi chú lãi KKH chưa về sao kê (vd. TCB cuối ngày 31/12, VCB T2–T12), lãi chênh lệch tỷ giá hoặc giải trình từng sổ tiết kiệm."
                  compact
                />
              ) : undefined
            }
            desktop={
              <table className="ui-table pd-table">
                <thead>
                  <tr>
                    <th>Ngày</th>
                    <th>Phân loại</th>
                    <th>Tiêu đề &amp; Nội dung ghi chú</th>
                    <th className="col-num">Số tiền</th>
                    <th>Hạch toán</th>
                    <th className="col-num">Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleNotes.map((n) => {
                    const meta = NOTE_KIND_META[n.kind] || NOTE_KIND_META.tx_note;
                    return (
                      <tr key={n.id}>
                        <td className="ui-nowrap">{fmtDateVn(n.entry_date)}</td>
                        <td className="ui-nowrap">
                          <StatusBadge tone={meta.tone} size="sm">
                            {meta.short}
                          </StatusBadge>
                          {(n.bank_code || n.deposit_account) && (
                            <div className="ui-text-xs ui-muted ui-mono ui-mt-1">
                              {[n.bank_code, n.deposit_account || n.account_number]
                                .filter(Boolean)
                                .join(" · ")}
                            </div>
                          )}
                        </td>
                        <td className="ui-wrap">
                          {n.title && <div className="ui-text-semibold">{n.title}</div>}
                          {n.note && <div className="ui-text-sm ui-muted">{n.note}</div>}
                          {n.created_by && (
                            <div className="ui-text-xs ui-muted">Ghi bởi: {n.created_by}</div>
                          )}
                        </td>
                        <td className="col-num">
                          <span
                            className={`pd-amt ${
                              n.amount > 0 && n.include_in_total ? "pd-amt--success" : ""
                            }`}
                          >
                            {n.amount !== 0 ? fmtVnd(n.amount) : "—"}
                          </span>
                        </td>
                        <td className="ui-nowrap">
                          <StatusBadge tone={n.include_in_total ? "success" : "neutral"} size="sm">
                            {n.include_in_total ? "Cộng TK 515" : "Chỉ ghi chú"}
                          </StatusBadge>
                        </td>
                        <td className="col-num ui-nowrap">
                          <div className="ui-row ui-row--xs" style={{ justifyContent: "flex-end" }}>
                            <AppButton
                              size="sm"
                              variant="secondary"
                              onClick={() => openEditModal(n)}
                            >
                              Sửa
                            </AppButton>
                            <AppButton
                              size="sm"
                              variant="ghost"
                              leftIcon="trash"
                              onClick={() => void handleDelete(n)}
                            >
                              Xóa
                            </AppButton>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            }
            mobileCards={
              <div className="pd-card-list">
                {visibleNotes.map((n) => {
                  const meta = NOTE_KIND_META[n.kind] || NOTE_KIND_META.tx_note;
                  return (
                    <article key={n.id} className="pd-card">
                      <div className="pd-card-top">
                        <StatusBadge tone={meta.tone} size="sm">
                          {meta.short}
                        </StatusBadge>
                        <span className="ui-mono ui-text-xs ui-muted">{fmtDateVn(n.entry_date)}</span>
                      </div>
                      {n.title && <div className="pd-card-name">{n.title}</div>}
                      {n.note && <div className="ui-text-sm ui-muted ui-wrap">{n.note}</div>}
                      <div className="pd-card-foot">
                        <strong className="pd-amt">
                          {n.amount !== 0 ? fmtVnd(n.amount) : "Memo"} ·{" "}
                          {n.include_in_total ? "Cộng TK 515" : "Chỉ ghi chú"}
                        </strong>
                        <div className="ui-row ui-row--xs">
                          <AppButton size="sm" variant="secondary" onClick={() => openEditModal(n)}>
                            Sửa
                          </AppButton>
                          <AppButton
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleDelete(n)}
                          >
                            Xóa
                          </AppButton>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            }
          />
        )}

        {activeListLen > 8 && (
          <div className="pd-list-footer">
            <span>
              Đang hiển thị {Math.min(showAllRows ? activeListLen : 8, activeListLen)} / {activeListLen} mục
            </span>
            <AppButton
              size="sm"
              variant="secondary"
              onClick={() => setShowAllRows((prev) => !prev)}
            >
              {showAllRows ? "Thu gọn" : `Xem tất cả ${activeListLen} mục`}
            </AppButton>
          </div>
        )}
      </SectionCard>

      <AppModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={
          editingNote
            ? "Cập nhật Ghi chú Doanh thu Tài chính (TK 515)"
            : "Thêm Ghi chú / Điều chỉnh Doanh thu Tài chính (TK 515)"
        }
        subtitle={
          depositAccount
            ? `Liên kết sổ tiết kiệm ${depositAccount}`
            : bankTxId
              ? `Liên kết giao dịch sao kê #${bankTxId}`
              : "Bổ sung khoản lãi chưa có trên sao kê, chênh lệch tỷ giá hoặc ghi chú giải trình cho kế toán"
        }
        size="md"
        footer={
          <>
            {editingNote && (
              <AppButton
                variant="danger"
                leftIcon="trash"
                disabled={saving}
                onClick={() => void handleDelete(editingNote)}
              >
                Xóa
              </AppButton>
            )}
            <AppButton variant="secondary" onClick={() => setModalOpen(false)} disabled={saving}>
              Hủy
            </AppButton>
            <AppButton variant="primary" loading={saving} onClick={() => void handleSave()}>
              {editingNote ? "Lưu thay đổi" : "Lưu ghi chú"}
            </AppButton>
          </>
        }
      >
        <div className="ui-stack--md">
          <div className="ui-grid-2">
            <FormField label="Ngày ghi nhận">
              <input
                type="date"
                className="ui-input"
                value={entryDate}
                onChange={(e) => setEntryDate(e.target.value)}
              />
            </FormField>
            <FormField label="Phân loại khoản mục">
              <select
                aria-label="Phân loại doanh thu tài chính"
                className="ui-select"
                value={kind}
                onChange={(e) => {
                  const next = e.target.value as FinancialRevenueNoteKind;
                  setKind(next);
                  if (next === "tx_note") {
                    setIncludeInTotal(false);
                  } else if (Number(amountStr) !== 0) {
                    setIncludeInTotal(true);
                  }
                }}
              >
                {(Object.entries(NOTE_KIND_META) as [FinancialRevenueNoteKind, { label: string }][]).map(
                  ([k, v]) => (
                    <option key={k} value={k}>
                      {v.label}
                    </option>
                  ),
                )}
              </select>
            </FormField>
          </div>

          <FormField label="Tiêu đề ngắn">
            <input
              type="text"
              className="ui-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="VD: Lãi KKH TCB cuối ngày 31/12/2026 / Lãi chênh lệch tỷ giá lô NK..."
            />
          </FormField>

          <div className="ui-grid-2">
            <FormField label="Số tiền (VND · để 0 nếu chỉ ghi chú)">
              <input
                type="number"
                className="ui-input"
                value={amountStr}
                onChange={(e) => {
                  setAmountStr(e.target.value);
                  if (kind !== "tx_note" && Number(e.target.value) !== 0) {
                    setIncludeInTotal(true);
                  }
                }}
              />
            </FormField>
            <FormField label="Ngân hàng">
              <input
                type="text"
                className="ui-input"
                value={bankCode}
                onChange={(e) => setBankCode(e.target.value)}
                placeholder="TCB / VCB / ..."
              />
            </FormField>
          </div>

          <div className="ui-grid-2">
            <FormField label="Số tài khoản thanh toán">
              <input
                type="text"
                className="ui-input"
                value={accountNumber}
                onChange={(e) => setAccountNumber(e.target.value)}
                placeholder="79713 / 0751000048509"
              />
            </FormField>
            <FormField label="Số sổ tiết kiệm (STK · tùy chọn)">
              <input
                type="text"
                className="ui-input"
                value={depositAccount}
                onChange={(e) => setDepositAccount(e.target.value)}
                placeholder="14901133769005"
              />
            </FormField>
          </div>

          <label className="ui-inline ui-text-sm">
            <input
              type="checkbox"
              checked={includeInTotal}
              onChange={(e) => setIncludeInTotal(e.target.checked)}
            />
            <span>
              <strong>Cộng số tiền này vào tổng Doanh thu tài chính (TK 515)</strong> (bỏ tick nếu chỉ là ghi chú giải trình để không tính trùng sao kê)
            </span>
          </label>

          <FormField label="Nội dung ghi chú chi tiết">
            <textarea
              rows={3}
              className="ui-input"
              value={noteBody}
              onChange={(e) => setNoteBody(e.target.value)}
              placeholder="Ghi chú căn cứ tính lãi, chứng từ đối chiếu hoặc hướng dẫn kế toán hạch toán TK 515..."
            />
          </FormField>
        </div>
      </AppModal>
    </>
  );
}
