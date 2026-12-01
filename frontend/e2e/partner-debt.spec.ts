import { expect, test, type Page } from "@playwright/test";

const TTP_MST = "2800817718";
const TTP_NAME = "CÔNG TY CỔ PHẦN ĐẦU TƯ PHÁT TRIỂN CÔNG NGHỆ TÂN THANH PHƯƠNG";

async function mockPartnerDebt(page: Page) {
  let txPatchedBody: Record<string, unknown> | null = null;
  let unmappedFixed = false;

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
      return route.fulfill({
        json: {
          from_date: "2026-01-01",
          to_date: "2026-12-31",
          min_statement_date: "2025-01-01",
          kpi: {
            ar_owing_total: 15_000_000,
            ar_credit_total: 73_450_770,
            ap_owing_total: 0,
            ap_credit_total: 0,
            unmapped_bank_tx_count: unmappedFixed ? 0 : 1,
            partner_count: 1,
          },
          continuity: {
            ok: true,
            accounts: [
              {
                bank_code: "TCB",
                account_number: "79713",
                statement_count: 2,
                period_from: "2025-01-01",
                period_to: "2026-11-30",
                verified: true,
              },
            ],
            issues: [],
          },
          items: [
            {
              mst_norm: TTP_MST,
              mst_display: TTP_MST,
              name: TTP_NAME,
              customer_id: 1,
              is_customer: true,
              is_supplier: false,
              ledger_type: "ar_131",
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
              status: "credit",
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
          ],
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
            is_supplier: false,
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
          other_ledger_summary: { ledger_type: "ap_331", closing_net: 0, invoices_total: 0 },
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
              detail: "HĐ 37/C26TPK (28/07/2026) giá trị 29.651.400đ, giao dịch FT262150001 (03/08/2026) chuyển 29.615.400đ → chênh lệch 36.000đ.",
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
                account_number: "79713",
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
              account_number: "79713",
              account_name: "INUT JSC",
              currency: "VND",
              period_from: "2026-01-01",
              period_to: "2026-11-30",
              opening_balance: 105_292_000,
              closing_balance: 300_000_000,
              total_debit: 53_553_250,
              total_credit: 248_261_250,
              tx_count: 1,
              unmapped_count: unmappedFixed ? 0 : 1,
              filename: "tcb_2026_mock.xlsx",
              source: "drive",
              drive_path: "Sao Kê Ngân hàng/2026/tcb_2026_mock.xlsx",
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
              is_supplier: false,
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
              account_number: "79713",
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

    return route.fulfill({ json: {} });
  });

  return () => txPatchedBody;
}

test("renders PartnerDebt reconciliation flow, alerts, bank mapping, without overflow", async ({ page }) => {
  const getPatchedBody = await mockPartnerDebt(page);
  await page.goto("/cong-no-doi-tac");

  await expect(page.getByRole("heading", { name: /Theo dõi & Đối chiếu Công nợ Đối tác/i })).toBeVisible();
  await expect(page.getByText(/15\.000\.000/).first()).toBeVisible();
  await expect(page.getByText(/73\.450\.770/).first()).toBeVisible();
  await expect(page.getByText(TTP_NAME).first()).toBeVisible();

  // Check zero horizontal overflow on initial summary view
  const ovSummary = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2);
  expect(ovSummary).toBe(true);

  // Open TTP ledger drawer
  await page.getByRole("button", { name: /Mở sổ chi tiết|Sổ chi tiết/i }).first().click();
  await expect(page.getByText(/168\.416\.000/).first()).toBeVisible();
  await expect(page.getByText(/-73\.450\.770/).first()).toBeVisible();

  // Switch to Invoice & Alerts tab inside drawer
  await page.getByRole("tab", { name: /Đối chiếu HĐ & Cảnh báo/i }).click();
  await expect(page.getByText(/gõ nhầm đảo số/i).first()).toBeVisible();
  await expect(page.getByText(/36\.000/).first()).toBeVisible();

  // Close drawer via Escape
  await page.keyboard.press("Escape");

  // Switch to Bank Statements tab and map an unmapped transaction
  await page.getByRole("tab", { name: /Sao kê & Giao dịch NH/i }).click();
  await expect(page.getByText(/Mạch số dư sao kê liên tục không đứt đoạn/i)).toBeVisible();
  await expect(page.getByText("tcb_2026_mock.xlsx").first()).toBeVisible();

  await page.getByRole("button", { name: /Gán MST|Gán \/ Phân loại/i }).first().click();
  await page.getByLabel("Chọn đối tác theo MST").selectOption(TTP_MST);
  await page.getByRole("button", { name: /Lưu phân loại/i }).click();

  await expect.poll(() => getPatchedBody()?.partner_mst).toBe(TTP_MST);
  expect(getPatchedBody()?.remember_account).toBe(true);

  const ovBank = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2);
  expect(ovBank).toBe(true);
});
