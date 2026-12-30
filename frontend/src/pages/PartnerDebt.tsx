import { useCallback, useEffect, useState } from "react";
import {
  api,
  type PartnerDebtDetailResp,
  type PartnerDebtSummaryItem,
  type PartnerDebtSummaryResp,
} from "../api";
import {
  AppButton,
  InlineAlert,
  KpiStrip,
  PageHeader,
  PageShell,
  ResponsiveTabs,
} from "../components/ui";
import { AccountingAssistTab } from "./partner-debt/AccountingAssistTab";
import { BankStatementsTab } from "./partner-debt/BankStatementsTab";
import { DebtSummaryTab, type DebtSummaryFilterState } from "./partner-debt/DebtSummaryTab";
import { IndividualsTab } from "./partner-debt/IndividualsTab";
import { PartnerLedgerDrawer } from "./partner-debt/PartnerLedgerDrawer";
import { fmtVnd } from "./partner-debt/helpers";

export type PartnerDebtMainTab = "summary" | "individuals" | "bank" | "accounting";

export interface PartnerDebtProps {
  initialMst?: string | null;
  onClearInitialMst?: () => void;
  onSignDocument?: (doc: {
    document_id: number;
    doc_id: string;
    filename: string;
    customer_id: number | null;
  }) => void;
}

function defaultYearRange(): { from_date: string; to_date: string } {
  const y = new Date().getFullYear();
  return { from_date: `${y}-01-01`, to_date: `${y}-12-31` };
}

