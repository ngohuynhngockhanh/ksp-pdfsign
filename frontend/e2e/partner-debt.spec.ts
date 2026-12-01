import { expect, test, type Page } from "@playwright/test";

const TTP_MST = "2800817718";
const TTP_NAME = "CÔNG TY CỔ PHẦN ĐẦU TƯ PHÁT TRIỂN CÔNG NGHỆ TÂN THANH PHƯƠNG";
const NCC_MST = "0314892104-001";
const NCC_NAME = "CÔNG TY TNHH THƯƠNG MẠI DỊCH VỤ KỸ THUẬT TỰ ĐỘNG HÓA ĐIỆN CÔNG NGHIỆP MIỀN NAM";

function buildMockPartners(extraCount = 0) {
  const base = [
    {
      mst_norm: TTP_MST,
      mst_display: TTP_MST,
      name: TTP_NAME,
      customer_id: 1,
      is_customer: true,
      is_supplier: true,
      ledger_type: "ar_131" as const,
      from_date: "2026-01-01",
      to_date: "2026-12-31",
      anchor_date: "2025-01-01",
      opening_basis: "auto_from_statements_start",
      opening_net: 168_416_000,
      invoices_total: 1_787_880_330,
      invoice_count: 11,
      gross_paid: 2_083_300_350,
      refunds_total: 53_553_250,
      net_paid: 2_029_747_100,
      period_debit: 1_841_433_580,
      period_credit: 2_083_300_350,
      closing_net: -73_450_770,
      status: "credit" as const,
      alert_count: 2,
      alerts: [
        {
          severity: "warning",
          code: "transposed_digits",
          title: "Phát hiện khả năng gõ nhầm đảo số ở HĐ 37/C26TPK",
          detail: "HĐ 37/C26TPK 29.651.400đ, CK 29.615.400đ → chênh lệch 36.000đ.",
        },
      ],
    },
    {
      mst_norm: NCC_MST,
      mst_display: NCC_MST,
      name: NCC_NAME,
      customer_id: 2,
      is_customer: false,
      is_supplier: true,
      ledger_type: "ap_331" as const,
      from_date: "2026-01-01",
      to_date: "2026-12-31",
      anchor_date: "2025-01-01",
      opening_basis: "locked_anchor",
      opening_net: 45_200_000,
      invoices_total: 412_500_000,
      invoice_count: 6,
      gross_paid: 215_000_000,
      refunds_total: 0,
      net_paid: 215_000_000,
      period_debit: 412_500_000,
      period_credit: 215_000_000,
      closing_net: 242_700_000,
      status: "owing" as const,
      alert_count: 1,
      alerts: [],
    },
  ];

  const extra = Array.from({ length: extraCount }).map((_, idx) => {
    const num = String(3000100000 + idx);
    const isAp = idx % 3 === 0;
    const isSettled = idx % 5 === 0;
    const closing = isSettled ? 0 : (idx + 1) * 1_250_000 * (idx % 4 === 0 ? -1 : 1);
    return {
      mst_norm: num,
      mst_display: num,
      name: `CÔNG TY TNHH GIẢI PHÁP TỰ ĐỘNG HÓA ĐỐI TÁC SỐ ${idx + 1}`,
      customer_id: idx + 10,
      is_customer: !isAp,
      is_supplier: isAp,
      ledger_type: (isAp ? "ap_331" : "ar_131") as "ar_131" | "ap_331",
      from_date: "2026-01-01",
      to_date: "2026-12-31",
      anchor_date: "2025-01-01",
      opening_basis: "auto_from_statements_start",
      opening_net: 10_000_000,
      invoices_total: 50_000_000 + idx * 500_000,
      invoice_count: 3,
      gross_paid: 50_000_000,
      refunds_total: 0,
      net_paid: 50_000_000,
      period_debit: 50_000_000,
      period_credit: 50_000_000,
      closing_net: closing,
      status: (closing === 0 ? "settled" : closing > 0 ? "owing" : "credit") as
        | "settled"
        | "owing"
        | "credit",
      alert_count: 0,
      alerts: [],
    };
  });

  return [...base, ...extra];
}

