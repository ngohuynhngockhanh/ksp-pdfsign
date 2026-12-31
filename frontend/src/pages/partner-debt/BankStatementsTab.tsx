import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  api,
  type BankContinuityReport,
  type BankStatementItem,
  type BankTransactionItem,
  type PartnerDebtCardReconResp,
  type PartnerDebtCustomsReconResp,
  type PartnerListItem,
} from "../../api";
import {
  AppButton,
  AppIcon,
  AppModal,
  DataView,
  EmptyState,
  FilterBar,
  FormField,
  InlineAlert,
  SectionCard,
  StatusBadge,
} from "../../components/ui";
import {
  TX_CATEGORY_LABELS,
  fmtDateVn,
  fmtNum,
  fmtVnd,
  txCategoryShortLabel,
  txCategoryTone,
} from "./helpers";
import { FinancialRevenueSection } from "./FinancialRevenueSection";

interface BankStatementsTabProps {
  initialUnmappedOnly?: boolean;
  fromDate?: string;
  toDate?: string;
  onChanged: () => void;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
}

export function BankStatementsTab({
  initialUnmappedOnly = false,
  fromDate,
  toDate,
  onChanged,
  onNotify,
}: BankStatementsTabProps) {
  const [stmts, setStmts] = useState<BankStatementItem[]>([]);
  const [continuity, setContinuity] = useState<BankContinuityReport | null>(null);
  const [cardRecon, setCardRecon] = useState<PartnerDebtCardReconResp | null>(null);
  const [cardMerchantFilter, setCardMerchantFilter] = useState("");
  const [cardViewMode, setCardViewMode] = useState<"pairs" | "open" | "unmatched">("pairs");
  const [showAllCardRows, setShowAllCardRows] = useState(false);
  const [customsRecon, setCustomsRecon] = useState<PartnerDebtCustomsReconResp | null>(null);
  const [customsViewMode, setCustomsViewMode] = useState<"decls" | "transit">("decls");
  const [showAllCustomsRows, setShowAllCustomsRows] = useState(false);
  const [txs, setTxs] = useState<BankTransactionItem[]>([]);
  const [totalTxs, setTotalTxs] = useState(0);
  const [partners, setPartners] = useState<PartnerListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);

  // Filters
  const [statementId, setStatementId] = useState<number | null>(null);
  const [unmappedOnly, setUnmappedOnly] = useState(initialUnmappedOnly);
  const [category, setCategory] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 50;

  // Map transaction modal
  const [editingTx, setEditingTx] = useState<BankTransactionItem | null>(null);
  const [mapMst, setMapMst] = useState("");
  const [mapCategory, setMapCategory] = useState("partner_ar");
  const [mapNote, setMapNote] = useState("");
  const [rememberAcct, setRememberAcct] = useState(true);
  const [rememberName, setRememberName] = useState(false);

  useEffect(() => {
    setUnmappedOnly(initialUnmappedOnly);
  }, [initialUnmappedOnly]);

  const loadStatementsAndPartners = useCallback(async () => {
    try {
      const [stRes, pRes, cRes, custRes] = await Promise.all([
        api.partnerDebtBankStatements(),
        api.partnerDebtPartners(),
        api.partnerDebtCardReconciliation({ from_date: fromDate, to_date: toDate }),
        api.partnerDebtCustomsReconciliation({ from_date: fromDate, to_date: toDate }),
      ]);
      setStmts(stRes.items);
      setContinuity(stRes.continuity);
      setPartners(pRes.items);
      setCardRecon(cRes);
      setCustomsRecon(custRes);
    } catch (e) {
      onNotify((e as Error).message, "danger");
    }
  }, [fromDate, toDate, onNotify]);

  const loadTxs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.partnerDebtBankTransactions({
        statement_id: statementId ?? undefined,
        from_date: statementId === null ? fromDate || undefined : undefined,
        to_date: statementId === null ? toDate || undefined : undefined,
        unmapped_only: unmappedOnly,
        category: category || undefined,
        q: q.trim() || undefined,
        limit,
        offset,
      });
      setTxs(res.items);
      setTotalTxs(res.total);
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setLoading(false);
    }
  }, [statementId, fromDate, toDate, unmappedOnly, category, q, offset, onNotify]);

  useEffect(() => {
    setOffset(0);
  }, [fromDate, toDate]);

  useEffect(() => {
    loadStatementsAndPartners();
  }, [loadStatementsAndPartners]);

  useEffect(() => {
    loadTxs();
  }, [loadTxs]);

  const handleSyncDrive = async () => {
    setBusy(true);
    try {
      const res = await api.partnerDebtSyncDrive(["2025", "2026"]);
      await Promise.all([loadStatementsAndPartners(), loadTxs()]);
      onChanged();
      onNotify(
        `Đồng bộ Drive xong: thêm ${res.files_imported} tệp sao kê, ${res.transactions_inserted} giao dịch mới.`,
        res.errors.length ? "danger" : "success",
      );
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true);
    try {
      const res = await api.partnerDebtImportStatement(file);
      await Promise.all([loadStatementsAndPartners(), loadTxs()]);
      onChanged();
      onNotify(
        res.status === "duplicate_file"
          ? `Tệp ${res.filename} đã tồn tại trong hệ thống.`
          : `Đã nạp ${res.filename}: +${res.inserted_txs} giao dịch mới (${res.verify_note || "OK"}).`,
        "success",
      );
    } catch (err) {
      onNotify((err as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleRematch = async () => {
    setBusy(true);
    try {
      const res = await api.partnerDebtRematch(false);
      await Promise.all([loadStatementsAndPartners(), loadTxs()]);
      onChanged();
      onNotify(`Đã ghép tự động ${res.mapped} GD (còn ${res.unmapped} GD chờ gán tay).`, "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const openMapModal = (tx: BankTransactionItem) => {
    setEditingTx(tx);
    setMapMst(tx.partner_mst_norm || "");
    const defaultCat =
      tx.category && tx.category !== "unclassified"
        ? tx.category
        : (tx.credit_amount || 0) > 0
          ? "partner_ar"
          : "partner_ap";
    setMapCategory(defaultCat);
    setMapNote(tx.note || "");
    setRememberAcct(Boolean(tx.counterparty_account));
    setRememberName(false);
  };

  const handleSaveTxMap = async () => {
    if (!editingTx) return;
    setBusy(true);
    try {
      await api.partnerDebtUpdateTransaction(editingTx.id, {
        partner_mst: mapMst,
        category: mapCategory,
        note: mapNote,
        remember_account: Boolean(mapMst && rememberAcct),
        remember_name: Boolean(mapMst && rememberName),
      });
      setEditingTx(null);
      await Promise.all([loadStatementsAndPartners(), loadTxs()]);
      onChanged();
      onNotify("Đã cập nhật phân loại giao dịch & đồng bộ công nợ", "success");
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="ui-stack--md">
      <SectionCard
        title="Sao kê Ngân hàng Đã nạp"
        icon="banknote"
        padding="flush"
        actions={
          <div className="pd-bank-actions">
            <AppButton
              size="sm"
              variant="primary"
              leftIcon="cloud-download"
              loading={busy}
              onClick={handleSyncDrive}
            >
              Đồng bộ Drive (2025–2026)
            </AppButton>
            <label className="ui-btn ui-btn--secondary ui-btn--sm ui-clickable">
              <AppIcon name="upload" size={14} />
              <span>Nạp file</span>
              <input
                type="file"
                accept=".xlsx,.xls,.csv"
                hidden
                onChange={handleFileUpload}
              />
            </label>
            <AppButton
              size="sm"
              variant="secondary"
              leftIcon="refresh"
              loading={busy}
              onClick={handleRematch}
            >
              Ghép lại
            </AppButton>
          </div>
        }
      >
        {continuity && (
          <div className="ui-pad-3">
            {continuity.ok ? (
              <div className="pd-continuity-bar" role="status">
                <div className="pd-continuity-main">
                  <AppIcon name="check-circle" size={15} />
                  <span className="pd-continuity-title">
                    Mạch số dư sao kê liên tục không đứt đoạn
                  </span>
                  <span className="pd-continuity-accounts">
                    {continuity.accounts
                      .map(
                        (a) =>
                          `${a.bank_code} ${a.account_number}: ${a.statement_count} tệp (${fmtDateVn(a.period_from)} – ${fmtDateVn(a.period_to)})`,
                      )
                      .join(" · ")}
                  </span>
                </div>
              </div>
            ) : (
              <InlineAlert tone="warning" title="Cảnh báo kiểm tra liên tục sao kê">
                {continuity.issues.map((iss, idx) => (
                  <div key={idx}>{iss.message}</div>
                ))}
              </InlineAlert>
            )}
          </div>
        )}

        <DataView
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            stmts.length === 0 ? (
              <EmptyState
                icon="upload"
                title="Chưa có tệp sao kê ngân hàng nào"
                description="Nhấn Đồng bộ Drive (2025–2026) hoặc tải lên file Excel/CSV xuất từ Techcombank/Vietcombank."
                compact
              />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table pd-stmt-table">
              <thead>
                <tr>
                  <th>Ngân hàng / STK</th>
                  <th className="pd-stmt-file-col">Tên tệp</th>
                  <th>Kỳ sao kê</th>
                  <th className="col-num">Đầu kỳ</th>
                  <th className="col-num">Cuối kỳ</th>
                  <th className="col-num">Số GD</th>
                  <th>Số dư</th>
                </tr>
              </thead>
              <tbody>
                {stmts.map((s) => (
                  <tr
                    key={s.id}
                    className={`ui-clickable${statementId === s.id ? " ui-row-selected" : ""}`}
                    onClick={() => {
                      setStatementId((prev) => (prev === s.id ? null : s.id));
                      setOffset(0);
                    }}
                  >
                    <td className="ui-nowrap">
                      <div>
                        <StatusBadge tone="brand" size="sm">
                          {s.bank_code}
                        </StatusBadge>
                      </div>
                      <div className="ui-mono ui-text-xs ui-mt-1">{s.account_number}</div>
                    </td>
                    <td className="pd-stmt-file-col">
                      <div className="ui-text-semibold pd-stmt-file-text" title={s.filename}>
                        {s.filename}
                      </div>
                      {s.drive_path && (
                        <div className="ui-muted pd-stmt-file-text" title={s.drive_path}>
                          {s.drive_path}
                        </div>
                      )}
                    </td>
                    <td className="ui-nowrap">
                      {fmtDateVn(s.period_from)} – {fmtDateVn(s.period_to)}
                    </td>
                    <td className="col-num">
                      <span className="pd-amt">{fmtVnd(s.opening_balance)}</span>
                    </td>
                    <td className="col-num">
                      <span className="pd-amt">{fmtVnd(s.closing_balance)}</span>
                    </td>
                    <td className="col-num">
                      <span className="pd-amt">{s.tx_count}</span>
                      {s.unmapped_count > 0 && (
                        <div className="pd-amt--danger ui-text-xs ui-nowrap">
                          {s.unmapped_count} chưa khớp
                        </div>
                      )}
                    </td>
                    <td className="ui-nowrap">
                      <StatusBadge tone={s.balance_verified ? "success" : "danger"} size="sm">
                        {s.balance_verified ? "Khớp 100%" : "Lệch số dư"}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {stmts.map((s) => (
                <article
                  key={s.id}
                  className={`pd-stmt-card${statementId === s.id ? " is-active" : ""}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    setStatementId((prev) => (prev === s.id ? null : s.id));
                    setOffset(0);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setStatementId((prev) => (prev === s.id ? null : s.id));
                      setOffset(0);
                    }
                  }}
                >
                  <div className="pd-card-top">
                    <div className="pd-card-ids">
                      <StatusBadge tone="brand" size="sm">
                        {s.bank_code}
                      </StatusBadge>
                      <span className="pd-mst-code">{s.account_number}</span>
                    </div>
                    <StatusBadge tone={s.balance_verified ? "success" : "danger"} size="sm">
                      {s.balance_verified ? "Khớp 100%" : "Lệch số dư"}
                    </StatusBadge>
                  </div>
                  <div className="pd-stmt-filename">{s.filename}</div>
                  <div className="ui-muted">
                    Kỳ: {fmtDateVn(s.period_from)} – {fmtDateVn(s.period_to)}
                  </div>
                  <div className="pd-card-stats">
                    <div className="pd-stat-cell">
                      <span className="pd-stat-label">Đầu kỳ</span>
                      <strong className="pd-stat-val">{fmtVnd(s.opening_balance)}</strong>
                    </div>
                    <div className="pd-stat-cell">
                      <span className="pd-stat-label">Cuối kỳ</span>
                      <strong className="pd-stat-val">{fmtVnd(s.closing_balance)}</strong>
                    </div>
                    <div className="pd-stat-cell">
                      <span className="pd-stat-label">Số GD</span>
                      <strong className="pd-stat-val">{s.tx_count} GD</strong>
                    </div>
                  </div>
                  {s.unmapped_count > 0 && (
                    <div className="pd-card-foot">
                      <span className="pd-amt--danger ui-text-xs">
                        {s.unmapped_count} GD chưa khớp MST
                      </span>
                      <span>Bấm để lọc sao kê</span>
                    </div>
                  )}
                </article>
              ))}
            </div>
          }
        />
      </SectionCard>

      {cardRecon && (cardRecon.kpi.debit_count > 0 || cardRecon.kpi.refund_count > 0) && (() => {
        const filteredPairs = cardMerchantFilter
          ? cardRecon.pairs.filter((p) => p.merchant_key === cardMerchantFilter)
          : cardRecon.pairs;
        const filteredOpen = cardMerchantFilter
          ? cardRecon.open_debits.filter((d) => d.merchant_key === cardMerchantFilter)
          : cardRecon.open_debits;
        const filteredUnmatched = cardMerchantFilter
          ? cardRecon.unmatched_refunds.filter((r) => r.merchant_key === cardMerchantFilter)
          : cardRecon.unmatched_refunds;

        const effectiveMode =
          cardViewMode === "unmatched" && filteredUnmatched.length === 0
            ? filteredPairs.length > 0
              ? "pairs"
              : "open"
            : cardViewMode === "pairs" && filteredPairs.length === 0 && filteredOpen.length > 0
              ? "open"
              : cardViewMode;

        const activeTotal =
          effectiveMode === "pairs"
            ? filteredPairs.length
            : effectiveMode === "open"
              ? filteredOpen.length
              : filteredUnmatched.length;
        const visiblePairs = showAllCardRows ? filteredPairs : filteredPairs.slice(0, 5);
        const visibleOpen = showAllCardRows ? filteredOpen : filteredOpen.slice(0, 5);
        const visibleUnmatched = showAllCardRows ? filteredUnmatched : filteredUnmatched.slice(0, 5);

        const chBadge = (ch: string) => (ch === "pos" ? "POS" : ch === "internet" ? "Internet" : "Thẻ");

        return (
          <SectionCard
            title="Đối chiếu Thẻ POS / Internet & Hoàn thẻ"
            icon="credit-card"
            padding="flush"
          >
            <div className="ui-pad-3 ui-stack--sm">
              <div className="pd-indiv-kpi-grid">
                <div className="pd-substat-box">
                  <span className="pd-substat-label">Chi qua thẻ</span>
                  <strong className="pd-substat-val">{fmtVnd(cardRecon.kpi.debit_total)}</strong>
                  <span className="pd-substat-sub">{cardRecon.kpi.debit_count} giao dịch</span>
                </div>
                <div className="pd-substat-box is-ok">
                  <span className="pd-substat-label">Đã hoàn thẻ</span>
                  <strong className="pd-substat-val pd-amt--success">{fmtVnd(cardRecon.kpi.refund_total)}</strong>
                  <span className="pd-substat-sub">{cardRecon.kpi.paired_count} cặp đối ứng</span>
                </div>
                <div className="pd-substat-box">
                  <span className="pd-substat-label">Chi ròng qua thẻ</span>
                  <strong className="pd-substat-val">{fmtVnd(cardRecon.kpi.net_spend_total)}</strong>
                  <span className="pd-substat-sub">{cardRecon.open_debits.length} GD chưa hoàn</span>
                </div>
                <div className={`pd-substat-box${cardRecon.kpi.unmatched_refund_count > 0 ? " is-warn" : " is-ok"}`}>
                  <span className="pd-substat-label">Hoàn chưa khớp</span>
                  <strong className="pd-substat-val">{cardRecon.kpi.unmatched_refund_count} GD</strong>
                  <span className="pd-substat-sub">
                    {cardRecon.kpi.unmatched_refund_count === 0 ? "Khớp đủ 100%" : "Cần kiểm tra kỳ trước"}
                  </span>
                </div>
              </div>

              <div className="pd-card-recon-merchants">
                <button
                  type="button"
                  className={`pd-chip${cardMerchantFilter === "" ? " is-active" : ""}`}
                  onClick={() => {
                    setCardMerchantFilter("");
                    setShowAllCardRows(false);
                  }}
                >
                  Tất cả ({cardRecon.merchants.length})
                </button>
                {cardRecon.merchants.map((m) => {
                  const active = cardMerchantFilter === m.merchant_key;
                  return (
                    <button
                      key={`${m.merchant_key}-${m.card_mask}`}
                      type="button"
                      className={`pd-chip pd-card-recon-pill${active ? " is-active" : ""}${m.status === "refunded_all" ? " pd-chip--success" : ""}`}
                      onClick={() => {
                        setCardMerchantFilter(active ? "" : m.merchant_key);
                        setShowAllCardRows(false);
                      }}
                    >
                      <span>{m.merchant_name}</span>
                      {m.card_mask && <span className="ui-muted ui-mono">{m.card_mask}</span>}
                      <span>
                        {m.paired_count > 0 ? `${m.paired_count} cặp` : `${m.debit_count} GD`} · Ròng {fmtVnd(m.net_spend)}
                      </span>
                      {m.status === "refunded_all" && (
                        <StatusBadge tone="success" size="sm">
                          Hoàn đủ 100%
                        </StatusBadge>
                      )}
                    </button>
                  );
                })}
              </div>

              <div className="pd-card-recon-modes">
                <button
                  type="button"
                  className={`pd-chip${effectiveMode === "pairs" ? " is-active pd-chip--success" : ""}`}
                  onClick={() => {
                    setCardViewMode("pairs");
                    setShowAllCardRows(false);
                  }}
                >
                  Cặp Chi ↔ Hoàn ({filteredPairs.length})
                </button>
                <button
                  type="button"
                  className={`pd-chip${effectiveMode === "open" ? " is-active pd-chip--info" : ""}`}
                  onClick={() => {
                    setCardViewMode("open");
                    setShowAllCardRows(false);
                  }}
                >
                  Chi ròng chưa hoàn ({filteredOpen.length})
                </button>
                {filteredUnmatched.length > 0 && (
                  <button
                    type="button"
                    className={`pd-chip${effectiveMode === "unmatched" ? " is-active pd-chip--warning" : ""}`}
                    onClick={() => {
                      setCardViewMode("unmatched");
                      setShowAllCardRows(false);
                    }}
                  >
                    Hoàn chưa khớp ({filteredUnmatched.length})
                  </button>
                )}
              </div>
            </div>

            {effectiveMode === "pairs" ? (
              <DataView
                tableClassName="ui-table-scroll-wrap pd-table-wrap"
                empty={
                  visiblePairs.length === 0 ? (
                    <EmptyState icon="credit-card" title="Chưa có cặp Chi ↔ Hoàn nào" compact />
                  ) : undefined
                }
                desktop={
                  <table className="ui-table pd-table pd-card-recon-table">
                    <thead>
                      <tr>
                        <th>Merchant / Thẻ</th>
                        <th>Lệnh Chi (POS / Net)</th>
                        <th>Lệnh Hoàn (CREDIT/REV)</th>
                        <th className="col-num">Số tiền đối ứng</th>
                        <th>Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visiblePairs.map((p) => (
                        <tr key={p.pair_id}>
                          <td>
                            <div className="pd-card-recon-cell-title">
                              <span className="ui-text-semibold">{p.merchant_name}</span>
                              <StatusBadge tone="info" size="sm">
                                {chBadge(p.channel)}
                              </StatusBadge>
                            </div>
                            <div className="ui-muted ui-mono ui-text-xs">{p.card_mask || "—"}</div>
                          </td>
                          <td>
                            <div className="ui-nowrap">
                              <strong>{fmtDateVn(p.debit_tx.txn_date)}</strong>{" "}
                              <span className="ui-muted ui-mono">{p.debit_tx.reference_number}</span>
                            </div>
                            <div className="ui-muted ui-mono ui-text-xs">
                              {p.debit_tx.app_code ? `APPCODE ${p.debit_tx.app_code}` : ""}
                              {p.debit_tx.tid ? ` · TID ${p.debit_tx.tid}` : ""}
                            </div>
                          </td>
                          <td>
                            <div className="ui-nowrap">
                              <strong>{fmtDateVn(p.refund_tx.txn_date)}</strong>{" "}
                              <span className="ui-muted">(+{p.days_to_refund} ngày)</span>{" "}
                              <span className="ui-muted ui-mono">{p.refund_tx.reference_number}</span>
                            </div>
                            <div className="ui-muted ui-mono ui-text-xs">
                              {p.refund_tx.app_code ? `APP ${p.refund_tx.app_code}` : ""}
                              {p.refund_tx.arn ? ` · ARN ${p.refund_tx.arn}` : ""}
                            </div>
                          </td>
                          <td className="col-num">
                            <span className="pd-amt pd-amt--success">{fmtVnd(p.amount)}</span>
                          </td>
                          <td className="ui-nowrap">
                            <StatusBadge tone="success" size="sm">
                              Đã hoàn 100%
                            </StatusBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                }
                mobileCards={
                  <div className="pd-card-list">
                    {visiblePairs.map((p) => (
                      <article key={p.pair_id} className="pd-card">
                        <div className="pd-card-top">
                          <div className="pd-card-ids">
                            <span className="ui-text-semibold">{p.merchant_name}</span>
                            <StatusBadge tone="info" size="sm">
                              {chBadge(p.channel)}
                            </StatusBadge>
                            {p.card_mask && <span className="pd-mst-code">{p.card_mask}</span>}
                          </div>
                          <StatusBadge tone="success" size="sm">
                            Đã hoàn 100%
                          </StatusBadge>
                        </div>
                        <div className="pd-card-recon-pair-rows">
                          <div>
                            <span className="ui-muted">Chi:</span> {fmtDateVn(p.debit_tx.txn_date)} ·{" "}
                            <span className="ui-mono">{p.debit_tx.reference_number}</span>
                            {p.debit_tx.app_code ? ` · APPCODE ${p.debit_tx.app_code}` : ""}
                          </div>
                          <div>
                            <span className="ui-muted">Hoàn (+{p.days_to_refund}N):</span>{" "}
                            {fmtDateVn(p.refund_tx.txn_date)} ·{" "}
                            <span className="ui-mono">{p.refund_tx.reference_number}</span>
                            {p.refund_tx.arn ? ` · ARN ${p.refund_tx.arn}` : ""}
                          </div>
                        </div>
                        <div className="pd-card-foot">
                          <span className="ui-muted">Đối ứng ròng 0 đ</span>
                          <strong className="pd-amt pd-amt--success">{fmtVnd(p.amount)}</strong>
                        </div>
                      </article>
                    ))}
                  </div>
                }
              />
            ) : (
              (() => {
                const list = effectiveMode === "open" ? visibleOpen : visibleUnmatched;
                const isRefundList = effectiveMode === "unmatched";
                return (
                  <DataView
                    tableClassName="ui-table-scroll-wrap pd-table-wrap"
                    empty={
                      list.length === 0 ? (
                        <EmptyState
                          icon="check-circle"
                          title={isRefundList ? "Không có lệnh hoàn nào chưa khớp" : "Không có giao dịch thẻ nào chưa hoàn"}
                          compact
                        />
                      ) : undefined
                    }
                    desktop={
                      <table className="ui-table pd-table">
                        <thead>
                          <tr>
                            <th>Ngày / Bút toán</th>
                            <th>Merchant / Thẻ</th>
                            <th>Diễn giải / Mã chuẩn chi</th>
                            <th className="col-num">Số tiền</th>
                            <th>Trạng thái</th>
                          </tr>
                        </thead>
                        <tbody>
                          {list.map((tx) => (
                            <tr key={tx.id}>
                              <td className="ui-nowrap">
                                <div>{fmtDateVn(tx.txn_date)}</div>
                                <div className="ui-muted ui-mono">{tx.reference_number}</div>
                              </td>
                              <td>
                                <div className="pd-card-recon-cell-title">
                                  <span className="ui-text-semibold">{tx.merchant_name}</span>
                                  <StatusBadge tone="info" size="sm">
                                    {chBadge(tx.channel)}
                                  </StatusBadge>
                                </div>
                                <div className="ui-muted ui-mono ui-text-xs">{tx.card_mask || "—"}</div>
                              </td>
                              <td className="ui-wrap">
                                <div>{tx.description}</div>
                                {(tx.app_code || tx.arn) && (
                                  <div className="ui-muted ui-mono ui-text-xs">
                                    {tx.app_code ? `APPCODE ${tx.app_code}` : ""}
                                    {tx.arn ? ` · ARN ${tx.arn}` : ""}
                                  </div>
                                )}
                              </td>
                              <td className="col-num">
                                <span className={`pd-amt ${isRefundList ? "pd-amt--success" : "pd-amt--brand"}`}>
                                  {fmtVnd(tx.amount)}
                                </span>
                              </td>
                              <td className="ui-nowrap">
                                <StatusBadge tone={isRefundList ? "warning" : "info"} size="sm">
                                  {isRefundList ? "Hoàn chưa ghép" : "Chi ròng"}
                                </StatusBadge>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    }
                    mobileCards={
                      <div className="pd-card-list">
                        {list.map((tx) => (
                          <article key={tx.id} className="pd-card">
                            <div className="pd-card-top">
                              <span className="ui-muted ui-mono">
                                {fmtDateVn(tx.txn_date)} · {tx.reference_number}
                              </span>
                              <StatusBadge tone={isRefundList ? "warning" : "info"} size="sm">
                                {isRefundList ? "Hoàn chưa ghép" : "Chi ròng"}
                              </StatusBadge>
                            </div>
                            <div className="pd-card-name">
                              {tx.merchant_name} · {chBadge(tx.channel)} {tx.card_mask}
                            </div>
                            <div className="ui-muted ui-wrap">{tx.description}</div>
                            <div className="pd-card-foot">
                              <span className="ui-muted ui-mono">
                                {tx.app_code ? `APPCODE ${tx.app_code}` : ""}
                              </span>
                              <strong className={`pd-amt ${isRefundList ? "pd-amt--success" : "pd-amt--brand"}`}>
                                {fmtVnd(tx.amount)}
                              </strong>
                            </div>
                          </article>
                        ))}
                      </div>
                    }
                  />
                );
              })()
            )}

            {activeTotal > 5 && (
              <div className="pd-list-footer">
                <span>
                  Đang hiển thị {Math.min(showAllCardRows ? activeTotal : 5, activeTotal)} / {activeTotal} mục
                </span>
                <AppButton
                  size="sm"
                  variant="secondary"
                  onClick={() => setShowAllCardRows((prev) => !prev)}
                >
                  {showAllCardRows ? "Thu gọn" : `Xem tất cả ${activeTotal} mục`}
                </AppButton>
              </div>
            )}
          </SectionCard>
        );
      })()}

      {customsRecon && (customsRecon.kpi.decl_count > 0 || customsRecon.kpi.in_transit_count > 0) && (() => {
        const decls = customsRecon.declarations;
        const transit = customsRecon.in_transit_payments;
        const effectiveMode =
          customsViewMode === "decls" && decls.length === 0 && transit.length > 0 ? "transit" : customsViewMode;
        const activeTotal = effectiveMode === "decls" ? decls.length : transit.length;
        const visibleDecls = showAllCustomsRows ? decls : decls.slice(0, 5);
        const visibleTransit = showAllCustomsRows ? transit : transit.slice(0, 5);

        const chLabel = (ch: string) =>
          ch === "tt_usd" ? "TT USD" : ch === "card_alibaba" ? "Thẻ Alibaba" : "Chưa khớp";

        return (
          <SectionCard
            title="Đối chiếu Tờ khai Nhập khẩu (USD TT & Thẻ Alibaba)"
            icon="globe"
            padding="flush"
          >
            <div className="ui-pad-3 ui-stack--sm">
              <div className="pd-indiv-kpi-grid">
                <div className="pd-substat-box">
                  <span className="pd-substat-label">Tờ khai NK trong kỳ</span>
                  <strong className="pd-substat-val">{fmtVnd(customsRecon.kpi.total_decl_customs_vnd)}</strong>
                  <span className="pd-substat-sub">
                    {customsRecon.kpi.decl_count} TK · {customsRecon.kpi.total_decl_fx_usd.toLocaleString("en-US", { maximumFractionDigits: 2 })} USD
                  </span>
                </div>
                <div className={`pd-substat-box ${customsRecon.kpi.unpaid_decl_count === 0 ? "is-ok" : "is-warn"}`}>
                  <span className="pd-substat-label">Đã khớp thanh toán</span>
                  <strong className="pd-substat-val pd-amt--success">{fmtVnd(customsRecon.kpi.matched_bank_paid_vnd)}</strong>
                  <span className="pd-substat-sub">
                    {customsRecon.kpi.matched_decl_count}/{customsRecon.kpi.decl_count} TK ({customsRecon.kpi.tt_matched_count} TT ·{" "}
                    {customsRecon.kpi.card_matched_count} Thẻ)
                  </span>
                </div>
                <div className={`pd-substat-box ${customsRecon.kpi.in_transit_count > 0 ? "is-warn" : ""}`}>
                  <span className="pd-substat-label">TT trước / Chờ tờ khai</span>
                  <strong className="pd-substat-val">{fmtVnd(customsRecon.kpi.in_transit_paid_vnd)}</strong>
                  <span className="pd-substat-sub">
                    {customsRecon.kpi.in_transit_count} lệnh chờ TK · Phí NH {fmtVnd(customsRecon.kpi.total_wire_fee_vnd)}
                  </span>
                </div>
                <div
                  className={`pd-substat-box ${customsRecon.kpi.tax_paid_decl_count === customsRecon.kpi.decl_count ? "is-ok" : "is-warn"}`}
                >
                  <span className="pd-substat-label">Thuế & Phí HQ (HQDT)</span>
                  <strong className="pd-substat-val">
                    {fmtVnd(customsRecon.kpi.total_customs_tax_paid_vnd + customsRecon.kpi.total_customs_fee_paid_vnd)}
                  </strong>
                  <span className="pd-substat-sub">
                    Nộp thuế {customsRecon.kpi.tax_paid_decl_count}/{customsRecon.kpi.decl_count} TK
                  </span>
                </div>
              </div>

              <div className="pd-card-recon-modes">
                <button
                  type="button"
                  className={`pd-chip${effectiveMode === "decls" ? " is-active pd-chip--success" : ""}`}
                  onClick={() => {
                    setCustomsViewMode("decls");
                    setShowAllCustomsRows(false);
                  }}
                >
                  Tờ khai NK ({decls.length})
                </button>
                <button
                  type="button"
                  className={`pd-chip${effectiveMode === "transit" ? " is-active pd-chip--warning" : ""}`}
                  onClick={() => {
                    setCustomsViewMode("transit");
                    setShowAllCustomsRows(false);
                  }}
                >
                  Đã TT chờ tờ khai ({transit.length})
                </button>
              </div>
            </div>

            {effectiveMode === "decls" ? (
              <DataView
                tableClassName="ui-table-scroll-wrap pd-table-wrap"
                empty={
                  visibleDecls.length === 0 ? (
                    <EmptyState icon="globe" title="Chưa có tờ khai nhập khẩu trong kỳ" compact />
                  ) : undefined
                }
                desktop={
                  <table className="ui-table pd-table">
                    <thead>
                      <tr>
                        <th>Số Tờ khai / Hóa đơn</th>
                        <th>NCC Nước ngoài</th>
                        <th className="col-num">Trị giá TK</th>
                        <th className="col-num">Thanh toán NH</th>
                        <th className="col-num">Thuế & Phí HQ</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleDecls.map((d) => (
                        <tr key={d.decl_id}>
                          <td>
                            <div className="ui-mono ui-text-semibold">{d.so_to_khai}</div>
                            <div className="ui-text-xs ui-muted">
                              {d.date_vn} · {d.so_hoa_don}
                            </div>
                            {d.folder_name && <div className="ui-text-xs pd-amt--brand">{d.folder_name}</div>}
                          </td>
                          <td>
                            <div className="ui-text-semibold">{d.nguoi_xk}</div>
                            <div className="ui-text-xs ui-muted">
                              {d.match_reason || "—"}
                            </div>
                          </td>
                          <td className="col-num">
                            <div className="pd-amt">{fmtVnd(d.decl_customs_vnd)}</div>
                            <div className="ui-text-xs ui-muted ui-mono">
                              {d.decl_fx_total.toLocaleString("en-US", { maximumFractionDigits: 2 })} {d.nguyen_te} @ {fmtNum(d.ti_gia)}
                            </div>
                          </td>
                          <td className="col-num">
                            <div className="pd-card-recon-cell-title" style={{ justifyContent: "flex-end" }}>
                              <StatusBadge
                                tone={d.payment_channel === "tt_usd" ? "brand" : d.payment_channel === "card_alibaba" ? "info" : "warning"}
                                size="sm"
                              >
                                {chLabel(d.payment_channel)}
                              </StatusBadge>
                              <span className="pd-amt pd-amt--success">
                                {d.paid_bank_vnd > 0 ? fmtVnd(d.paid_bank_vnd) : "—"}
                              </span>
                            </div>
                            {d.payment_txs.map((ptx) => (
                              <div key={ptx.id} className="ui-text-xs ui-muted ui-mono">
                                {ptx.date_vn} · {ptx.reference_number}
                                {ptx.fx_amount > 0 ? ` (${ptx.fx_amount} ${ptx.currency} @ ${fmtNum(ptx.fx_rate)})` : ""}
                              </div>
                            ))}
                            {d.wire_fee_vnd > 0 && (
                              <div className="ui-text-xs ui-muted">Phí TT NH: {fmtVnd(d.wire_fee_vnd)}</div>
                            )}
                          </td>
                          <td className="col-num">
                            <div>
                              <StatusBadge tone={d.tax_status === "paid" ? "success" : "warning"} size="sm">
                                {d.tax_status === "paid" ? "Đã nộp thuế" : "Chưa đủ thuế"}
                              </StatusBadge>
                            </div>
                            <div className="ui-text-xs ui-muted ui-mt-1">
                              Thuế: <strong>{fmtVnd(d.customs_tax_paid)}</strong>
                            </div>
                            {d.customs_fee_paid > 0 && (
                              <div className="ui-text-xs ui-muted">Phí HQ: {fmtVnd(d.customs_fee_paid)}</div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                }
                mobileCards={
                  <div className="pd-card-list">
                    {visibleDecls.map((d) => (
                      <article key={d.decl_id} className="pd-card">
                        <div className="pd-card-top">
                          <div className="pd-card-ids">
                            <span className="pd-mst-code">{d.so_to_khai}</span>
                            <span className="ui-muted ui-mono">{d.date_vn}</span>
                          </div>
                          <StatusBadge
                            tone={d.payment_channel === "tt_usd" ? "brand" : d.payment_channel === "card_alibaba" ? "info" : "warning"}
                            size="sm"
                          >
                            {chLabel(d.payment_channel)}
                          </StatusBadge>
                        </div>
                        <div className="pd-card-name">{d.nguoi_xk}</div>
                        <div className="ui-text-xs ui-muted">
                          {d.so_hoa_don}
                          {d.folder_name ? ` · ${d.folder_name}` : ""}
                        </div>
                        <div className="pd-card-stats">
                          <div className="pd-stat-cell">
                            <span className="pd-stat-label">Trị giá TK</span>
                            <strong className="pd-stat-val">{fmtVnd(d.decl_customs_vnd)}</strong>
                          </div>
                          <div className="pd-stat-cell">
                            <span className="pd-stat-label">Đã TT NH</span>
                            <strong className="pd-stat-val pd-amt--success">{fmtVnd(d.paid_bank_vnd)}</strong>
                          </div>
                          <div className="pd-stat-cell">
                            <span className="pd-stat-label">Thuế HQ</span>
                            <strong className="pd-stat-val">{fmtVnd(d.customs_tax_paid)}</strong>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                }
              />
            ) : (
              <DataView
                tableClassName="ui-table-scroll-wrap pd-table-wrap"
                empty={
                  visibleTransit.length === 0 ? (
                    <EmptyState icon="check-circle" title="Không còn lệnh TT ngoại tệ nào chờ tờ khai" compact />
                  ) : undefined
                }
                desktop={
                  <table className="ui-table pd-table">
                    <thead>
                      <tr>
                        <th>Ngày / Bút toán</th>
                        <th>Kênh / Mã Hóa đơn</th>
                        <th>Hồ sơ Drive / Diễn giải</th>
                        <th className="col-num">Số tiền đã chi</th>
                        <th>Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleTransit.map((t) => (
                        <tr key={t.id}>
                          <td className="ui-nowrap">
                            <div>{t.date_vn}</div>
                            <div className="ui-muted ui-mono">{t.reference_number}</div>
                          </td>
                          <td>
                            <div>
                              <StatusBadge tone={t.channel === "tt_usd" ? "brand" : "info"} size="sm">
                                {chLabel(t.channel)}
                              </StatusBadge>
                            </div>
                            {t.invoice_ref && <div className="ui-mono ui-text-xs ui-mt-1">{t.invoice_ref}</div>}
                          </td>
                          <td className="ui-wrap">
                            {t.folder_name && <div className="ui-text-semibold pd-amt--brand">{t.folder_name}</div>}
                            <div className="ui-muted">{t.description}</div>
                          </td>
                          <td className="col-num">
                            <div className="pd-amt">{fmtVnd(t.amount_vnd)}</div>
                            {t.fx_amount > 0 && (
                              <div className="ui-text-xs ui-muted ui-mono">
                                {t.fx_amount} {t.currency} @ {fmtNum(t.fx_rate)}
                              </div>
                            )}
                            {t.wire_fee_vnd > 0 && (
                              <div className="ui-text-xs ui-muted">Phí TT: {fmtVnd(t.wire_fee_vnd)}</div>
                            )}
                          </td>
                          <td className="ui-nowrap">
                            <StatusBadge tone="warning" size="sm">
                              Chờ mở tờ khai
                            </StatusBadge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                }
                mobileCards={
                  <div className="pd-card-list">
                    {visibleTransit.map((t) => (
                      <article key={t.id} className="pd-card">
                        <div className="pd-card-top">
                          <span className="ui-muted ui-mono">
                            {t.date_vn} · {t.reference_number}
                          </span>
                          <StatusBadge tone="warning" size="sm">
                            Chờ mở TK
                          </StatusBadge>
                        </div>
                        <div className="pd-card-name">
                          {chLabel(t.channel)} {t.invoice_ref ? `· ${t.invoice_ref}` : ""}
                        </div>
                        {t.folder_name && <div className="ui-text-semibold pd-amt--brand">{t.folder_name}</div>}
                        <div className="ui-muted ui-wrap">{t.description}</div>
                        <div className="pd-card-foot">
                          <span className="ui-muted ui-mono">
                            {t.fx_amount > 0 ? `${t.fx_amount} ${t.currency}` : ""}
                          </span>
                          <strong className="pd-amt">{fmtVnd(t.amount_vnd)}</strong>
                        </div>
                      </article>
                    ))}
                  </div>
                }
              />
            )}

            {activeTotal > 5 && (
              <div className="pd-list-footer">
                <span>
                  Đang hiển thị {Math.min(showAllCustomsRows ? activeTotal : 5, activeTotal)} / {activeTotal} mục
                </span>
                <AppButton
                  size="sm"
                  variant="secondary"
                  onClick={() => setShowAllCustomsRows((prev) => !prev)}
                >
                  {showAllCustomsRows ? "Thu gọn" : `Xem tất cả ${activeTotal} mục`}
                </AppButton>
              </div>
            )}
          </SectionCard>
        );
      })()}

      <FinancialRevenueSection
        fromDate={fromDate}
        toDate={toDate}
        refreshKey={stmts.length + totalTxs}
        onNotify={onNotify}
      />

      <SectionCard
        title={
          statementId === null && fromDate && toDate
            ? `Sổ Giao dịch Ngân hàng (${totalTxs} dòng · ${fmtDateVn(fromDate)} – ${fmtDateVn(toDate)})`
            : `Sổ Giao dịch Ngân hàng (${totalTxs} dòng)`
        }
        icon="coins"
        padding="flush"
      >
        <div className="ui-pad-3">
          <FilterBar
            search={{
              value: q,
              onChange: (val) => {
                setQ(val);
                setOffset(0);
              },
              placeholder: "Tìm nội dung CK, bút toán, STK hoặc MST...",
            }}
            activeCount={(unmappedOnly ? 1 : 0) + (category ? 1 : 0) + (statementId ? 1 : 0)}
            onReset={() => {
              setStatementId(null);
              setUnmappedOnly(false);
              setCategory("");
              setQ("");
              setOffset(0);
            }}
            filters={
              <div className="ui-row ui-row--md">
                <select
                  aria-label="Lọc nhóm giao dịch"
                  className="ui-select"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">Tất cả nhóm phân loại</option>
                  {Object.entries(TX_CATEGORY_LABELS).map(([k, lbl]) => (
                    <option key={k} value={k}>
                      {lbl}
                    </option>
                  ))}
                </select>
                <label className="pd-fee-toggle">
                  <input
                    type="checkbox"
                    checked={unmappedOnly}
                    onChange={(e) => {
                      setUnmappedOnly(e.target.checked);
                      setOffset(0);
                    }}
                  />
                  <span>Chỉ xem GD chưa khớp MST</span>
                </label>
              </div>
            }
          />
        </div>

        <DataView
          loading={loading}
          skeletonCols={7}
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            txs.length === 0 ? (
              <EmptyState icon="check-circle" title="Không có giao dịch nào khớp bộ lọc" compact />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table">
              <thead>
                <tr>
                  <th>Ngày</th>
                  <th>Đối ứng (STK / Tên NH)</th>
                  <th>Diễn giải</th>
                  <th className="col-num">Ghi Nợ (−)</th>
                  <th className="col-num">Ghi Có (+)</th>
                  <th>Ánh xạ MST & Nhóm</th>
                  <th className="col-act">Gán MST</th>
                </tr>
              </thead>
              <tbody>
                {txs.map((tx) => (
                  <tr key={tx.id}>
                    <td className="ui-nowrap">
                      <div>{fmtDateVn(tx.txn_date)}</div>
                      <div className="ui-muted ui-mono">{tx.reference_number}</div>
                    </td>
                    <td>
                      <div className="ui-text-semibold">{tx.counterparty_name || "—"}</div>
                      <div className="ui-muted ui-mono">
                        {tx.counterparty_bank ? `${tx.counterparty_bank} · ` : ""}
                        {tx.counterparty_account || ""}
                      </div>
                    </td>
                    <td className="ui-wrap">{tx.description}</td>
                    <td className="col-num">
                      <span className={`pd-amt${(tx.debit_amount || 0) > 0 ? " pd-amt--danger" : " pd-amt--muted"}`}>
                        {(tx.debit_amount || 0) > 0 ? fmtVnd(tx.debit_amount) : "—"}
                      </span>
                    </td>
                    <td className="col-num">
                      <span className={`pd-amt${(tx.credit_amount || 0) > 0 ? " pd-amt--success" : " pd-amt--muted"}`}>
                        {(tx.credit_amount || 0) > 0 ? fmtVnd(tx.credit_amount) : "—"}
                      </span>
                    </td>
                    <td>
                      <div className="ui-stack--xs">
                        <StatusBadge tone={txCategoryTone(tx.category)} size="sm">
                          {txCategoryShortLabel(tx.category)}
                        </StatusBadge>
                        {tx.partner_mst_norm && (
                          <span className="ui-text-xs">
                            <span className="pd-mst-code">
                              {tx.partner_mst_display || tx.partner_mst_norm}
                            </span>{" "}
                            {tx.partner_name}
                          </span>
                        )}
                        {tx.mapping_reason && <span className="ui-muted">{tx.mapping_reason}</span>}
                      </div>
                    </td>
                    <td className="col-act">
                      <AppButton
                        size="sm"
                        variant={tx.category === "unclassified" ? "primary" : "secondary"}
                        leftIcon="edit"
                        onClick={() => openMapModal(tx)}
                      >
                        {tx.category === "unclassified" ? "Gán MST" : "Sửa"}
                      </AppButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {txs.map((tx) => {
                const isCredit = (tx.credit_amount || 0) > 0;
                const amount = isCredit ? tx.credit_amount : tx.debit_amount;
                return (
                  <article key={tx.id} className="pd-tx-card">
                    <div className="pd-card-top">
                      <span className="ui-muted ui-mono">
                        {fmtDateVn(tx.txn_date)}
                        {tx.reference_number ? ` · ${tx.reference_number}` : ""}
                      </span>
                      <StatusBadge tone={txCategoryTone(tx.category)} size="sm">
                        {txCategoryShortLabel(tx.category)}
                      </StatusBadge>
                    </div>

                    <div className="pd-card-name">
                      {tx.counterparty_name || tx.description?.slice(0, 70) || "Giao dịch NH"}
                    </div>

                    {tx.description && (
                      <div className="ui-muted ui-wrap">{tx.description}</div>
                    )}

                    <div className="pd-tx-amount-bar">
                      <strong className={`pd-amt ${isCredit ? "pd-amt--success" : "pd-amt--danger"}`}>
                        {isCredit ? "+" : "−"}
                        {fmtVnd(amount)}
                      </strong>
                      {tx.partner_mst_norm ? (
                        <span className="pd-mst-code">
                          MST {tx.partner_mst_display || tx.partner_mst_norm}
                        </span>
                      ) : (
                        <span className="ui-muted">Chưa gán MST</span>
                      )}
                    </div>

                    <div className="ui-row-between">
                      <span className="ui-muted ui-mono">
                        {tx.counterparty_account || tx.counterparty_bank || ""}
                      </span>
                      <AppButton
                        size="sm"
                        variant={tx.category === "unclassified" ? "primary" : "secondary"}
                        leftIcon="edit"
                        onClick={() => openMapModal(tx)}
                      >
                        {tx.category === "unclassified" ? "Gán MST" : "Sửa phân loại"}
                      </AppButton>
                    </div>
                  </article>
                );
              })}
            </div>
          }
        />

        {totalTxs > limit && (
          <div className="pd-list-footer">
            <span>
              Hiển thị {offset + 1} – {Math.min(offset + limit, totalTxs)} / {totalTxs} giao dịch
            </span>
            <div className="pd-list-footer-actions">
              <AppButton
                size="sm"
                variant="secondary"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
              >
                Trang trước
              </AppButton>
              <AppButton
                size="sm"
                variant="secondary"
                disabled={offset + limit >= totalTxs}
                onClick={() => setOffset(offset + limit)}
              >
                Trang sau
              </AppButton>
            </div>
          </div>
        )}
      </SectionCard>

      <AppModal
        open={Boolean(editingTx)}
        onClose={() => setEditingTx(null)}
        title="Gán đối tác theo MST / Phân loại giao dịch"
        subtitle={
          editingTx
            ? `${fmtDateVn(editingTx.txn_date)} · ${fmtVnd((editingTx.credit_amount || 0) > 0 ? editingTx.credit_amount : editingTx.debit_amount)}`
            : undefined
        }
        size="md"
        footer={
          <>
            <AppButton variant="secondary" onClick={() => setEditingTx(null)} disabled={busy}>
              Hủy
            </AppButton>
            <AppButton variant="primary" loading={busy} onClick={handleSaveTxMap}>
              Lưu phân loại
            </AppButton>
          </>
        }
      >
        {editingTx && (
          <div className="ui-stack--md">
            <div className="ui-subpanel">
              <div className="ui-text-semibold">{editingTx.counterparty_name || "Không có tên TK đối ứng"}</div>
              <div className="ui-muted ui-mono">{editingTx.counterparty_account || "Không có STK đối ứng"}</div>
              <div className="ui-text-sm ui-mt-1">{editingTx.description}</div>
            </div>

            <FormField label="Ánh xạ tới Đối tác (MST)">
              <select
                aria-label="Chọn đối tác theo MST"
                className="ui-select"
                value={mapMst}
                onChange={(e) => {
                  const m = e.target.value;
                  setMapMst(m);
                  if (m && !mapCategory.startsWith("partner_")) {
                    setMapCategory((editingTx.credit_amount || 0) > 0 ? "partner_ar" : "partner_ap");
                  }
                }}
              >
                <option value="">-- Không phải đối tác (Nội bộ / Thuế / Ngân hàng) --</option>
                {partners.map((p) => (
                  <option key={p.mst_norm} value={p.mst_norm}>
                    {p.mst_display} · {p.name}
                  </option>
                ))}
              </select>
            </FormField>

            <FormField label="Nhóm phân loại hạch toán">
              <select
                aria-label="Nhóm phân loại giao dịch"
                className="ui-select"
                value={mapCategory}
                onChange={(e) => setMapCategory(e.target.value)}
              >
                {Object.entries(TX_CATEGORY_LABELS).map(([k, lbl]) => (
                  <option key={k} value={k}>
                    {lbl}
                  </option>
                ))}
              </select>
            </FormField>

            <FormField label="Ghi chú kiểm toán">
              <input
                type="text"
                className="ui-input"
                value={mapNote}
                onChange={(e) => setMapNote(e.target.value)}
                placeholder="Ghi chú nội bộ..."
              />
            </FormField>

            {mapMst && (
              <div className="ui-stack--xs">
                {editingTx.counterparty_account && (
                  <label className="ui-inline ui-text-sm">
                    <input
                      type="checkbox"
                      checked={rememberAcct}
                      onChange={(e) => setRememberAcct(e.target.checked)}
                    />
                    <span>
                      Ghi nhớ STK <strong>{editingTx.counterparty_account}</strong> cho các sao kê sau
                    </span>
                  </label>
                )}
                {editingTx.counterparty_name && (
                  <label className="ui-inline ui-text-sm">
                    <input
                      type="checkbox"
                      checked={rememberName}
                      onChange={(e) => setRememberName(e.target.checked)}
                    />
                    <span>Ghi nhớ tên TK "{editingTx.counterparty_name}"</span>
                  </label>
                )}
              </div>
            )}
          </div>
        )}
      </AppModal>
    </div>
  );
}