export function PartnerDebt({
  initialMst,
  onClearInitialMst,
  onSignDocument,
}: PartnerDebtProps) {
  const [activeTab, setActiveTab] = useState<PartnerDebtMainTab>("summary");
  const [bankUnmappedDefault, setBankUnmappedDefault] = useState(false);

  const [filters, setFilters] = useState<DebtSummaryFilterState>(() => {
    const r = defaultYearRange();
    return {
      q: "",
      ledger_type: "all",
      from_date: r.from_date,
      to_date: r.to_date,
      status: "all",
      hide_bank_fees: true,
    };
  });

  const [summaryResp, setSummaryResp] = useState<PartnerDebtSummaryResp | null>(null);
  const [individualsBadgeCount, setIndividualsBadgeCount] = useState<number | undefined>(undefined);
  const [accountingAlertCount, setAccountingAlertCount] = useState<number | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [banner, setBanner] = useState<{ msg: string; tone: "success" | "danger" } | null>(null);

  // Drawer state
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedMst, setSelectedMst] = useState<string>("");
  const [selectedLedger, setSelectedLedger] = useState<"ar_131" | "ap_331">("ar_131");
  const [detail, setDetail] = useState<PartnerDebtDetailResp | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const notify = useCallback((msg: string, tone: "success" | "danger" = "success") => {
    setBanner({ msg, tone });
  }, []);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    try {
      const resp = await api.partnerDebtSummary({
        ledger_type: filters.ledger_type,
        from_date: filters.from_date,
        to_date: filters.to_date,
        status: filters.status,
        q: filters.q.trim() || undefined,
        hide_bank_fees: filters.hide_bank_fees,
      });
      setSummaryResp(resp);
    } catch (e) {
      notify((e as Error).message, "danger");
    } finally {
      setLoading(false);
    }
  }, [filters, notify]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  useEffect(() => {
    let cancelled = false;
    api
      .accountingPaymentTiming({
        from_date: filters.from_date,
        to_date: filters.to_date,
        include_under_threshold: false,
      })
      .then((res) => {
        if (!cancelled) {
          setAccountingAlertCount(
            res.kpi.late_needs_contract_count + res.kpi.cash_violation_count,
          );
        }
      })
      .catch(() => {
        // non-blocking badge prefetch
      });
    return () => {
      cancelled = true;
    };
  }, [filters.from_date, filters.to_date]);

  const openPartner = useCallback(
    async (mst: string, ledgerType: "ar_131" | "ap_331" = "ar_131") => {
      setSelectedMst(mst);
      setSelectedLedger(ledgerType);
      setDrawerOpen(true);
      setDetailLoading(true);
      try {
        const det = await api.partnerDebtDetail(mst, {
          ledger_type: ledgerType,
          from_date: filters.from_date,
          to_date: filters.to_date,
          hide_bank_fees: filters.hide_bank_fees,
        });
        setDetail(det);
      } catch (e) {
        notify((e as Error).message, "danger");
      } finally {
        setDetailLoading(false);
      }
    },
    [filters.from_date, filters.to_date, filters.hide_bank_fees, notify],
  );

  useEffect(() => {
    if (initialMst) {
      openPartner(initialMst, "ar_131");
      onClearInitialMst?.();
    }
  }, [initialMst, onClearInitialMst, openPartner]);

  const refreshAllInDrawer = useCallback(async () => {
    if (selectedMst) {
      await openPartner(selectedMst, selectedLedger);
    }
    await loadSummary();
  }, [loadSummary, openPartner, selectedLedger, selectedMst]);

  const kpi = summaryResp?.kpi;
  const isArOwingActive =
    activeTab === "summary" && filters.ledger_type === "ar_131" && filters.status === "owing";
  const isArCreditActive =
    activeTab === "summary" && filters.ledger_type === "ar_131" && filters.status === "credit";
  const isApActive = activeTab === "summary" && filters.ledger_type === "ap_331";
  const isBankUnmappedActive = activeTab === "bank" && bankUnmappedDefault;

  return (
    <PageShell maxWidth="wide" data-page="partner-debt">
      <PageHeader
        className="pd-page-header"
        icon="banknote"
        title="Theo dõi & Đối chiếu Công nợ Đối tác"
        subtitle="Tổng hợp hóa đơn bán/mua (iHOADON) và sao kê TCB / VCB theo Mã số thuế (TK 131 / 331)."
        actions={
          <AppButton
            size="sm"
            variant="secondary"
            leftIcon="refresh"
            loading={loading}
            aria-label="Làm mới"
            onClick={loadSummary}
          >
            <span className="pd-refresh-label">Làm mới</span>
          </AppButton>
        }
      />

      {banner && (
        <InlineAlert tone={banner.tone} onDismiss={() => setBanner(null)}>
          {banner.msg}
        </InlineAlert>
      )}

      <KpiStrip
        className="pd-kpi-strip"
        columns={4}
        loading={!summaryResp && loading}
        items={[
          {
            label: "Phải thu KH (131)",
            value: fmtVnd(kpi?.ar_owing_total ?? 0),
            sub: "Khách hàng còn nợ",
            icon: "wallet",
            tone: "warning",
            active: isArOwingActive,
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) =>
                isArOwingActive
                  ? { ...f, ledger_type: "all", status: "all" }
                  : { ...f, ledger_type: "ar_131", status: "owing" },
              );
            },
          },
          {
            label: "KH trả dư (131)",
            value: fmtVnd(kpi?.ar_credit_total ?? 0),
            sub: "Ứng trước / tiền cọc",
            icon: "coins",
            tone: "info",
            active: isArCreditActive,
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) =>
                isArCreditActive
                  ? { ...f, ledger_type: "all", status: "all" }
                  : { ...f, ledger_type: "ar_131", status: "credit" },
              );
            },
          },
          {
            label: "Phải trả NCC (331)",
            value: fmtVnd(kpi?.ap_owing_total ?? 0),
            sub: `Trả trước: ${fmtVnd(kpi?.ap_credit_total ?? 0)}`,
            icon: "building-2",
            tone: (kpi?.ap_owing_total ?? 0) > 0 ? "danger" : "success",
            active: isApActive,
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) =>
                isApActive
                  ? { ...f, ledger_type: "all", status: "all" }
                  : { ...f, ledger_type: "ap_331", status: "all" },
              );
            },
          },
          {
            label: "GD chưa khớp MST",
            value: String(kpi?.unmapped_bank_tx_count ?? 0),
            sub: (kpi?.unmapped_bank_tx_count ?? 0) > 0 ? "Bấm để gán STK" : "Đã khớp toàn bộ",
            icon: (kpi?.unmapped_bank_tx_count ?? 0) > 0 ? "alert-triangle" : "check-circle",
            tone: (kpi?.unmapped_bank_tx_count ?? 0) > 0 ? "danger" : "success",
            active: isBankUnmappedActive,
            onClick: () => {
              setBankUnmappedDefault(true);
              setActiveTab("bank");
            },
          },
        ]}
      />

      <ResponsiveTabs<PartnerDebtMainTab>
        className="pd-main-tabs"
        active={activeTab}
        onChange={(t) => {
          if (t === "bank") setBankUnmappedDefault(false);
          setActiveTab(t);
        }}
        tabs={[
          {
            id: "summary",
            label: "Công nợ Đối tác",
            icon: "scale",
            badge: summaryResp?.items.length ?? 0,
          },
          {
            id: "individuals",
            label: "Khoán & Lương",
            icon: "users",
            badge: individualsBadgeCount,
          },
          {
            id: "bank",
            label: "Sao kê NH",
            icon: "banknote",
            badge: kpi?.unmapped_bank_tx_count || undefined,
          },
          {
            id: "accounting",
            label: "Hỗ trợ Kế toán",
            icon: "shield-check",
            badge: accountingAlertCount || undefined,
          },
        ]}
      />

      {activeTab === "summary" ? (
        <DebtSummaryTab
          items={summaryResp?.items ?? []}
          loading={loading}
          continuity={summaryResp?.continuity ?? null}
          filters={filters}
          onFiltersChange={setFilters}
          onResetFilters={() => {
            const r = defaultYearRange();
            setFilters({
              q: "",
              ledger_type: "all",
              from_date: r.from_date,
              to_date: r.to_date,
              status: "all",
              hide_bank_fees: true,
            });
          }}
          onSelectPartner={(it: PartnerDebtSummaryItem) => openPartner(it.mst_norm, it.ledger_type)}
          onSwitchToBankTab={() => {
            setBankUnmappedDefault(false);
            setActiveTab("bank");
          }}
        />
      ) : activeTab === "individuals" ? (
        <IndividualsTab
          fromDate={filters.from_date}
          toDate={filters.to_date}
          onNotify={notify}
          onSummaryLoaded={(ind) =>
            setIndividualsBadgeCount(
              ind.kpi.piecework_worker_count +
                ind.kpi.personal_sales_buyer_count +
                ind.kpi.payroll_employee_count,
            )
          }
        />
      ) : activeTab === "bank" ? (
        <BankStatementsTab
          initialUnmappedOnly={bankUnmappedDefault}
          fromDate={filters.from_date}
          toDate={filters.to_date}
          onChanged={loadSummary}
          onNotify={notify}
        />
      ) : (
        <AccountingAssistTab
          fromDate={filters.from_date}
          toDate={filters.to_date}
          onOpenPartner={(mst, lt) => openPartner(mst, lt)}
          onNotify={notify}
          onBadgeCountChange={(cnt) => setAccountingAlertCount(cnt)}
        />
      )}

      <PartnerLedgerDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        detail={detail}
        loading={detailLoading}
        fromDate={filters.from_date}
        toDate={filters.to_date}
        onSwitchLedger={(lt) => {
          if (selectedMst) openPartner(selectedMst, lt);
        }}
        onRefresh={refreshAllInDrawer}
        onSignDocument={onSignDocument}
        onNotify={notify}
      />
    </PageShell>
  );
}