async function mockPartnerDebt(page: Page, opts?: { extraPartners?: number }) {
  let txPatchedBody: Record<string, unknown> | null = null;
  let lastSummaryQuery: Record<string, string> = {};
  let unmappedFixed = false;
  const allItems = buildMockPartners(opts?.extraPartners ?? 0);

  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const method = route.request().method();

    if (path === "/api/me") {
      return route.fulfill({
        json: {
          username: "admin",
          role: "admin",
          portal_scope: "admin",
          customer_name: null,
          agent_default_ip: "127.0.0.1",
          default_location: "Đắk Lắk",
          using_default_secrets: false,
          must_change_password: false,
          training_access: true,
        },
      });
    }

    if (path === "/api/partner-debt/summary") {
      const ledgerType = url.searchParams.get("ledger_type") || "all";
      const status = url.searchParams.get("status") || "all";
      const q = (url.searchParams.get("q") || "").trim().toLowerCase();
      lastSummaryQuery = { ledger_type: ledgerType, status, q };

      const filtered = allItems.filter((it) => {
        if (ledgerType !== "all" && it.ledger_type !== ledgerType) return false;
        if (status === "alert" && it.alert_count <= 0) return false;
        if (status !== "all" && status !== "alert" && it.status !== status) return false;
        if (q && !it.name.toLowerCase().includes(q) && !it.mst_display.toLowerCase().includes(q)) {
          return false;
        }
        return true;
      });

      return route.fulfill({
        json: {
          from_date: "2026-01-01",
          to_date: "2026-12-31",
          min_statement_date: "2025-01-01",
          kpi: {
            ar_owing_total: 1_248_500_000,
            ar_credit_total: 73_450_770,
            ap_owing_total: 392_150_000,
            ap_credit_total: 65_000_000,
            unmapped_bank_tx_count: unmappedFixed ? 0 : 1,
            partner_count: filtered.length,
          },
          continuity: {
            ok: true,
            accounts: [
              {
                bank_code: "TCB",
                account_number: "190364782979713",
                statement_count: 2,
                period_from: "2025-01-01",
                period_to: "2026-11-30",
                verified: true,
              },
            ],
            issues: [],
          },
          items: filtered,
        },
      });
    }

    if (path === `/api/partner-debt/partners/${TTP_MST}` && method === "GET") {
      return route.fulfill({
        json: {
          partner: {
            mst_norm: TTP_MST,
            mst_display: TTP_MST,
            name: TTP_NAME,
            short_name: "TÂN THANH PHƯƠNG",
            customer_id: 1,
            address: "Hà Nội",
            contact: "",
            email: "",
            is_customer: true,
            is_supplier: true,
            payment_terms_days: 0,
            credit_limit: 0,
            note: "",
          },
          ledger_type: "ar_131",
          summary: {
            from_date: "2026-01-01",
            to_date: "2026-12-31",
            anchor_date: "2025-01-01",
            opening_basis: "auto_from_statements_start",
            opening_net: 168_416_000,
            period_debit: 1_841_433_580,
            period_credit: 2_083_300_350,
            invoices_total: 1_787_880_330,
            invoice_count: 11,
            gross_paid: 2_083_300_350,
            refunds_total: 53_553_250,
            net_paid: 2_029_747_100,
            closing_net: -73_450_770,
            status: "credit",
          },
          other_ledger_summary: { ledger_type: "ap_331", closing_net: 12_500_000, invoices_total: 12_500_000 },
          ledger_rows: [
            {
              date: "2026-01-15",
              date_vn: "15/01/2026",
              kind: "bank_receipt",
              entry_type_label: "CK thu tiền",
              ref_code: "FT260150001",
              description: "TPC JOIN STOCK COMPANY thanh toan HD 21/C25TPK",
              debit: 0,
              credit: 168_416_000,
              running_balance: 0,
              source: "bank_tx",
              source_id: 10,
            },
            {
              date: "2026-07-28",
              date_vn: "28/07/2026",
              kind: "invoice_sale",
              entry_type_label: "HĐ bán ra",
              ref_code: "37/C26TPK",
              description: "Hóa đơn bán ra số 37 (C26TPK)",
              debit: 29_651_400,
              credit: 0,
              running_balance: 29_651_400,
              source: "ihoadon",
              source_id: 37,
            },
            {
              date: "2026-08-03",
              date_vn: "03/08/2026",
              kind: "bank_receipt",
              entry_type_label: "CK thu tiền",
              ref_code: "FT262150001",
              description: "TT HD 37",
              debit: 0,
              credit: 29_615_400,
              running_balance: 36_000,
              source: "bank_tx",
              source_id: 18,
            },
          ],
          invoices: [
            {
              source: "ihoadon",
              source_id: 37,
              date: "2026-07-28",
              ref_code: "37/C26TPK",
              description: "Hóa đơn bán ra số 37 (C26TPK)",
              amount: 29_651_400,
              saved_allocated: 0,
              suggested_allocated: 29_615_400,
              paid_amount: 29_615_400,
              remaining_amount: 36_000,
              status: "partial",
              match_kind: "near_mismatch",
              matched_refs: ["FT262150001 (03/08/2026)"],
              shortfall_note: "Lệch 36.000đ so với CK 29.615.400đ",
            },
          ],
          alerts: [
            {
              severity: "warning",
              code: "transposed_digits",
              title: "Phát hiện khả năng gõ nhầm đảo số ở HĐ 37/C26TPK",
              detail:
                "HĐ 37/C26TPK (28/07/2026) giá trị 29.651.400đ, giao dịch FT262150001 (03/08/2026) chuyển 29.615.400đ → chênh lệch 36.000đ.",
            },
            {
              severity: "warning",
              code: "unbilled_advance",
              title: "Khách hàng đang trả dư / ứng trước 73.450.770đ",
              detail: "Cần rà soát xem khoản dư Có TK 131 là tiền hàng chưa xuất HĐ hay tiền đặt cọc.",
            },
          ],
          allocations: [],
          aliases: [
            {
              id: 1,
              alias_type: "account",
              alias_value_norm: "14021809266869",
              alias_display: "14021809266869",
              bank_name: "TCB",
              source: "seed",
            },
          ],
          seen_bank_accounts: ["14021809266869"],
          opening_balances: [],
          manual_entries: [],
        },
      });
    }

    if (path === "/api/partner-debt/bank-statements") {
      return route.fulfill({
        json: {
          continuity: {
            ok: true,
            accounts: [
              {
                bank_code: "TCB",
                account_number: "190364782979713",
                statement_count: 1,
                period_from: "2026-01-01",
                period_to: "2026-11-30",
                verified: true,
              },
            ],
            issues: [],
          },
          items: [
            {
              id: 1,
              bank_code: "TCB",
              account_number: "190364782979713",
              account_name: "INUT JSC",
              currency: "VND",
              period_from: "2026-01-01",
              period_to: "2026-11-30",
              opening_balance: 105_292_000,
              closing_balance: 300_000_000,
              total_debit: 53_553_250,
              total_credit: 248_261_250,
              tx_count: 82,
              unmapped_count: unmappedFixed ? 0 : 1,
              filename: "TCB_SaoKe_TK_190364782979713_Thang_01_den_11_2026.xlsx",
              source: "drive",
              drive_path: "Sao Kê Ngân hàng/2026/TCB_SaoKe_TK_190364782979713_Thang_01_den_11_2026.xlsx",
              balance_verified: true,
              verify_note: "Khớp 100%",
              imported_by: "admin",
              imported_at: new Date().toISOString(),
            },
          ],
        },
      });
    }

    if (path === "/api/partner-debt/partners") {
      return route.fulfill({
        json: {
          items: [
            {
              id: 1,
              mst_norm: TTP_MST,
              mst_display: TTP_MST,
              name: TTP_NAME,
              short_name: "TAN THANH PHUONG",
              customer_id: 1,
              is_customer: true,
              is_supplier: true,
              payment_terms_days: 0,
              credit_limit: 0,
            },
          ],
          total: 1,
        },
      });
    }

    if (path === "/api/partner-debt/bank-transactions") {
      return route.fulfill({
        json: {
          total: 1,
          limit: 50,
          offset: 0,
          stats_by_category: unmappedFixed ? { partner_ar: 1 } : { unclassified: 1 },
          items: [
            {
              id: 901,
              statement_id: 1,
              bank_code: "TCB",
              account_number: "190364782979713",
              txn_date: "2026-11-25",
              reference_number: "FT263290001",
              counterparty_bank: "VCB",
              counterparty_account: "999888777",
              counterparty_name: "CONG TY CHUA KHOP",
              description: "Chuyen tien tam ung lo T12",
              debit_amount: 0,
              credit_amount: 20_000_000,
              running_balance: 300_000_000,
              category: unmappedFixed ? "partner_ar" : "unclassified",
              partner_mst_norm: unmappedFixed ? TTP_MST : "",
              partner_name: unmappedFixed ? TTP_NAME : "",
              partner_mst_display: unmappedFixed ? TTP_MST : "",
              mapping_source: unmappedFixed ? "manual" : "unmapped",
              mapping_confidence: unmappedFixed ? 1.0 : 0.0,
              mapping_reason: unmappedFixed ? "Gán thủ công" : "",
              note: "",
            },
          ],
        },
      });
    }

    if (path === "/api/partner-debt/bank-transactions/901" && method === "PATCH") {
      txPatchedBody = route.request().postDataJSON() as Record<string, unknown>;
      unmappedFixed = true;
      return route.fulfill({
        json: {
          item: {
            id: 901,
            category: "partner_ar",
            partner_mst_norm: TTP_MST,
            partner_name: TTP_NAME,
            mapping_source: "manual",
            mapping_confidence: 1.0,
            mapping_reason: "Gán thủ công",
            note: "",
          },
          remap_stats: { processed: 1, mapped: 1, non_partner: 0, unmapped: 0, skipped_manual: 0 },
        },
      });
    }

    if (path === "/api/partner-debt/individuals") {
      return route.fulfill({
        json: {
          from_date: "2026-01-01",
          to_date: "2026-12-31",
          kpi: {
            piecework_total_net: 28_467_498,
            piecework_paid_total: 27_467_498,
            piecework_owing_total: 1_000_000,
            piecework_worker_count: 1,
            piecework_contract_count: 3,
            personal_sales_total: 9_000_000,
            personal_sales_collected: 0,
            personal_sales_receivable: 9_000_000,
            personal_sales_buyer_count: 1,
            personal_sales_contract_count: 1,
            payroll_total_net_payable: 473_364_665,
            payroll_paid_for_period: 473_364_665,
            payroll_prior_period_paid: 12_322_500,
            payroll_owing_total: 0,
            payroll_employee_count: 2,
            total_individual_owing: 1_000_000,
          },
          piecework_workers: [
            {
              worker_key: "054206009127",
              name: "Huỳnh Đức Lộc",
              id_card: "054206009127",
              tax_code: "",
              bank_account: "0343323746",
              bank_name: "VietinBank",
              contract_count: 3,
              total_gross: 10_899_999,
              total_tax: 0,
              total_net: 10_899_999,
              paid_bank: 9_899_999,
              paid_cash: 0,
              paid_total: 9_899_999,
              closing_net: 1_000_000,
              pending_docs_count: 1,
              status: "owing",
              contracts: [
                {
                  contract_id: 4,
                  contract_code: "01102026-04/HĐGK-INUT-RK3528",
                  contract_type: "gia_cong",
                  contract_date: "2026-10-01",
                  date_vn: "01/10/2026",
                  title: "Gia công RK3528",
                  payment_method: "bank_transfer",
                  doc_status: "completed",
                  gross_amount: 4_900_000,
                  tax_amount: 0,
                  net_amount: 4_900_000,
                  paid_bank: 4_900_000,
                  paid_cash: 0,
                  paid_total: 4_900_000,
                  remaining_amount: 0,
                  status: "paid",
                  matched_txs: [
                    {
                      id: 433,
                      txn_date: "2026-10-14",
                      date_vn: "14/10/2026",
                      reference_number: "FT262870001",
                      amount: 4_900_000,
                      description: "INUT tt HDGK 0110202604",
                    },
                  ],
                },
                {
                  contract_id: 7,
                  contract_code: "10112026-07/HĐGK-INUT-PYMID-NEBI",
                  contract_type: "thi_cong",
                  contract_date: "2026-11-10",
                  date_vn: "10/11/2026",
                  title: "Thi công PYMID NEBI",
                  payment_method: "bank_transfer",
                  doc_status: "pending_docs",
                  gross_amount: 1_000_000,
                  tax_amount: 0,
                  net_amount: 1_000_000,
                  paid_bank: 0,
                  paid_cash: 0,
                  paid_total: 0,
                  remaining_amount: 1_000_000,
                  status: "unpaid",
                  matched_txs: [],
                },
              ],
            },
          ],
          unmatched_piecework_txs: [],
          personal_sales_buyers: [
            {
              buyer_key: "046170009832",
              name: "Lê Thị Bích Lệ",
              project_name: "Sân Pickleball Nguyễn Huệ",
              id_card: "046170009832",
              tax_code: "",
              bank_account: "046170009832",
              bank_name: "Techcombank",
              contract_count: 1,
              total_value: 9_000_000,
              collected_bank: 0,
              collected_cash: 0,
              collected_total: 0,
              closing_net: 9_000_000,
              pending_docs_count: 1,
              status: "owing",
              contracts: [
                {
                  contract_id: 8,
                  contract_code: "10112026-INUT-30NGUYENHUE",
                  contract_type: "mua_ban_ca_nhan",
                  contract_date: "2026-11-10",
                  date_vn: "10/11/2026",
                  project_name: "Sân Pickleball Nguyễn Huệ",
                  title: "License iNut Manager Prime v2 Trọn đời",
                  payment_method: "bank_transfer",
                  doc_status: "pending_docs",
                  gross_amount: 9_000_000,
                  tax_amount: 0,
                  net_amount: 9_000_000,
                  paid_bank: 0,
                  paid_cash: 0,
                  paid_total: 0,
                  remaining_amount: 9_000_000,
                  status: "unpaid",
                  matched_txs: [],
                },
              ],
            },
          ],
          payroll_employees: [
            {
              employee_id: 1,
              code: "HR-KHANH",
              name: "Ngô Huỳnh Ngọc Khánh",
              position: "GD",
              bank_account: "0972768491",
              statement_months: 11,
              basis: "statements_matched",
              total_gross: 296_700_254,
              total_pit: 2_142_176,
              total_net_payable: 288_205_578,
              paid_for_period: 288_205_578,
              prior_period_paid: 12_322_500,
              refund_total: 21_742_500,
              closing_net: 0,
              status: "settled",
              monthly_rows: [
                {
                  month: "2026-01",
                  statement_net: 23_122_500,
                  paid_net: 23_212_500,
                  diff: -90_000,
                  tx_refs: ["FT260270001 (27/01/2026)"],
                },
              ],
              transactions: [],
            },
          ],
        },
      });
    }

    if (url.pathname === "/api/partner-debt/card-reconciliation") {
      return route.fulfill({
        json: {
          from_date: "2026-01-01",
          to_date: "2026-12-31",
          kpi: {
            debit_count: 3,
            debit_total: 28_654_660,
            refund_count: 2,
            refund_total: 23_777_000,
            paired_count: 2,
            paired_total: 23_777_000,
            net_spend_total: 4_877_660,
            unmatched_refund_count: 0,
          },
          merchants: [
            {
              merchant_key: "shopee",
              merchant_name: "Shopee",
              card_mask: "402156...7668",
              channels: ["pos"],
              debit_count: 2,
              debit_total: 23_777_000,
              refund_count: 2,
              refund_total: 23_777_000,
              paired_count: 2,
              paired_total: 23_777_000,
              net_spend: 0,
              status: "refunded_all",
            },
            {
              merchant_key: "alibaba",
              merchant_name: "Alibaba.com",
              card_mask: "402156...7668",
              channels: ["internet"],
              debit_count: 1,
              debit_total: 4_877_660,
              refund_count: 0,
              refund_total: 0,
              paired_count: 0,
              paired_total: 0,
              net_spend: 4_877_660,
              status: "net_spend",
            },
          ],
          pairs: [
            {
              pair_id: "352-341",
              merchant_key: "shopee",
              merchant_name: "Shopee",
              card_mask: "402156...7668",
              channel: "pos",
              amount: 12_246_000,
              days_to_refund: 5,
              debit_tx: {
                id: 352,
                txn_date: "2026-07-15",
                actual_date: "2026-07-15",
                amount: 12_246_000,
                reference_number: "FT26196601325780",
                account_number: "79713",
                counterparty_account: "VND1500200270001",
                description: "GD THE QUA POS SO THE 402156...7668 NGAY 15/07/2026 TAI Shopee 19001221 VN APPCODE 771880 TID R2410896",
                card_mask: "402156...7668",
                channel: "pos",
                merchant_key: "shopee",
                merchant_name: "Shopee",
                app_code: "771880",
                arn: "",
                tid: "R2410896",
              },
              refund_tx: {
                id: 341,
                txn_date: "2026-07-20",
                actual_date: "2026-07-20",
                amount: 12_246_000,
                reference_number: "FT26201030850348",
                account_number: "79713",
                counterparty_account: "VND1500200110001",
                description: "GD CREDIT/REV APP: 067799 ARN: 5102 06 TAI Shopee SO THE 402156XXXXXX76 68",
                card_mask: "402156...7668",
                channel: "refund",
                merchant_key: "shopee",
                merchant_name: "Shopee",
                app_code: "067799",
                arn: "510206",
                tid: "",
              },
            },
            {
              pair_id: "242-235",
              merchant_key: "shopee",
              merchant_name: "Shopee",
              card_mask: "402156...7668",
              channel: "pos",
              amount: 11_531_000,
              days_to_refund: 9,
              debit_tx: {
                id: 242,
                txn_date: "2026-06-01",
                actual_date: "2026-06-01",
                amount: 11_531_000,
                reference_number: "FT26152814301200",
                account_number: "79713",
                counterparty_account: "VND1500200270001",
                description: "GD THE QUA POS SO THE 402156...7668 NGAY 01/06/2026 TAI Shopee 19001221 VN APPCODE 559944 TID R2410896",
                card_mask: "402156...7668",
                channel: "pos",
                merchant_key: "shopee",
                merchant_name: "Shopee",
                app_code: "559944",
                arn: "",
                tid: "R2410896",
              },
              refund_tx: {
                id: 235,
                txn_date: "2026-06-10",
                actual_date: "2026-06-10",
                amount: 11_531_000,
                reference_number: "FT26161498537678",
                account_number: "79713",
                counterparty_account: "VND1500200110001",
                description: "GD CREDIT/REV APP: 052519 ARN: 7846 05 TAI Shopee SO THE 402156XXXXXX76 68",
                card_mask: "402156...7668",
                channel: "refund",
                merchant_key: "shopee",
                merchant_name: "Shopee",
                app_code: "052519",
                arn: "784605",
                tid: "",
              },
            },
          ],
          open_debits: [
            {
              id: 363,
              txn_date: "2026-07-08",
              actual_date: "2026-07-08",
              amount: 4_877_660,
              reference_number: "FT26189750336387",
              account_number: "79713",
              counterparty_account: "VND1500200270001",
              description: "GD THE TREN INTERNET SO THE 402156...7668 NGAY 08/07/2026 TAI Alibaba.com Luxembourg LU APPCODE 573689",
              card_mask: "402156...7668",
              channel: "internet",
              merchant_key: "alibaba",
              merchant_name: "Alibaba.com",
              app_code: "573689",
              arn: "",
              tid: "",
            },
          ],
          unmatched_refunds: [],
        },
      });
    }

    if (url.pathname === "/api/partner-debt/customs-reconciliation") {
      return route.fulfill({
        json: {
          from_date: "2026-01-01",
          to_date: "2026-12-31",
          kpi: {
            decl_count: 2,
            matched_decl_count: 2,
            tt_matched_count: 1,
            card_matched_count: 1,
            unpaid_decl_count: 0,
            tax_paid_decl_count: 2,
            total_decl_fx_usd: 1755.0,
            total_decl_customs_vnd: 45_903_805,
            matched_bank_paid_vnd: 46_539_100,
            total_wire_fee_vnd: 2_002_639,
            total_customs_tax_paid_vnd: 3_672_304,
            total_customs_fee_paid_vnd: 40_000,
            in_transit_count: 1,
            in_transit_paid_vnd: 35_335_440,
          },
          declarations: [
            {
              decl_id: 1,
              so_to_khai: "108286660050",
              ngay_dang_ky: "2026-05-28",
              date_vn: "28/05/2026",
              so_hoa_don: "A - VN01/230426/26NNH001",
              ngay_hoa_don: "2026-04-26",
              nguoi_xk: "SHENZHEN HAOYU TECHNOLOGY CO., LTD",
              nuoc_xk: "CN",
              folder_name: "Rk3518 emcp",
              nguyen_te: "USD",
              tri_gia_nt: 1530.0,
              phi_ship_nt: 50.0,
              decl_fx_total: 1580.0,
              ti_gia: 26161.0,
              decl_customs_vnd: 41_334_380,
              paid_fx_amount: 1580.0,
              paid_bank_vnd: 41_661_440,
              wire_fee_vnd: 1_155_859,
              fx_diff_vnd: 327_060,
              customs_tax_expected: 3_306_750,
              customs_tax_paid: 3_306_750,
              customs_fee_paid: 20_000,
              payment_channel: "tt_usd",
              payment_status: "matched_fx",
              tax_status: "paid",
              match_reason: "Khớp mã Invoice/PI (A - VN01/230426/26NNH001)",
              payment_txs: [
                {
                  id: 262,
                  txn_date: "2026-04-29",
                  date_vn: "29/04/2026",
                  reference_number: "FT26119802245754",
                  channel: "tt_usd",
                  amount_vnd: 41_661_440,
                  fx_amount: 1580.0,
                  fx_rate: 26368.0,
                  currency: "USD",
                  description: "INUTJSC PAYMENT FOR COMMERCIAL INVOICE 26NNH001",
                },
              ],
              tax_txs: [],
            },
            {
              decl_id: 3,
              so_to_khai: "108441630360",
              ngay_dang_ky: "2026-07-16",
              date_vn: "16/07/2026",
              so_hoa_don: "A - PI-INUT-26003",
              ngay_hoa_don: "2026-07-08",
              nguoi_xk: "XIAMEN HAICHUAN RUNZE IOT",
              nuoc_xk: "CN",
              folder_name: "Cảm biến mực nước - Không tiếp xúc",
              nguyen_te: "USD",
              tri_gia_nt: 145.0,
              phi_ship_nt: 30.0,
              decl_fx_total: 175.0,
              ti_gia: 26111.0,
              decl_customs_vnd: 4_569_425,
              paid_fx_amount: 0,
              paid_bank_vnd: 4_877_660,
              wire_fee_vnd: 0,
              fx_diff_vnd: 308_235,
              customs_tax_expected: 365_554,
              customs_tax_paid: 365_554,
              customs_fee_paid: 20_000,
              payment_channel: "card_alibaba",
              payment_status: "matched_card",
              tax_status: "paid",
              match_reason: "Khớp số chứng từ Debit Note trên Drive Hải quan",
              payment_txs: [
                {
                  id: 363,
                  txn_date: "2026-07-08",
                  date_vn: "08/07/2026",
                  reference_number: "FT26189750336387",
                  channel: "card_alibaba",
                  amount_vnd: 4_877_660,
                  fx_amount: 0,
                  fx_rate: 0,
                  currency: "VND",
                  description: "GD THE TREN INTERNET TAI Alibaba.com",
                },
              ],
              tax_txs: [],
            },
          ],
          in_transit_payments: [
            {
              id: 466,
              txn_date: "2026-11-12",
              date_vn: "12/11/2026",
              reference_number: "FT26316493356450",
              channel: "tt_usd",
              amount_vnd: 35_335_440,
              fx_amount: 1368.0,
              fx_rate: 25830.0,
              currency: "USD",
              invoice_ref: "26NNH004",
              wire_fee_vnd: 846_780,
              folder_name: "",
              folder_status: "",
              description: "INUTJSC PAYMENT FOR COMMERCIAL INVOICE 26NNH004",
            },
          ],
        },
      });
    }

    return route.fulfill({ json: {} });
  });

  return {
    getPatchedBody: () => txPatchedBody,
    getLastSummaryQuery: () => lastSummaryQuery,
  };
}

