import { Fragment, useCallback, useEffect, useState } from "react";
import {
  api,
  type PartnerDebtIndividualsResp,
  type PayrollEmployeeReconItem,
  type PersonalSaleBuyerItem,
  type PieceworkWorkerItem,
} from "../../api";
import {
  AppButton,
  AppIcon,
  DataView,
  EmptyState,
  InlineAlert,
  SectionCard,
  StatusBadge,
} from "../../components/ui";
import { fmtVnd } from "./helpers";

interface IndividualsTabProps {
  fromDate: string;
  toDate: string;
  onNotify: (msg: string, tone?: "success" | "danger") => void;
  onSummaryLoaded?: (resp: PartnerDebtIndividualsResp) => void;
}

export function IndividualsTab({
  fromDate,
  toDate,
  onNotify,
  onSummaryLoaded,
}: IndividualsTabProps) {
  const [data, setData] = useState<PartnerDebtIndividualsResp | null>(null);
  const [loading, setLoading] = useState(false);
  const [q, setQ] = useState("");
  const [expandedWorkers, setExpandedWorkers] = useState<Record<string, boolean>>({});
  const [expandedBuyers, setExpandedBuyers] = useState<Record<string, boolean>>({});
  const [expandedEmployees, setExpandedEmployees] = useState<Record<number, boolean>>({});

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await api.partnerDebtIndividuals({
        from_date: fromDate,
        to_date: toDate,
        q: q.trim() || undefined,
      });
      setData(resp);
      onSummaryLoaded?.(resp);
    } catch (e) {
      onNotify((e as Error).message, "danger");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate, q, onNotify, onSummaryLoaded]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const toggleWorker = (key: string) =>
    setExpandedWorkers((prev) => ({ ...prev, [key]: !prev[key] }));

  const toggleBuyer = (key: string) =>
    setExpandedBuyers((prev) => ({ ...prev, [key]: !prev[key] }));

  const toggleEmployee = (id: number) =>
    setExpandedEmployees((prev) => ({ ...prev, [id]: !prev[id] }));

  const kpi = data?.kpi;
  const workers = data?.piecework_workers ?? [];
  const personalBuyers = data?.personal_sales_buyers ?? [];
  const employees = data?.payroll_employees ?? [];
  const unmatchedPw = data?.unmatched_piecework_txs ?? [];

  const renderWorkerStatusBadge = (w: PieceworkWorkerItem) => {
    if (w.closing_net > 0) {
      return (
        <StatusBadge tone="warning" size="sm">
          Còn phải trả
        </StatusBadge>
      );
    }
    if (w.closing_net < 0) {
      return (
        <StatusBadge tone="danger" size="sm">
          Chi dư
        </StatusBadge>
      );
    }
    return (
      <StatusBadge tone="success" size="sm">
        Đã tất toán
      </StatusBadge>
    );
  };

  const renderEmployeeStatusBadge = (e: PayrollEmployeeReconItem) => {
    if (e.basis === "bank_only_no_statements") {
      return (
        <StatusBadge tone="neutral" size="sm">
          Chỉ có sao kê NH
        </StatusBadge>
      );
    }
    if (e.closing_net > 0) {
      return (
        <StatusBadge tone="warning" size="sm">
          Còn phải trả
        </StatusBadge>
      );
    }
    if (e.closing_net < 0) {
      return (
        <StatusBadge tone="info" size="sm">
          CK vượt bảng lương
        </StatusBadge>
      );
    }
    return (
      <StatusBadge tone="success" size="sm">
        Khớp 100%
      </StatusBadge>
    );
  };

  return (
    <div className="ui-stack--lg" data-section="partner-debt-individuals">
      {/* Compact Top Summary & Search Bar */}
      <div className="pd-indiv-kpi-grid">
        <div className={`pd-substat-box ${(kpi?.piecework_owing_total ?? 0) > 0 ? "is-warn" : "is-ok"}`}>
          <span className="pd-substat-label">Còn phải trả HĐGK</span>
          <strong className="pd-substat-val">{fmtVnd(kpi?.piecework_owing_total ?? 0)}</strong>
          <span className="pd-substat-sub">
            {kpi?.piecework_worker_count ?? 0} CTV · Đã trả {fmtVnd(kpi?.piecework_paid_total ?? 0)} /{" "}
            {fmtVnd(kpi?.piecework_total_net ?? 0)}
          </span>
        </div>
        <div className={`pd-substat-box ${(kpi?.personal_sales_receivable ?? 0) > 0 ? "is-warn" : "is-ok"}`}>
          <span className="pd-substat-label">Phải thu bán cá nhân</span>
          <strong className="pd-substat-val">{fmtVnd(kpi?.personal_sales_receivable ?? 0)}</strong>
          <span className="pd-substat-sub">
            {kpi?.personal_sales_buyer_count ?? 0} khách · Đã thu {fmtVnd(kpi?.personal_sales_collected ?? 0)} /{" "}
            {fmtVnd(kpi?.personal_sales_total ?? 0)}
          </span>
        </div>
        <div className="pd-substat-box">
          <span className="pd-substat-label">Lương HĐLĐ (TK 334)</span>
          <strong className="pd-substat-val">{fmtVnd(kpi?.payroll_total_net_payable ?? 0)}</strong>
          <span className="pd-substat-sub">
            {kpi?.payroll_employee_count ?? 0} nhân sự
            {(kpi?.payroll_prior_period_paid ?? 0) > 0
              ? ` · Trả kỳ trước: ${fmtVnd(kpi?.payroll_prior_period_paid)}`
              : ""}
          </span>
        </div>
        <div className={`pd-substat-box ${(kpi?.payroll_owing_total ?? 0) > 0 ? "is-warn" : "is-ok"}`}>
          <span className="pd-substat-label">Chênh lệch TK 334</span>
          <strong className="pd-substat-val">{fmtVnd(kpi?.payroll_owing_total ?? 0)}</strong>
          <span className="pd-substat-sub">
            Đã CK trong kỳ: {fmtVnd(kpi?.payroll_paid_for_period ?? 0)}
          </span>
        </div>
      </div>

      <div className="pd-toolbar pd-indiv-searchbar">
        <div className="pd-toolbar-top">
          <div className="pd-toolbar-search-row">
            <div className="pd-search-box">
              <span className="ui-filter-bar-search-icon" aria-hidden="true">
                <AppIcon name="search" size={16} />
              </span>
              <input
                type="search"
                className="ui-input ui-filter-bar-search-input"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Tìm tên cá nhân, số CCCD, mã HĐGK hoặc số tài khoản..."
                aria-label="Tìm cá nhân khoán hoặc nhân viên"
              />
              {q && (
                <button
                  type="button"
                  className="ui-filter-bar-search-clear"
                  aria-label="Xóa từ khóa cá nhân"
                  onClick={() => setQ("")}
                >
                  <AppIcon name="x" size={14} />
                </button>
              )}
            </div>
            <AppButton
              size="sm"
              variant="secondary"
              leftIcon="refresh"
              loading={loading}
              onClick={loadData}
            >
              Đối chiếu lại
            </AppButton>
          </div>
        </div>
      </div>

      {/* Section 1: Piecework Contracts (HDGK — AP to workers) */}
      <SectionCard
        className="pd-summary-card"
        title="Hợp đồng Giao khoán — Phải trả CTV (HĐGK)"
        icon="file-signature"
        padding="flush"
      >
        <DataView
          loading={loading && !data}
          skeletonCols={6}
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            workers.length === 0 ? (
              <EmptyState
                icon="users"
                title="Không có hợp đồng giao khoán trong kỳ"
                description="Các giao dịch chuyển khoản HĐGK vẫn được tách riêng khỏi công nợ MST doanh nghiệp."
                compact
              />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table">
              <thead>
                <tr>
                  <th className="pd-col-partner">Cá nhân / CCCD / STK</th>
                  <th className="col-num pd-col-num">Số HĐ</th>
                  <th className="col-num pd-col-num">Thực nhận (HĐ)</th>
                  <th className="col-num pd-col-num">Đã chi (CK / TM)</th>
                  <th className="col-num pd-col-closing">Còn phải trả</th>
                  <th className="pd-col-status">Trạng thái</th>
                  <th className="pd-col-act" aria-label="Chi tiết" />
                </tr>
              </thead>
              <tbody>
                {workers.map((w) => {
                  const isOpen = Boolean(expandedWorkers[w.worker_key]);
                  const amtCls =
                    w.closing_net > 0 ? "pd-amt--warning" : w.closing_net < 0 ? "pd-amt--danger" : "pd-amt--success";
                  return (
                    <Fragment key={w.worker_key}>
                      <tr
                        className="pd-row-clickable"
                        onClick={() => toggleWorker(w.worker_key)}
                      >
                        <td>
                          <div className="pd-partner-cell">
                            <span className="pd-partner-name">{w.name}</span>
                            <div className="pd-partner-meta">
                              {w.id_card && <span className="pd-mst-code">CCCD {w.id_card}</span>}
                              {w.bank_account && <span className="pd-meta-dot">STK {w.bank_account}</span>}
                              {w.pending_docs_count > 0 && (
                                <StatusBadge tone="info" size="sm">
                                  {w.pending_docs_count} HĐ chờ chứng từ
                                </StatusBadge>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="col-num">{w.contract_count}</td>
                        <td className="col-num">{fmtVnd(w.total_net)}</td>
                        <td className="col-num">
                          <div>{fmtVnd(w.paid_total)}</div>
                          {w.paid_cash > 0 && (
                            <div className="pd-sub-note">Tiền mặt: {fmtVnd(w.paid_cash)}</div>
                          )}
                        </td>
                        <td className="col-num pd-col-closing">
                          <span className={`pd-closing-val ${amtCls}`}>{fmtVnd(w.closing_net)}</span>
                        </td>
                        <td>{renderWorkerStatusBadge(w)}</td>
                        <td className="pd-col-act">
                          <AppButton
                            size="sm"
                            variant="ghost"
                            iconOnly
                            leftIcon={isOpen ? "chevron-down" : "chevron-right"}
                            aria-label={`Xem hợp đồng của ${w.name}`}
                            aria-expanded={isOpen}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleWorker(w.worker_key);
                            }}
                          />
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="pd-indiv-expand-row">
                          <td colSpan={7}>
                            <div className="pd-indiv-sublist">
                              {w.contracts.map((c) => (
                                <div key={c.contract_id} className="pd-indiv-subitem">
                                  <div className="pd-indiv-subitem-main">
                                    <span className="ui-mono">{c.contract_code}</span>
                                    <span className="pd-meta-dot">{c.date_vn}</span>
                                    <span>{c.title}</span>
                                    <StatusBadge
                                      tone={c.status === "paid" ? "success" : c.status === "unpaid" ? "warning" : "info"}
                                      size="sm"
                                    >
                                      {c.status === "paid"
                                        ? c.paid_cash > 0
                                          ? "Đã chi TM"
                                          : "Đã CK đủ"
                                        : "Chưa thanh toán"}
                                    </StatusBadge>
                                  </div>
                                  <div className="pd-indiv-subitem-nums">
                                    <span>HĐ: <strong>{fmtVnd(c.net_amount)}</strong></span>
                                    <span>Đã trả: <strong>{fmtVnd(c.paid_total)}</strong></span>
                                    {c.matched_txs.map((tx) => (
                                      <span key={tx.id} className="pd-sub-note">
                                        {tx.reference_number} ({tx.date_vn})
                                      </span>
                                    ))}
                                  </div>
                                </div>
                              ))}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {workers.map((w) => {
                const isOpen = Boolean(expandedWorkers[w.worker_key]);
                const amtCls =
                  w.closing_net > 0 ? "pd-amt--warning" : w.closing_net < 0 ? "pd-amt--danger" : "pd-amt--success";
                const heroTone = w.closing_net > 0 ? "owing-ar" : w.closing_net < 0 ? "owing-ap" : "settled";
                return (
                  <article
                    key={w.worker_key}
                    className="pd-card"
                    onClick={() => toggleWorker(w.worker_key)}
                  >
                    <div className="pd-card-top">
                      <div className="pd-card-ids">
                        <span className="pd-ledger-pill">HĐGK</span>
                        {w.id_card && <span className="pd-mst-code">{w.id_card}</span>}
                        <span className="pd-card-inv-count">{w.contract_count} HĐ</span>
                      </div>
                      {w.pending_docs_count > 0 && (
                        <StatusBadge tone="info" size="sm">
                          {w.pending_docs_count} chờ HS
                        </StatusBadge>
                      )}
                    </div>

                    <h3 className="pd-card-name">{w.name}</h3>

                    <div className={`pd-balance-hero pd-balance-hero--${heroTone}`}>
                      <div className="pd-balance-hero-left">
                        <span className="pd-balance-kicker">Còn phải trả</span>
                        <span className={`pd-balance-meaning ${amtCls}`}>
                          {w.closing_net > 0 ? "Chưa thanh toán đủ" : "Đã tất toán"}
                        </span>
                      </div>
                      <div className="pd-balance-hero-right">
                        <strong className={`pd-balance-amount ${amtCls}`}>{fmtVnd(w.closing_net)}</strong>
                        <span className="pd-balance-chevron" aria-hidden="true">
                          <AppIcon name={isOpen ? "chevron-down" : "chevron-right"} size={16} />
                        </span>
                      </div>
                    </div>

                    <div className="pd-card-stats">
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Giá trị HĐ</span>
                        <strong className="pd-stat-val">{fmtVnd(w.total_net)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Đã CK</span>
                        <strong className="pd-stat-val">{fmtVnd(w.paid_bank)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Tiền mặt</span>
                        <strong className="pd-stat-val">{fmtVnd(w.paid_cash)}</strong>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="pd-indiv-sublist" onClick={(e) => e.stopPropagation()}>
                        {w.contracts.map((c) => (
                          <div key={c.contract_id} className="pd-indiv-subitem">
                            <div className="pd-indiv-subitem-main">
                              <span className="ui-mono">{c.contract_code}</span>
                              <span className="pd-meta-dot">{c.date_vn}</span>
                            </div>
                            <div className="pd-indiv-subitem-nums">
                              <span>HĐ: <strong>{fmtVnd(c.net_amount)}</strong></span>
                              <span>Trả: <strong>{fmtVnd(c.paid_total)}</strong></span>
                              <StatusBadge
                                tone={c.status === "paid" ? "success" : "warning"}
                                size="sm"
                              >
                                {c.status === "paid" ? "Đã trả" : "Chưa trả"}
                              </StatusBadge>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          }
        />

        {unmatchedPw.length > 0 && (
          <div className="ui-pad-3">
            <InlineAlert tone="info" title={`Có ${unmatchedPw.length} giao dịch HĐGK chưa gắn bản ghi hợp đồng`}>
              {unmatchedPw
                .slice(0, 3)
                .map((u) => `${u.date_vn} · ${fmtVnd(u.amount)} (${u.counterparty_name || u.description})`)
                .join(" ; ")}
            </InlineAlert>
          </div>
        )}
      </SectionCard>

      {/* Section 2: Personal Sales Contracts (mua_ban_ca_nhan — AR from individual buyers) */}
      <SectionCard
        className="pd-summary-card"
        title="Hợp đồng Mua bán Cá nhân — Phải thu (TK 131)"
        icon="receipt"
        padding="flush"
      >
        <DataView
          loading={loading && !data}
          skeletonCols={6}
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            personalBuyers.length === 0 ? (
              <EmptyState
                icon="receipt"
                title="Không có hợp đồng mua bán cá nhân trong kỳ"
                compact
              />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table">
              <thead>
                <tr>
                  <th className="pd-col-partner">Khách hàng cá nhân / Dự án / CCCD</th>
                  <th className="col-num pd-col-num">Số HĐ</th>
                  <th className="col-num pd-col-num">Giá trị bán (HĐ)</th>
                  <th className="col-num pd-col-num">Đã thu</th>
                  <th className="col-num pd-col-closing">Còn phải thu</th>
                  <th className="pd-col-status">Trạng thái</th>
                  <th className="pd-col-act" aria-label="Chi tiết" />
                </tr>
              </thead>
              <tbody>
                {personalBuyers.map((b: PersonalSaleBuyerItem) => {
                  const isOpen = Boolean(expandedBuyers[b.buyer_key]);
                  const amtCls =
                    b.closing_net > 0 ? "pd-amt--warning" : b.closing_net < 0 ? "pd-amt--info" : "pd-amt--success";
                  return (
                    <Fragment key={b.buyer_key}>
                      <tr className="pd-row-clickable" onClick={() => toggleBuyer(b.buyer_key)}>
                        <td>
                          <div className="pd-partner-cell">
                            <span className="pd-partner-name">{b.name}</span>
                            <div className="pd-partner-meta">
                              {b.project_name && <span className="pd-meta-dot">{b.project_name}</span>}
                              {b.id_card && <span className="pd-mst-code">CCCD {b.id_card}</span>}
                              {b.pending_docs_count > 0 && (
                                <StatusBadge tone="info" size="sm">
                                  {b.pending_docs_count} HĐ chờ chứng từ
                                </StatusBadge>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="col-num">{b.contract_count}</td>
                        <td className="col-num">{fmtVnd(b.total_value)}</td>
                        <td className="col-num">{fmtVnd(b.collected_total)}</td>
                        <td className="col-num pd-col-closing">
                          <span className={`pd-closing-val ${amtCls}`}>{fmtVnd(b.closing_net)}</span>
                        </td>
                        <td>
                          <StatusBadge
                            tone={b.closing_net > 0 ? "warning" : b.closing_net < 0 ? "info" : "success"}
                            size="sm"
                          >
                            {b.closing_net > 0 ? "Khách còn nợ" : b.closing_net < 0 ? "Thu dư" : "Đã thu đủ"}
                          </StatusBadge>
                        </td>
                        <td className="pd-col-act">
                          <AppButton
                            size="sm"
                            variant="ghost"
                            iconOnly
                            leftIcon={isOpen ? "chevron-down" : "chevron-right"}
                            aria-label={`Xem hợp đồng bán của ${b.name}`}
                            aria-expanded={isOpen}
                            onClick={(e) => {
                              e.stopPropagation();
                              toggleBuyer(b.buyer_key);
                            }}
                          />
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="pd-indiv-expand-row">
                          <td colSpan={7}>
                            <div className="pd-indiv-sublist">
                              {b.contracts.map((c) => (
                                <div key={c.contract_id} className="pd-indiv-subitem">
                                  <div className="pd-indiv-subitem-main">
                                    <span className="ui-mono">{c.contract_code}</span>
                                    <span className="pd-meta-dot">{c.date_vn}</span>
                                    <span>{c.title}</span>
                                    <StatusBadge
                                      tone={c.status === "paid" ? "success" : "warning"}
                                      size="sm"
                                    >
                                      {c.status === "paid" ? "Đã thu đủ" : "Chưa thanh toán"}
                                    </StatusBadge>
                                  </div>
                                  <div className="pd-indiv-subitem-nums">
                                    <span>HĐ: <strong>{fmtVnd(c.net_amount)}</strong></span>
                                    <span>Đã thu: <strong>{fmtVnd(c.paid_total)}</strong></span>
                                    {c.matched_txs.map((tx) => (
                                      <span key={tx.id} className="pd-sub-note">
                                        {tx.reference_number} ({tx.date_vn})
                                      </span>
                                    ))}
                                  </div>
                                </div>
                              ))}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {personalBuyers.map((b: PersonalSaleBuyerItem) => {
                const isOpen = Boolean(expandedBuyers[b.buyer_key]);
                const amtCls =
                  b.closing_net > 0 ? "pd-amt--warning" : b.closing_net < 0 ? "pd-amt--info" : "pd-amt--success";
                const heroTone = b.closing_net > 0 ? "owing-ar" : "settled";
                return (
                  <article
                    key={b.buyer_key}
                    className="pd-card"
                    onClick={() => toggleBuyer(b.buyer_key)}
                  >
                    <div className="pd-card-top">
                      <div className="pd-card-ids">
                        <span className="pd-ledger-pill">HĐ Bán · 131</span>
                        {b.id_card && <span className="pd-mst-code">{b.id_card}</span>}
                        <span className="pd-card-inv-count">{b.contract_count} HĐ</span>
                      </div>
                      <StatusBadge tone={b.closing_net > 0 ? "warning" : "success"} size="sm">
                        {b.closing_net > 0 ? "Khách còn nợ" : "Đã thu đủ"}
                      </StatusBadge>
                    </div>

                    <h3 className="pd-card-name">{b.name}</h3>
                    {b.project_name && <div className="pd-sub-note">{b.project_name}</div>}

                    <div className={`pd-balance-hero pd-balance-hero--${heroTone}`}>
                      <div className="pd-balance-hero-left">
                        <span className="pd-balance-kicker">Phải thu khách</span>
                        <span className={`pd-balance-meaning ${amtCls}`}>
                          {b.closing_net > 0 ? "Khách chưa thanh toán" : "Đã thu đủ"}
                        </span>
                      </div>
                      <div className="pd-balance-hero-right">
                        <strong className={`pd-balance-amount ${amtCls}`}>{fmtVnd(b.closing_net)}</strong>
                        <span className="pd-balance-chevron" aria-hidden="true">
                          <AppIcon name={isOpen ? "chevron-down" : "chevron-right"} size={16} />
                        </span>
                      </div>
                    </div>

                    <div className="pd-card-stats">
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Giá trị HĐ</span>
                        <strong className="pd-stat-val">{fmtVnd(b.total_value)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Đã thu CK</span>
                        <strong className="pd-stat-val">{fmtVnd(b.collected_bank)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Tiền mặt</span>
                        <strong className="pd-stat-val">{fmtVnd(b.collected_cash)}</strong>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="pd-indiv-sublist" onClick={(e) => e.stopPropagation()}>
                        {b.contracts.map((c) => (
                          <div key={c.contract_id} className="pd-indiv-subitem">
                            <div className="pd-indiv-subitem-main">
                              <span className="ui-mono">{c.contract_code}</span>
                              <span className="pd-meta-dot">{c.date_vn}</span>
                            </div>
                            <div className="pd-indiv-subitem-nums">
                              <span>HĐ: <strong>{fmtVnd(c.net_amount)}</strong></span>
                              <span>Thu: <strong>{fmtVnd(c.paid_total)}</strong></span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          }
        />
      </SectionCard>

      {/* Section 3: Labor Contract Payroll (TK 334) */}
      <SectionCard
        className="pd-summary-card"
        title="Lương Hợp đồng Lao động (TK 334)"
        icon="users"
        padding="flush"
      >
        <DataView
          loading={loading && !data}
          skeletonCols={6}
          tableClassName="ui-table-scroll-wrap pd-table-wrap"
          empty={
            employees.length === 0 ? (
              <EmptyState
                icon="wallet"
                title="Chưa có dữ liệu bảng lương hoặc chi lương trong kỳ"
                compact
              />
            ) : undefined
          }
          desktop={
            <table className="ui-table pd-table">
              <thead>
                <tr>
                  <th className="pd-col-partner">Nhân viên / Mã NV / STK</th>
                  <th className="col-num pd-col-num">Tháng lương</th>
                  <th className="col-num pd-col-num">Thực nhận bảng lương</th>
                  <th className="col-num pd-col-num">Đã CK cho kỳ</th>
                  <th className="col-num pd-col-closing">Chênh lệch</th>
                  <th className="pd-col-status">Trạng thái</th>
                  <th className="pd-col-act" aria-label="Chi tiết" />
                </tr>
              </thead>
              <tbody>
                {employees.map((e) => {
                  const isOpen = Boolean(expandedEmployees[e.employee_id]);
                  const amtCls =
                    e.closing_net > 0 ? "pd-amt--warning" : e.closing_net < 0 ? "pd-amt--info" : "pd-amt--success";
                  return (
                    <Fragment key={e.employee_id}>
                      <tr
                        className="pd-row-clickable"
                        onClick={() => toggleEmployee(e.employee_id)}
                      >
                        <td>
                          <div className="pd-partner-cell">
                            <span className="pd-partner-name">{e.name}</span>
                            <div className="pd-partner-meta">
                              <span className="pd-mst-code">{e.code}</span>
                              {e.bank_account && <span className="pd-meta-dot">STK {e.bank_account}</span>}
                              {e.prior_period_paid > 0 && (
                                <span className="pd-meta-dot">Trả kỳ trước: {fmtVnd(e.prior_period_paid)}</span>
                              )}
                              {e.refund_total > 0 && (
                                <span className="pd-meta-dot">Hoàn nhầm: {fmtVnd(e.refund_total)}</span>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="col-num">{e.statement_months} tháng</td>
                        <td className="col-num">
                          {e.basis === "bank_only_no_statements" ? "—" : fmtVnd(e.total_net_payable)}
                        </td>
                        <td className="col-num">{fmtVnd(e.paid_for_period)}</td>
                        <td className="col-num pd-col-closing">
                          <span className={`pd-closing-val ${amtCls}`}>
                            {e.basis === "bank_only_no_statements" ? "—" : fmtVnd(e.closing_net)}
                          </span>
                        </td>
                        <td>{renderEmployeeStatusBadge(e)}</td>
                        <td className="pd-col-act">
                          <AppButton
                            size="sm"
                            variant="ghost"
                            iconOnly
                            leftIcon={isOpen ? "chevron-down" : "chevron-right"}
                            aria-label={`Xem bảng lương chi tiết của ${e.name}`}
                            aria-expanded={isOpen}
                            onClick={(ev) => {
                              ev.stopPropagation();
                              toggleEmployee(e.employee_id);
                            }}
                          />
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="pd-indiv-expand-row">
                          <td colSpan={7}>
                            <div className="pd-indiv-sublist">
                              {e.monthly_rows.map((m) => (
                                <div key={m.month} className="pd-indiv-subitem">
                                  <div className="pd-indiv-subitem-main">
                                    <span className="ui-mono">{m.month}</span>
                                    <StatusBadge
                                      tone={m.diff === 0 ? "success" : "info"}
                                      size="sm"
                                    >
                                      {m.diff === 0 ? "Khớp" : `Lệch ${fmtVnd(m.diff)}`}
                                    </StatusBadge>
                                  </div>
                                  <div className="pd-indiv-subitem-nums">
                                    <span>Bảng lương: <strong>{fmtVnd(m.statement_net)}</strong></span>
                                    <span>Đã CK: <strong>{fmtVnd(m.paid_net)}</strong></span>
                                    {m.tx_refs.length > 0 && (
                                      <span className="pd-sub-note">{m.tx_refs.join(", ")}</span>
                                    )}
                                  </div>
                                </div>
                              ))}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          }
          mobileCards={
            <div className="pd-card-list">
              {employees.map((e) => {
                const isOpen = Boolean(expandedEmployees[e.employee_id]);
                const amtCls =
                  e.closing_net > 0 ? "pd-amt--warning" : e.closing_net < 0 ? "pd-amt--info" : "pd-amt--success";
                const heroTone = e.closing_net > 0 ? "owing-ar" : e.closing_net < 0 ? "credit-ar" : "settled";
                return (
                  <article
                    key={e.employee_id}
                    className="pd-card"
                    onClick={() => toggleEmployee(e.employee_id)}
                  >
                    <div className="pd-card-top">
                      <div className="pd-card-ids">
                        <span className="pd-ledger-pill">TK 334</span>
                        {e.bank_account && <span className="pd-mst-code">{e.bank_account}</span>}
                        <span className="pd-card-inv-count">{e.statement_months} tháng</span>
                      </div>
                      {renderEmployeeStatusBadge(e)}
                    </div>

                    <h3 className="pd-card-name">{e.name}</h3>

                    <div className={`pd-balance-hero pd-balance-hero--${heroTone}`}>
                      <div className="pd-balance-hero-left">
                        <span className="pd-balance-kicker">Chênh lệch kỳ</span>
                        <span className={`pd-balance-meaning ${amtCls}`}>
                          {e.basis === "bank_only_no_statements"
                            ? "Chưa có bảng lương"
                            : e.closing_net === 0
                              ? "Khớp 100% bảng lương"
                              : "Còn chênh lệch"}
                        </span>
                      </div>
                      <div className="pd-balance-hero-right">
                        <strong className={`pd-balance-amount ${amtCls}`}>
                          {e.basis === "bank_only_no_statements" ? "—" : fmtVnd(e.closing_net)}
                        </strong>
                        <span className="pd-balance-chevron" aria-hidden="true">
                          <AppIcon name={isOpen ? "chevron-down" : "chevron-right"} size={16} />
                        </span>
                      </div>
                    </div>

                    <div className="pd-card-stats">
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Bảng lương</span>
                        <strong className="pd-stat-val">
                          {e.basis === "bank_only_no_statements" ? "—" : fmtVnd(e.total_net_payable)}
                        </strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Đã CK kỳ</span>
                        <strong className="pd-stat-val">{fmtVnd(e.paid_for_period)}</strong>
                      </div>
                      <div className="pd-stat-cell">
                        <span className="pd-stat-label">Trả kỳ trước</span>
                        <strong className="pd-stat-val">{fmtVnd(e.prior_period_paid)}</strong>
                      </div>
                    </div>

                    {isOpen && e.monthly_rows.length > 0 && (
                      <div className="pd-indiv-sublist" onClick={(ev) => ev.stopPropagation()}>
                        {e.monthly_rows.map((m) => (
                          <div key={m.month} className="pd-indiv-subitem">
                            <div className="pd-indiv-subitem-main">
                              <span className="ui-mono">{m.month}</span>
                              <StatusBadge tone={m.diff === 0 ? "success" : "info"} size="sm">
                                {m.diff === 0 ? "Khớp" : `Lệch ${fmtVnd(m.diff)}`}
                              </StatusBadge>
                            </div>
                            <div className="pd-indiv-subitem-nums">
                              <span>Lương: <strong>{fmtVnd(m.statement_net)}</strong></span>
                              <span>CK: <strong>{fmtVnd(m.paid_net)}</strong></span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          }
        />
      </SectionCard>
    </div>
  );
}
