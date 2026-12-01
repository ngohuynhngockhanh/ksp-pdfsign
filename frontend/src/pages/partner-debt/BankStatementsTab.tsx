import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  api,
  type BankContinuityReport,
  type BankStatementItem,
  type BankTransactionItem,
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
  fmtVnd,
  txCategoryShortLabel,
  txCategoryTone,
} from "./helpers";

interface BankStatementsTabProps {
  initialUnmappedOnly?: boolean;
  onChanged: () => void;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
}

export function BankStatementsTab({
  initialUnmappedOnly = false,
  onChanged,
  onNotify,
}: BankStatementsTabProps) {
  const [stmts, setStmts] = useState<BankStatementItem[]>([]);
  const [continuity, setContinuity] = useState<BankContinuityReport | null>(null);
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
      const [stRes, pRes] = await Promise.all([
        api.partnerDebtBankStatements(),
        api.partnerDebtPartners(),
      ]);
      setStmts(stRes.items);
      setContinuity(stRes.continuity);
      setPartners(pRes.items);
    } catch (e) {
      onNotify((e as Error).message, "danger");
    }
  }, [onNotify]);

  const loadTxs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.partnerDebtBankTransactions({
        statement_id: statementId ?? undefined,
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
  }, [statementId, unmappedOnly, category, q, offset, onNotify]);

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

      <SectionCard title={`Sổ Giao dịch Ngân hàng (${totalTxs} dòng)`} icon="coins" padding="flush">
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