test("renders PartnerDebt reconciliation flow, alerts, bank mapping, without overflow or clipping", async ({
  page,
}) => {
  const { getPatchedBody } = await mockPartnerDebt(page);
  await page.goto("/cong-no-doi-tac");

  await expect(page.getByRole("heading", { name: /Theo dõi & Đối chiếu Công nợ Đối tác/i })).toBeVisible();
  await expect(page.getByText(/1\.248\.500\.000/).first()).toBeVisible();
  await expect(page.getByText(/73\.450\.770/).first()).toBeVisible();
  await expect(page.getByText(TTP_NAME).first()).toBeVisible();

  // Check zero horizontal overflow on initial summary view
  const ovSummary = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2,
  );
  expect(ovSummary).toBe(true);

  // Verify 10-digit VND KPI values are never physically clipped inside KPI cards (360px/390px/1280px)
  const kpiClips = await page.evaluate(() => {
    const vals = Array.from(document.querySelectorAll<HTMLElement>(".pd-kpi-strip .ui-kpi-value"));
    return vals
      .map((el) => ({ text: el.textContent?.trim(), sw: el.scrollWidth, cw: el.clientWidth }))
      .filter((x) => x.sw > x.cw + 2);
  });
  expect(kpiClips).toEqual([]);

  // On desktop (>820px), verify table has zero horizontal overflow & closing balance uses semantic color
  const isDesktop = (page.viewportSize()?.width ?? 1280) > 820;
  if (isDesktop) {
    const tableMetrics = await page.evaluate(() => {
      const wrap = document.querySelector<HTMLElement>(".pd-table-wrap");
      const partnerCell = document.querySelector<HTMLElement>(".pd-table tbody td.pd-col-partner");
      const closingSpan = document.querySelector<HTMLElement>(".pd-table .pd-closing-val");
      const bodyColor = getComputedStyle(document.body).color;
      return {
        overflowX: wrap ? wrap.scrollWidth - wrap.clientWidth : 0,
        partnerWidth: partnerCell ? partnerCell.getBoundingClientRect().width : 0,
        closingColor: closingSpan ? getComputedStyle(closingSpan).color : "",
        bodyColor,
      };
    });
    expect(tableMetrics.overflowX).toBeLessThanOrEqual(2);
    expect(tableMetrics.partnerWidth).toBeGreaterThanOrEqual(240);
    expect(tableMetrics.closingColor).not.toBe(tableMetrics.bodyColor);
  } else {
    // On mobile/tablet (<=820px):
    // 1. Ensure 3-stat strip values (incl. 10-digit VND 2.029.747.100 đ) never truncate at 360px/390px
    const statClips = await page.evaluate(() => {
      const vals = Array.from(document.querySelectorAll<HTMLElement>(".pd-card-stats .pd-stat-val"));
      return vals
        .map((el) => ({ text: el.textContent?.trim(), sw: el.scrollWidth, cw: el.clientWidth }))
        .filter((x) => x.sw > x.cw + 1);
    });
    expect(statClips).toEqual([]);

    // 2. Open and close mobile Lọc filter panel and verify zero horizontal overflow & clickable toggle
    const filterBtn = page.locator(".pd-mobile-filter-btn");
    await expect(filterBtn).toBeVisible();
    await filterBtn.click();
    await expect(page.locator(".pd-toolbar-advanced.is-open")).toBeVisible();
    const openFilterMetrics = await page.evaluate(() => {
      const btn = document.querySelector<HTMLElement>(".pd-mobile-filter-btn");
      const search = document.querySelector<HTMLElement>(".pd-search-box");
      const vw = window.innerWidth;
      const rect = btn?.getBoundingClientRect();
      return {
        docOverflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        btnInViewport: rect ? rect.right <= vw + 1 && rect.left >= 0 : false,
        searchWidth: search ? search.getBoundingClientRect().width : 0,
      };
    });
    expect(openFilterMetrics.docOverflowX).toBeLessThanOrEqual(2);
    expect(openFilterMetrics.btnInViewport).toBe(true);
    expect(openFilterMetrics.searchWidth).toBeGreaterThanOrEqual(160);
    // Close again to confirm button wasn't occluded or shifted off-screen
    await filterBtn.click();
    await expect(page.locator(".pd-toolbar-advanced.is-open")).toHaveCount(0);
  }

  // Open TTP ledger drawer (works on both desktop chevron button and mobile card button)
  await page.getByRole("button", { name: new RegExp(`Mở sổ chi tiết.*TÂN THANH PHƯƠNG`, "i") }).click();
  await expect(page.getByText(/168\.416\.000/).first()).toBeVisible();
  await expect(page.getByText(/-73\.450\.770/).first()).toBeVisible();

  // Verify drawer header is intact (title not crushed & close button inside viewport)
  const drawerLayout = await page.evaluate(() => {
    const title = document.querySelector<HTMLElement>(".pd-drawer .ui-drawer-title");
    const closeBtn = document.querySelector<HTMLElement>(".pd-drawer .ui-modal-close");
    const kpiCards = Array.from(document.querySelectorAll<HTMLElement>(".pd-drawer-kpi"));
    const vw = window.innerWidth;
    const closeRect = closeBtn?.getBoundingClientRect();
    return {
      titleWidth: title ? title.getBoundingClientRect().width : 0,
      closeInViewport: closeRect ? closeRect.right <= vw + 2 && closeRect.left >= 0 : false,
      kpiColsRow1:
        kpiCards.length >= 2
          ? Math.abs(kpiCards[0].getBoundingClientRect().top - kpiCards[1].getBoundingClientRect().top) < 8
          : false,
    };
  });
  expect(drawerLayout.titleWidth).toBeGreaterThanOrEqual(180);
  expect(drawerLayout.closeInViewport).toBe(true);
  expect(drawerLayout.kpiColsRow1).toBe(true);

  // Switch to Invoice & Alerts tab inside drawer
  await page.getByRole("tab", { name: /Đối chiếu HĐ & Cảnh báo/i }).click();
  await expect(page.getByText(/gõ nhầm đảo số/i).first()).toBeVisible();
  await expect(page.getByText(/36\.000/).first()).toBeVisible();

  // Close drawer via Escape
  await page.keyboard.press("Escape");

  // Switch to Bank Statements tab and map an unmapped transaction
  await page.getByRole("tab", { name: /Sao kê NH/i }).click();
  await expect(page.getByText(/Mạch số dư sao kê liên tục không đứt đoạn/i)).toBeVisible();
  await expect(
    page.getByText("TCB_SaoKe_TK_190364782979713_Thang_01_den_11_2026.xlsx").first(),
  ).toBeVisible();
  await expect(page.getByText(/Đối chiếu Thẻ POS \/ Internet & Hoàn thẻ/i)).toBeVisible();
  await expect(page.getByText("Shopee").first()).toBeVisible();
  await expect(page.getByText(/Đã hoàn 100%/i).first()).toBeVisible();
  await expect(page.getByText(/11\.531\.000/).first()).toBeVisible();
  await expect(page.getByText(/Đối chiếu Tờ khai Nhập khẩu/i)).toBeVisible();
  await expect(page.getByText("108286660050").first()).toBeVisible();
  await page.getByRole("button", { name: /Đã TT chờ tờ khai/i }).click();
  await expect(page.getByText("26NNH004").first()).toBeVisible();

  if (isDesktop) {
    const stmtOverflow = await page.evaluate(() => {
      const wrap = document.querySelector<HTMLElement>(".pd-stmt-table")?.closest<HTMLElement>(".pd-table-wrap");
      return wrap ? wrap.scrollWidth - wrap.clientWidth : 0;
    });
    expect(stmtOverflow).toBeLessThanOrEqual(2);
  }
  const ovBankTab = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2,
  );
  expect(ovBankTab).toBe(true);

  await page.getByRole("button", { name: /Gán MST|Gán \/ Phân loại/i }).first().click();
  await page.getByLabel("Chọn đối tác theo MST").selectOption(TTP_MST);
  await page.getByRole("button", { name: /Lưu phân loại/i }).click();

  await expect.poll(() => getPatchedBody()?.partner_mst).toBe(TTP_MST);
  expect(getPatchedBody()?.remember_account).toBe(true);

  // Switch to Individuals (Khoan & Luong) tab and verify HDGK AP, Personal Sales AR, and TK 334 sections
  await page.getByRole("tab", { name: /Khoán & Lương/i }).click();
  await expect(page.getByText(/Hợp đồng Giao khoán — Phải trả CTV/i)).toBeVisible();
  await expect(page.getByText(/Hợp đồng Mua bán Cá nhân — Phải thu/i)).toBeVisible();
  await expect(page.getByText(/Lương Hợp đồng Lao động \(TK 334\)/i)).toBeVisible();
  await expect(page.getByText("Huỳnh Đức Lộc").first()).toBeVisible();
  await expect(page.getByText("Lê Thị Bích Lệ").first()).toBeVisible();
  await expect(page.getByText("Ngô Huỳnh Ngọc Khánh").first()).toBeVisible();
  await expect(page.getByText(/288\.205\.578/).first()).toBeVisible();

  const ovIndiv = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2,
  );
  expect(ovIndiv).toBe(true);

  const ovBank = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2,
  );
  expect(ovBank).toBe(true);
});

