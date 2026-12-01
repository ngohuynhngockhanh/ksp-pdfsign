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
import { BankStatementsTab } from "./partner-debt/BankStatementsTab";
import { DebtSummaryTab, type DebtSummaryFilterState } from "./partner-debt/DebtSummaryTab";
import { PartnerLedgerDrawer } from "./partner-debt/PartnerLedgerDrawer";
import { fmtVnd } from "./partner-debt/helpers";

export type PartnerDebtMainTab = "summary" | "bank";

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

  return (
    <PageShell maxWidth="wide" data-page="partner-debt">
      <PageHeader
        icon="banknote"
        eyebrow="Kế toán Công nợ · Ánh xạ theo MST"
        title="Theo dõi & Đối chiếu Công nợ Đối tác (TK 131 / 331)"
        subtitle="Tổng hợp hóa đơn bán ra (iHOADON), hóa đơn mua vào và sao kê ngân hàng Techcombank / Vietcombank xuyên suốt nhiều năm theo từng Mã số thuế."
        actions={
          <AppButton
            size="sm"
            variant="secondary"
            leftIcon="refresh"
            loading={loading}
            onClick={loadSummary}
          >
            Làm mới
          </AppButton>
        }
      />

      {banner && (
        <div className="ui-mb-3">
          <InlineAlert tone={banner.tone} onDismiss={() => setBanner(null)}>
            {banner.msg}
          </InlineAlert>
        </div>
      )}

      <KpiStrip
        columns={4}
        loading={!summaryResp && loading}
        items={[
          {
            label: "Phải thu KH còn nợ (TK 131)",
            value: fmtVnd(kpi?.ar_owing_total ?? 0),
            sub: "Khách hàng chưa tất toán",
            icon: "wallet",
            tone: "warning",
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) => ({ ...f, ledger_type: "ar_131", status: "owing" }));
            },
          },
          {
            label: "KH trả dư / Ứng trước (TK 131)",
            value: fmtVnd(kpi?.ar_credit_total ?? 0),
            sub: "Khoản INUT đang nhận dư / cọc",
            icon: "coins",
            tone: "brand",
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) => ({ ...f, ledger_type: "ar_131", status: "credit" }));
            },
          },
          {
            label: "Phải trả NCC (TK 331)",
            value: fmtVnd(kpi?.ap_owing_total ?? 0),
            sub: `Trả trước NCC: ${fmtVnd(kpi?.ap_credit_total ?? 0)}`,
            icon: "building-2",
            tone: (kpi?.ap_owing_total ?? 0) > 0 ? "danger" : "success",
            onClick: () => {
              setActiveTab("summary");
              setFilters((f) => ({ ...f, ledger_type: "ap_331", status: "all" }));
            },
          },
          {
            label: "GD ngân hàng chưa khớp MST",
            value: String(kpi?.unmapped_bank_tx_count ?? 0),
            sub: "Bấm để gán STK / phân loại",
            icon: (kpi?.unmapped_bank_tx_count ?? 0) > 0 ? "alert-triangle" : "check-circle",
            tone: (kpi?.unmapped_bank_tx_count ?? 0) > 0 ? "danger" : "success",
            onClick: () => {
              setBankUnmappedDefault(true);
              setActiveTab("bank");
            },
          },
        ]}
      />

      <div className="ui-mt-4">
        <ResponsiveTabs<PartnerDebtMainTab>
          active={activeTab}
          onChange={(t) => {
            if (t === "bank") setBankUnmappedDefault(false);
            setActiveTab(t);
          }}
          tabs={[
            {
              id: "summary",
              label: "Bảng Công nợ Theo Đối tác",
              icon: "scale",
              badge: summaryResp?.items.length ?? 0,
            },
            {
              id: "bank",
              label: "Sao kê & Giao dịch NH",
              icon: "banknote",
              badge: kpi?.unmapped_bank_tx_count || undefined,
            },
          ]}
        />
      </div>

      <div className="ui-mt-3">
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
        ) : (
          <BankStatementsTab
            initialUnmappedOnly={bankUnmappedDefault}
            onChanged={loadSummary}
            onNotify={notify}
          />
        )}
      </div>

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
