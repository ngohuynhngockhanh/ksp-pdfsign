import { useEffect, useMemo, useState } from "react";
import type { BankContinuityReport, PartnerDebtSummaryItem } from "../../api";
import { api } from "../../api";
import {
  AppButton,
  AppIcon,
  DataView,
  EmptyState,
  InlineAlert,
  SectionCard,
  StatusBadge,
} from "../../components/ui";
import {
  debtClosingAmtClass,
  debtStatusBadge,
  fmtDateVn,
  fmtVnd,
  openingBasisShort,
} from "./helpers";

export interface DebtSummaryFilterState {
  q: string;
  ledger_type: "all" | "ar_131" | "ap_331";
  from_date: string;
  to_date: string;
  status: "all" | "owing" | "credit" | "settled" | "alert";
  hide_bank_fees: boolean;
}

type SortKey =
  | "abs_closing_desc"
  | "closing_desc"
  | "closing_asc"
  | "alerts_desc"
  | "invoices_desc"
  | "name_asc";

const PAGE_STEP = 25;

interface DebtSummaryTabProps {
  items: PartnerDebtSummaryItem[];
  loading: boolean;
  continuity: BankContinuityReport | null;
  filters: DebtSummaryFilterState;
  onFiltersChange: (next: DebtSummaryFilterState) => void;
  onResetFilters: () => void;
  onSelectPartner: (item: PartnerDebtSummaryItem) => void;
  onSwitchToBankTab: () => void;
}