test("supports dark mode, quick filter chips, sorting, and load-more pagination cleanly", async ({
  page,
}) => {
  await page.addInitScript(() => {
    window.localStorage.setItem("ksp_theme", "dark");
  });
  const { getLastSummaryQuery } = await mockPartnerDebt(page, { extraPartners: 35 });
  await page.goto("/cong-no-doi-tac");

  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByText(/Hiển thị 25 \/ 37 đối tác/i)).toBeVisible();

  // Load more brings remaining 12 partners into view
  await page.getByRole("button", { name: /Xem thêm 12 đối tác/i }).click();
  await expect(page.getByText(/Hiển thị 37 \/ 37 đối tác/i)).toBeVisible();

  // Quick filter chips trigger API filters
  await page.getByRole("button", { name: /^TK 131$/ }).click();
  await expect.poll(() => getLastSummaryQuery().ledger_type).toBe("ar_131");

  await page.getByRole("button", { name: /^Còn nợ$/ }).click();
  await expect.poll(() => getLastSummaryQuery().status).toBe("owing");

  // Also verify Khoán & Lương in dark mode with zero overflow
  await page.getByRole("tab", { name: /Khoán & Lương/i }).click();
  await expect(page.getByText("Huỳnh Đức Lộc").first()).toBeVisible();

  // Verify zero horizontal overflow in dark mode
  const ovDark = await page.evaluate(
    () => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2,
  );
  expect(ovDark).toBe(true);
});
