import type { BankContinuityReport, PartnerDebtSummaryItem } from "../../api";
import {
  AppButton,
  DataView,
  EmptyState,
  FilterBar,
  InlineAlert,
  MobileCard,
  MobileCardActions,
  MobileCardGrid,
  MobileCardHeader,
  MobileCardRow,
  SectionCard,
  StatusBadge,
} from "../../components/ui";
import { api } from "../../api";
import { debtStatusBadge, fmtDateVn, fmtVnd, openingBasisLabel } from "./helpers";

export interface DebtSummaryFilterState {
  q: string;
  ledger_type: "all" | "ar_131" | "ap_331";
  from_date: string;
  to_date: string;
  status: "all" | "owing" | "credit" | "settled" | "alert";
  hide_bank_fees: boolean;
}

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
  const activeCount =
    (filters.ledger_type !== "all" ? 1 : 0) +
    (filters.status !== "all" ? 1 : 0) +
    (!filters.hide_bank_fees ? 1 : 0);

  const excelHref = api.partnerDebtExportExcelUrl({
    mst: filters.q.trim() || undefined,
    ledger_type: filters.ledger_type,
    from_date: filters.from_date,
    to_date: filters.to_date,
    hide_bank_fees: filters.hide_bank_fees,
  });

  return (
    <div className="ui-stack--lg">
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
        <InlineAlert tone="success" title="Mạch số dư sao kê ngân hàng khớp 100%">
          {continuity.accounts
            .map((a) => `${a.bank_code} ${a.account_number} (${fmtDateVn(a.period_from)} – ${fmtDateVn(a.period_to)})`)
            .join(" · ")}
        </InlineAlert>
      )}

      <SectionCard
        title="Bảng Tổng Hợp Công Nợ Theo Mã Số Thuế"
        icon="building-2"
        padding="flush"
        actions={
          <a
            href={excelHref}
            className="ui-btn ui-btn--secondary ui-btn--sm"
            download
          >
            <span className="ui-inline">
              <span>Xuất Excel tổng hợp</span>
            </span>
          </a>
        }
      >
        <div className="ui-pad-3">
          <FilterBar
            search={{
              value: filters.q,
              onChange: (q) => onFiltersChange({ ...filters, q }),
              placeholder: "Tìm theo MST hoặc tên đối tác (vd: 2800817718, Tân Thanh Phương)...",
            }}
            activeCount={activeCount}
            onReset={onResetFilters}
            filters={
              <div className="ui-row ui-row--md">
                <select
                  aria-label="Loại sổ công nợ"
                  className="ui-select"
                  value={filters.ledger_type}
                  onChange={(e) =>
                    onFiltersChange({
                      ...filters,
                      ledger_type: e.target.value as DebtSummaryFilterState["ledger_type"],
                    })
                  }
                >
                  <option value="all">Tất cả sổ (131 & 331)</option>
                  <option value="ar_131">TK 131 · Phải thu KH</option>
                  <option value="ap_331">TK 331 · Phải trả NCC</option>
                </select>

                <select
                  aria-label="Trạng thái công nợ"
                  className="ui-select"
                  value={filters.status}
                  onChange={(e) =>
                    onFiltersChange({
                      ...filters,
                      status: e.target.value as DebtSummaryFilterState["status"],
                    })
                  }
                >
                  <option value="all">Mọi trạng thái</option>
                  <option value="owing">Còn nợ phải trả/thu</option>
                  <option value="credit">Trả dư / Ứng trước</option>
                  <option value="settled">Đã tất toán (0đ)</option>
                  <option value="alert">Có cảnh báo đối chiếu</option>
                </select>

                <input
                  type="date"
                  aria-label="Từ ngày"
                  className="ui-input ui-date-filter-input"
                  value={filters.from_date}
                  onChange={(e) => onFiltersChange({ ...filters, from_date: e.target.value })}
                />
                <input
                  type="date"
                  aria-label="Đến ngày"
                  className="ui-input ui-date-filter-input"
                  value={filters.to_date}
                  onChange={(e) => onFiltersChange({ ...filters, to_date: e.target.value })}
                />

                <label className="ui-inline ui-text-xs">
                  <input
                    type="checkbox"
                    checked={filters.hide_bank_fees}
                    onChange={(e) =>
                      onFiltersChange({ ...filters, hide_bank_fees: e.target.checked })
                    }
                  />
                  <span>Ẩn phí/lãi NH (0100230800)</span>
                </label>
              </div>
            }
          />
        </div>

        <DataView
          loading={loading}
          skeletonCols={8}
          tableClassName="ui-table-scroll-wrap"
          empty={
            items.length === 0 ? (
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
            <table className="ui-table">
              <thead>
                <tr>
                  <th>Mã số thuế</th>
                  <th>Đối tác</th>
                  <th>Loại sổ</th>
                  <th className="col-num">Dư đầu kỳ</th>
                  <th className="col-num">Hóa đơn</th>
                  <th className="col-num">Thanh toán ròng</th>
                  <th className="col-num">Dư cuối kỳ</th>
                  <th>Trạng thái</th>
                  <th className="col-act">Chi tiết</th>
                </tr>
              </thead>
              <tbody>
                {items.map((it) => {
                  const st = debtStatusBadge(it.ledger_type, it.status);
                  const closingCls =
                    it.closing_net > 0
                      ? it.ledger_type === "ap_331"
                        ? "ui-text-danger"
                        : "ui-text-warning"
                      : it.closing_net < 0
                        ? "ui-text-brand"
                        : "ui-text-success";

                  return (
                    <tr
                      key={`${it.mst_norm}-${it.ledger_type}`}
                      className="ui-clickable"
                      onClick={() => onSelectPartner(it)}
                    >
                      <td>
                        <span className="ui-code">{it.mst_display}</span>
                      </td>
                      <td>
                        <div className="ui-text-semibold">{it.name}</div>
                        <div className="ui-muted">
                          {openingBasisLabel(it.opening_basis, it.anchor_date)} · {it.invoice_count} HĐ
                        </div>
                      </td>
                      <td>
                        <StatusBadge
                          tone={it.ledger_type === "ar_131" ? "brand" : "neutral"}
                          size="sm"
                        >
                          {it.ledger_type === "ar_131" ? "TK 131" : "TK 331"}
                        </StatusBadge>
                      </td>
                      <td className="col-num">{fmtVnd(it.opening_net)}</td>
                      <td className="col-num">{fmtVnd(it.invoices_total)}</td>
                      <td className="col-num">
                        <div>{fmtVnd(it.net_paid)}</div>
                        {it.refunds_total > 0 && (
                          <div className="ui-muted">Đã trừ hoàn {fmtVnd(it.refunds_total)}</div>
                        )}
                      </td>
                      <td className={`col-num ${closingCls}`}>{fmtVnd(it.closing_net)}</td>
                      <td>
                        <div className="ui-stack--xs">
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
                        className="col-act"
                        onClick={(e) => {
                          e.stopPropagation();
                        }}
                      >
                        <AppButton
                          variant="secondary"
                          size="sm"
                          leftIcon="file-text"
                          onClick={() => onSelectPartner(it)}
                        >
                          Sổ chi tiết
                        </AppButton>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="ui-mobile-card-list">
              {items.map((it) => {
                const st = debtStatusBadge(it.ledger_type, it.status);
                return (
                  <MobileCard
                    key={`${it.mst_norm}-${it.ledger_type}`}
                    onClick={() => onSelectPartner(it)}
                  >
                    <MobileCardHeader
                      title={it.name}
                      subtitle={`MST ${it.mst_display} · ${it.ledger_type === "ar_131" ? "TK 131" : "TK 331"}`}
                      badge={
                        <StatusBadge tone={st.tone} size="sm">
                          {st.label}
                        </StatusBadge>
                      }
                    />
                    <MobileCardGrid cols={2}>
                      <MobileCardRow label="Dư đầu kỳ" value={fmtVnd(it.opening_net)} />
                      <MobileCardRow label="Hóa đơn" value={fmtVnd(it.invoices_total)} />
                      <MobileCardRow label="Thanh toán ròng" value={fmtVnd(it.net_paid)} />
                      <MobileCardRow label="Dư cuối kỳ" value={fmtVnd(it.closing_net)} />
                    </MobileCardGrid>
                    {it.alert_count > 0 && (
                      <div className="ui-mt-2">
                        <StatusBadge tone="danger" size="sm" icon="alert-triangle">
                          {it.alert_count} cảnh báo đối chiếu
                        </StatusBadge>
                      </div>
                    )}
                    <MobileCardActions>
                      <AppButton
                        size="sm"
                        variant="primary"
                        leftIcon="file-text"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectPartner(it);
                        }}
                      >
                        Mở sổ chi tiết
                      </AppButton>
                    </MobileCardActions>
                  </MobileCard>
                );
              })}
            </div>
          }
        />
      </SectionCard>
    </div>
  );
}