export function DebtSummaryTab({
  items,
  loading,
  continuity,
  filters,
  onFiltersChange,
  onResetFilters,
  onSelectPartner,
  onSwitchToBankTab,
}: DebtSummaryTabProps) {
  const [sortBy, setSortBy] = useState<SortKey>("abs_closing_desc");
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_STEP);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  // Reset pagination whenever dataset filter or sort changes
  useEffect(() => {
    setVisibleCount(PAGE_STEP);
  }, [filters, sortBy]);

  const alertPartnerCount = useMemo(
    () => items.reduce((acc, it) => acc + (it.alert_count > 0 ? 1 : 0), 0),
    [items],
  );

  const sortedItems = useMemo(() => {
    const arr = [...items];
    arr.sort((a, b) => {
      switch (sortBy) {
        case "abs_closing_desc": {
          const diff = Math.abs(b.closing_net) - Math.abs(a.closing_net);
          if (diff !== 0) return diff;
          return b.alert_count - a.alert_count || a.name.localeCompare(b.name, "vi");
        }
        case "closing_desc":
          return b.closing_net - a.closing_net || a.name.localeCompare(b.name, "vi");
        case "closing_asc":
          return a.closing_net - b.closing_net || a.name.localeCompare(b.name, "vi");
        case "alerts_desc":
          return (
            b.alert_count - a.alert_count ||
            Math.abs(b.closing_net) - Math.abs(a.closing_net) ||
            a.name.localeCompare(b.name, "vi")
          );
        case "invoices_desc":
          return b.invoices_total - a.invoices_total || a.name.localeCompare(b.name, "vi");
        case "name_asc":
          return a.name.localeCompare(b.name, "vi");
        default:
          return 0;
      }
    });
    return arr;
  }, [items, sortBy]);

  const visibleItems = useMemo(
    () => sortedItems.slice(0, visibleCount),
    [sortedItems, visibleCount],
  );

  const remaining = Math.max(0, sortedItems.length - visibleItems.length);

  const activeFilterCount =
    (filters.ledger_type !== "all" ? 1 : 0) +
    (filters.status !== "all" ? 1 : 0) +
    (!filters.hide_bank_fees ? 1 : 0);

  const hasAnyFilter = activeFilterCount > 0 || filters.q.trim().length > 0;

  const excelHref = api.partnerDebtExportExcelUrl({
    mst: filters.q.trim() || undefined,
    ledger_type: filters.ledger_type,
    from_date: filters.from_date,
    to_date: filters.to_date,
    hide_bank_fees: filters.hide_bank_fees,
  });

  const toggleStatus = (next: DebtSummaryFilterState["status"]) => {
    onFiltersChange({
      ...filters,
      status: filters.status === next ? "all" : next,
    });
  };

  return (
    <div className="ui-stack--sm">
      {continuity && !continuity.ok && continuity.issues.length > 0 && (
        <InlineAlert
          tone="warning"
          title="Phát hiện đứt mạch sao kê ngân hàng"
          action={
            <AppButton size="sm" variant="secondary" leftIcon="banknote" onClick={onSwitchToBankTab}>
              Kiểm tra sao kê
            </AppButton>
          }
        >
          {continuity.issues[0].message}
          {continuity.issues.length > 1 ? ` (+${continuity.issues.length - 1} vấn đề khác)` : ""}
        </InlineAlert>
      )}

      {continuity && continuity.ok && continuity.accounts.length > 0 && (
        <div className="pd-continuity-bar" role="status">
          <div className="pd-continuity-main">
            <AppIcon name="check-circle" size={15} />
            <span className="pd-continuity-title">Mạch sao kê khớp 100%</span>
            <span className="pd-continuity-accounts">
              {continuity.accounts
                .map(
                  (a) =>
                    `${a.bank_code} ${a.account_number} (${fmtDateVn(a.period_from)} – ${fmtDateVn(a.period_to)})`,
                )
                .join(" · ")}
            </span>
          </div>
          <button type="button" className="pd-continuity-link" onClick={onSwitchToBankTab}>
            Xem sao kê →
          </button>
        </div>
      )}

      <SectionCard
        className="pd-summary-card"
        title="Bảng Tổng Hợp Công Nợ Theo Mã Số Thuế"
        icon="building-2"
        padding="flush"
        actions={
          <a
            href={excelHref}
            className="ui-btn ui-btn--secondary ui-btn--sm"
            download
            title="Xuất Excel tổng hợp công nợ"
          >
            <AppIcon name="file-spreadsheet" size={15} />
            <span>Xuất Excel</span>
          </a>
        }
      >
        {/* Streamlined Search + Collapsible Date/Sort + Quick Filter Chips */}
        <div className="pd-toolbar" role="search">
          <div className="pd-toolbar-top">
            <div className="pd-toolbar-search-row">
              <div className="pd-search-box">
                <span className="pd-search-icon" aria-hidden="true">
                  <AppIcon name="search" size={15} />
                </span>
                <input
                  type="search"
                  className="ui-input pd-search-input"
                  value={filters.q}
                  onChange={(e) => onFiltersChange({ ...filters, q: e.target.value })}
                  placeholder="Tìm MST hoặc tên đối tác..."
                  aria-label="Tìm theo MST hoặc tên đối tác"
                />
                {filters.q && (
                  <button
                    type="button"
                    className="pd-search-clear"
                    aria-label="Xóa từ khóa tìm kiếm"
                    onClick={() => onFiltersChange({ ...filters, q: "" })}
                  >
                    <AppIcon name="x" size={14} />
                  </button>
                )}
              </div>

              <AppButton
                size="sm"
                variant={mobileFiltersOpen ? "primary" : "secondary"}
                leftIcon="sliders-horizontal"
                className="pd-mobile-filter-btn"
                aria-expanded={mobileFiltersOpen}
                onClick={() => setMobileFiltersOpen((v) => !v)}
              >
                Lọc
                {activeFilterCount > 0 && (
                  <span className="ui-filter-bar-count">{activeFilterCount}</span>
                )}
              </AppButton>
            </div>

            <div className={`pd-toolbar-advanced${mobileFiltersOpen ? " is-open" : ""}`}>
              <div className="pd-date-pair">
                <div className="pd-date-field">
                  <span className="pd-date-label">Từ ngày</span>
                  <input
                    type="date"
                    aria-label="Từ ngày"
                    className="ui-input pd-date-input"
                    value={filters.from_date}
                    onChange={(e) => onFiltersChange({ ...filters, from_date: e.target.value })}
                  />
                </div>
                <span className="pd-date-sep" aria-hidden="true">–</span>
                <div className="pd-date-field">
                  <span className="pd-date-label">Đến ngày</span>
                  <input
                    type="date"
                    aria-label="Đến ngày"
                    className="ui-input pd-date-input"
                    value={filters.to_date}
                    onChange={(e) => onFiltersChange({ ...filters, to_date: e.target.value })}
                  />
                </div>
              </div>

              <select
                aria-label="Sắp xếp công nợ"
                className="ui-select pd-sort-select"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
              >
                <option value="abs_closing_desc">Sắp xếp: |Dư cuối| lớn nhất</option>
                <option value="closing_desc">Còn nợ nhiều nhất</option>
                <option value="closing_asc">Trả dư nhiều nhất</option>
                <option value="alerts_desc">Có cảnh báo trước</option>
                <option value="invoices_desc">Hóa đơn cao nhất</option>
                <option value="name_asc">Tên đối tác A–Z</option>
              </select>

              <label className="pd-fee-toggle">
                <input
                  type="checkbox"
                  checked={filters.hide_bank_fees}
                  onChange={(e) =>
                    onFiltersChange({ ...filters, hide_bank_fees: e.target.checked })
                  }
                />
                <span>Ẩn phí NH</span>
              </label>
            </div>
          </div>

          <div className="pd-chip-row" aria-label="Bộ lọc nhanh công nợ">
            <button
              type="button"
              className={`pd-chip${filters.ledger_type === "all" && filters.status === "all" ? " is-active" : ""}`}
              onClick={() => onFiltersChange({ ...filters, ledger_type: "all", status: "all" })}
            >
              Tất cả
            </button>
            <button
              type="button"
              className={`pd-chip${filters.ledger_type === "ar_131" ? " is-active" : ""}`}
              aria-pressed={filters.ledger_type === "ar_131"}
              onClick={() =>
                onFiltersChange({
                  ...filters,
                  ledger_type: filters.ledger_type === "ar_131" ? "all" : "ar_131",
                })
              }
            >
              TK 131
            </button>
            <button
              type="button"
              className={`pd-chip${filters.ledger_type === "ap_331" ? " is-active" : ""}`}
              aria-pressed={filters.ledger_type === "ap_331"}
              onClick={() =>
                onFiltersChange({
                  ...filters,
                  ledger_type: filters.ledger_type === "ap_331" ? "all" : "ap_331",
                })
              }
            >
              TK 331
            </button>

            <span className="pd-chip-sep" aria-hidden="true" />

            <button
              type="button"
              className={`pd-chip pd-chip--warning${filters.status === "owing" ? " is-active" : ""}`}
              aria-pressed={filters.status === "owing"}
              onClick={() => toggleStatus("owing")}
            >
              Còn nợ
            </button>
            <button
              type="button"
              className={`pd-chip pd-chip--info${filters.status === "credit" ? " is-active" : ""}`}
              aria-pressed={filters.status === "credit"}
              onClick={() => toggleStatus("credit")}
            >
              Trả dư
            </button>
            <button
              type="button"
              className={`pd-chip pd-chip--danger${filters.status === "alert" ? " is-active" : ""}`}
              aria-pressed={filters.status === "alert"}
              onClick={() => toggleStatus("alert")}
            >
              <AppIcon name="alert-triangle" size={12} />
              <span>Cảnh báo</span>
              {alertPartnerCount > 0 && <span className="pd-chip-count">{alertPartnerCount}</span>}
            </button>
            <button
              type="button"
              className={`pd-chip pd-chip--success${filters.status === "settled" ? " is-active" : ""}`}
              aria-pressed={filters.status === "settled"}
              onClick={() => toggleStatus("settled")}
            >
              Tất toán
            </button>

            {hasAnyFilter && (
              <button type="button" className="pd-chip-reset" onClick={onResetFilters}>
                <AppIcon name="rotate-ccw" size={12} />
                <span>Xóa lọc</span>
              </button>
            )}
          </div>
        </div>

        <DataView
          loading={loading}
          skeletonCols={7}
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            sortedItems.length === 0 ? (
              <EmptyState
                icon="scale"
                title="Chưa có phát sinh công nợ phù hợp bộ lọc"
                description="Thử mở rộng khoảng thời gian, chuyển loại sổ 131/331 hoặc đồng bộ sao kê ngân hàng mới nhất."
                action={
                  <AppButton variant="secondary" leftIcon="rotate-ccw" onClick={onResetFilters}>
                    Đặt lại bộ lọc
                  </AppButton>
                }
              />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table">
              <thead>
                <tr>
                  <th className="pd-col-partner">
                    <button
                      type="button"
                      className={`pd-th-sort${sortBy === "name_asc" ? " is-active" : ""}`}
                      onClick={() => setSortBy("name_asc")}
                    >
                      <span>Đối tác & MST</span>
                    </button>
                  </th>
                  <th className="col-num pd-col-num">Dư đầu kỳ</th>
                  <th className="col-num pd-col-num">
                    <button
                      type="button"
                      className={`pd-th-sort${sortBy === "invoices_desc" ? " is-active" : ""}`}
                      onClick={() => setSortBy("invoices_desc")}
                    >
                      <span>Hóa đơn</span>
                    </button>
                  </th>
                  <th className="col-num pd-col-num">TT ròng</th>
                  <th className="col-num pd-col-closing">
                    <button
                      type="button"
                      className={`pd-th-sort${
                        sortBy === "abs_closing_desc" || sortBy === "closing_desc" || sortBy === "closing_asc"
                          ? " is-active"
                          : ""
                      }`}
                      onClick={() =>
                        setSortBy((prev) =>
                          prev === "abs_closing_desc"
                            ? "closing_desc"
                            : prev === "closing_desc"
                              ? "closing_asc"
                              : "abs_closing_desc",
                        )
                      }
                    >
                      <span>Dư cuối kỳ</span>
                    </button>
                  </th>
                  <th className="pd-col-status">Trạng thái</th>
                  <th className="col-act pd-col-act" aria-label="Chi tiết" />
                </tr>
              </thead>
              <tbody>
                {visibleItems.map((it) => {
                  const st = debtStatusBadge(it.ledger_type, it.status);
                  const amtCls = debtClosingAmtClass(it.ledger_type, it.closing_net);

                  return (
                    <tr
                      key={`${it.mst_norm}-${it.ledger_type}`}
                      className="ui-clickable"
                      onClick={() => onSelectPartner(it)}
                    >
                      <td className="pd-col-partner">
                        <div className="pd-partner-name" title={it.name}>
                          {it.name}
                        </div>
                        <div className="pd-partner-meta">
                          <span
                            className={`pd-ledger-pill${it.ledger_type === "ap_331" ? " pd-ledger-pill--ap" : ""}`}
                          >
                            {it.ledger_type === "ar_131" ? "TK 131" : "TK 331"}
                          </span>
                          <span className="pd-mst-code">{it.mst_display}</span>
                          <span>
                            {openingBasisShort(it.opening_basis, it.anchor_date)} · {it.invoice_count} HĐ
                          </span>
                        </div>
                      </td>
                      <td className="col-num pd-col-num">
                        <span className={`pd-amt${it.opening_net === 0 ? " pd-amt--muted" : ""}`}>
                          {fmtVnd(it.opening_net)}
                        </span>
                      </td>
                      <td className="col-num pd-col-num">
                        <span className={`pd-amt${it.invoices_total === 0 ? " pd-amt--muted" : ""}`}>
                          {fmtVnd(it.invoices_total)}
                        </span>
                      </td>
                      <td className="col-num pd-col-num">
                        <div className={`pd-amt${it.net_paid === 0 ? " pd-amt--muted" : ""}`}>
                          {fmtVnd(it.net_paid)}
                        </div>
                        {it.refunds_total > 0 && (
                          <div className="pd-sub-note">Trừ hoàn {fmtVnd(it.refunds_total)}</div>
                        )}
                      </td>
                      <td className="col-num pd-col-closing">
                        <span className={`pd-amt pd-closing-val ${amtCls}`}>
                          {fmtVnd(it.closing_net)}
                        </span>
                      </td>
                      <td className="pd-col-status">
                        <div className="pd-status-cell">
                          <StatusBadge tone={st.tone} size="sm">
                            {st.label}
                          </StatusBadge>
                          {it.alert_count > 0 && (
                            <StatusBadge tone="danger" size="sm" icon="alert-triangle">
                              {it.alert_count} lưu ý
                            </StatusBadge>
                          )}
                        </div>
                      </td>
                      <td
                        className="col-act pd-col-act"
                        onClick={(e) => {
                          e.stopPropagation();
                        }}
                      >
                        <AppButton
                          variant="ghost"
                          size="sm"
                          iconOnly
                          leftIcon="chevron-right"
                          className="pd-row-chevron"
                          aria-label={`Mở sổ chi tiết ${it.name}`}
                          title="Mở sổ chi tiết"
                          onClick={() => onSelectPartner(it)}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {visibleItems.map((it) => {
                const st = debtStatusBadge(it.ledger_type, it.status);
                const amtCls = debtClosingAmtClass(it.ledger_type, it.closing_net);

                return (
                  <article
                    key={`${it.mst_norm}-${it.ledger_type}`}
                    className="pd-card"
                    role="button"
                    tabIndex={0}
                    aria-label={`Mở sổ chi tiết ${it.name}`}
                    onClick={() => onSelectPartner(it)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelectPartner(it);
                      }
                    }}
                  >
                    <div className="pd-card-top">
                      <div className="pd-card-ids">
                        <span
                          className={`pd-ledger-pill${it.ledger_type === "ap_331" ? " pd-ledger-pill--ap" : ""}`}
                        >
                          {it.ledger_type === "ar_131" ? "TK 131" : "TK 331"}
                        </span>
                        <span className="pd-mst-code">{it.mst_display}</span>
                        <span className="pd-card-inv-count">{it.invoice_count} HĐ</span>
                      </div>
                      {it.alert_count > 0 && (
                        <StatusBadge tone="danger" size="sm" icon="alert-triangle">
                          {it.alert_count} lưu ý
                        </StatusBadge>
                      )}
                    </div>

                    <h3 className="pd-card-name" title={it.name}>
                      {it.name}
                    </h3>

                    <div className={`pd-balance-hero pd-balance-hero--${st.heroTone}`}>
                      <div className="pd-balance-hero-left">
                        <span className="pd-balance-kicker">Dư cuối kỳ</span>
                        <span className={`pd-balance-meaning ${amtCls}`}>{st.label}</span>
                      </div>
                      <div className="pd-balance-hero-right">
                        <strong className={`pd-balance-amount ${amtCls}`}>
                          {fmtVnd(it.closing_net)}
                        </strong>
                        <span className="pd-balance-chevron" aria-hidden="true">
                          <AppIcon name="chevron-right" size={16} />
                        </span>
                      </div>
                    </div>

                    <div className="pd-card-stats">
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Đầu kỳ</span>
                        <strong className="pd-stat-val">{fmtVnd(it.opening_net)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Hóa đơn</span>
                        <strong className="pd-stat-val">{fmtVnd(it.invoices_total)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">TT ròng</span>
                        <strong className="pd-stat-val">{fmtVnd(it.net_paid)}</strong>
                      </div>
                    </div>

                    {it.refunds_total > 0 && (
                      <div className="pd-card-foot">
                        <span>{openingBasisShort(it.opening_basis, it.anchor_date)}</span>
                        <span>Đã trừ hoàn {fmtVnd(it.refunds_total)}</span>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          }
        />

        {sortedItems.length > 0 && (
          <div className="pd-list-footer">
            <span>
              Hiển thị <strong>{visibleItems.length}</strong> / <strong>{sortedItems.length}</strong> đối tác
            </span>
            <div className="pd-list-footer-actions">
              {remaining > 0 && (
                <>
                  <AppButton
                    size="sm"
                    variant="secondary"
                    onClick={() => setVisibleCount((c) => c + PAGE_STEP)}
                  >
                    Xem thêm {Math.min(PAGE_STEP, remaining)} đối tác
                  </AppButton>
                  <AppButton
                    size="sm"
                    variant="ghost"
                    onClick={() => setVisibleCount(sortedItems.length)}
                  >
                    Xem tất cả ({sortedItems.length})
                  </AppButton>
                </>
              )}
              {remaining === 0 && visibleCount > PAGE_STEP && (
                <AppButton size="sm" variant="ghost" onClick={() => setVisibleCount(PAGE_STEP)}>
                  Thu gọn ({PAGE_STEP})
                </AppButton>
              )}
            </div>
          </div>
        )}
      </SectionCard>
    </div>
  );
}
