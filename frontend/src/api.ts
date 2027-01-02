// Client goi backend. Cookie phien duoc gui tu dong (credentials: include).

export interface CertInfo {
  id: string;
  subject: string;
  issuer: string;
  serial: string;
  valid_from: string;
  valid_to: string;
}

export interface ServiceApiKeyItem {
  id: number;
  name: string;
  key_prefix: string;
  scopes: string[];
  allowed_folder_ids?: number[] | null;
  is_active: boolean;
  created_by: string;
  created_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
}

export interface TelegramStatus {
  enabled: boolean;
  bot_username: string;
  connected: boolean;
  username: string;
  display_name: string;
  connected_at: string | null;
}

export interface TtsStatus {
  ok: boolean;
  tts_enabled: boolean;
  ble_speaker_enabled: boolean;
  telegram_tts_speaker_enabled: boolean;
  telegram_tts_filter_enabled: boolean;
  telegram_tts_regex: string;
  telegram_tts_alarm_sound: string;
  default_provider: string;
  default_voice: string;
  default_speed: number;
  providers: Array<{ id: string; label: string }>;
  voices: {
    kokoro: Array<{ id: string; label: string }>;
    google: Array<{ id: string; label: string }>;
    microsoft: Array<{ id: string; label: string }>;
  };
  ble_speaker_base_url: string;
  speaker_status: {
    ok: boolean;
    error?: string;
    speaker?: {
      mac: string;
      name: string;
      alias: string;
      connected: boolean;
      battery: number | null;
      volume: number | null;
      mute: boolean;
      sink_name: string;
    };
    playback?: {
      is_playing: boolean;
    };
    available_sounds?: string[];
  };
}

export interface TaxFinding {
  level: "do" | "vang";
  title: string;
  detail: string;
  cells: string[];
}
export interface TaxPolicy {
  date: string;
  reduction_active: boolean;
  standard_eligible_rate: number;
  reduction_from: string;
  reduction_to: string;
  software_category: "KCT";
  notes: string[];
  legal_basis: string[];
}
export interface TaxReviewSummary {
  ban_ra_dt: number;
  ban_ra_thue: number;
  mua_vao_dt: number;
  mua_vao_thue: number;
  khau_tru_ky_truoc: number;
  ct_36: number | null;
  ct_40: number | null;
  ct_41: number | null;
  ct_43: number | null;
  so_hd_ban: number;
  so_hd_mua: number;
  do: number;
  vang: number;
}
export interface TaxReviewItem {
  id: number;
  ky: string;
  ten_file: string;
  note: string;
  n_do: number;
  n_vang: number;
  summary: TaxReviewSummary;
  uploaded_by: string;
  uploaded_at: string;
}
export interface TaxDefenseSummaryItem {
  year: string;
  sale_invoices_count: number;
  sale_invoices_gross: number;
  revenue_pretax: number;
  revenue_vat: number;
  revenue_payment: number;
  purchase_invoices_count: number;
  cost_pretax: number;
  cost_vat_input: number;
  cost_total: number;
  cost_to_revenue_pct: number;
  vat_input_to_output_pct: number;
  net_vat_payable: number;
  vat_payable_to_rev_pct: number;
  has_purchase_records: boolean;
  benchmark_norm_cost_pct?: number | null;
}

export interface TaxDefenseOverview {
  years: string[];
  summary_matrix: TaxDefenseSummaryItem[];
  revenue_details: Record<string, {
    year: string;
    invoice_count_gross: number;
    invoice_count_net: number;
    total_pretax: number;
    total_vat: number;
    total_payment: number;
    gross_payment: number;
    adjusted_cancelled_count: number;
    quarters: Record<string, { pretax: number; vat: number; payment: number; count: number }>;
    tiers: Record<string, { count: number; amount: number }>;
    tax_rates: Record<string, { pretax: number; vat: number; count: number }>;
    customers: Record<string, { mst: string; name: string; amount: number; count: number }>;
  }>;
  cost_details: Record<string, {
    year: string;
    purchase_count: number;
    pretax_cost: number;
    vat_input: number;
    total_payment: number;
    by_category: Record<string, { pretax: number; vat: number; count: number }>;
    suppliers: Record<string, { mst: string; name: string; pretax: number; vat: number; total: number; count: number }>;
    high_value_invoices: Array<{
      so_hd: number;
      ky_hieu: string;
      ngay: string;
      ten_ban: string;
      mst_ban: string;
      tong_truoc_thue: number;
      tong_thue: number;
      tong_tien: number;
      yeu_cau_unc: boolean;
    }>;
  }>;
  generated_at: string;
}

export interface TaxDefenseDossier {
  title: string;
  company_name: string;
  tax_code: string;
  director: string;
  years: string[];
  markdown_content: string;
  generated_at: string;
}

export interface TaxDefensePartnerItem {
  mst: string;
  name: string;
  db_name: string;
  role: string;
  years: string[];
  invoice_count: number;
  total_amount: number;
  total_buyer_amount: number;
  total_supplier_amount: number;
  address: string;
  status_code: string;
  status_desc: string;
  risk_level: "low" | "medium" | "high" | "unknown";
  is_abandoned: boolean;
  is_active: boolean;
  is_suspended: boolean;
  is_closed: boolean;
  defense_note: string;
}

export interface TaxDefensePartnerStatusReport {
  total_checked: number;
  active_count: number;
  abandoned_count: number;
  suspended_count: number;
  closed_count: number;
  high_risk_amount: number;
  referers: Record<string, { name: string; url: string; desc: string; authority: string }>;
  partners: TaxDefensePartnerItem[];
  generated_at: string;
}

export interface TaxDefenseInvestigationReport {
  title: string;
  legal_basis: string[];
  official_referers: Record<string, { name: string; url: string; desc: string; authority: string }>;
  input_risks: {
    total_invoices: number;
    total_pretax: number;
    total_vat: number;
    total_payment: number;
    suspect_suppliers_count: number;
    invoices: Array<{
      id: number;
      so_hd: number;
      ky_hieu: string;
      ngay: string;
      mst_ban: string;
      ten_ban: string;
      tong_truoc_thue: number;
      tong_thue: number;
      tong_tien: number;
      loai: string;
      requires_bank_transfer: boolean;
      investigation_reference: string;
      current_status: string;
      action_advice: string;
    }>;
    guidance: string;
  };
  output_risks: {
    total_invoices: number;
    total_pretax: number;
    total_vat: number;
    total_payment: number;
    invoices: Array<{
      id: number;
      so_hd: string;
      ky_hieu: string;
      ngay: string;
      mst_mua: string;
      ten_mua: string;
      tong_truoc_thue: number;
      tong_thue: number;
      tong_tien: number;
      status: string;
      is_in_524_list: boolean;
      current_status: string;
      safety_assessment: string;
    }>;
    guidance: string;
  };
  generated_at: string;
}

export interface TqcCertificate {
  certificate_no: string;
  issue_date: string;
  expiry_date: string;
  applicant_name: string;
  product_name: string;
  model: string;
  manufacturer: string;
  factory_name: string;
  factory_address: string;
  technical_regulations: string[];
  certification_method: string;
  serial_form_no: string;
  source_status: string;
  derived_status: "active" | "expired" | "cancelled" | "unknown";
  provenance: {
    verification_status: string;
    source_url: string;
    checked_at: string | null;
    cache_age_seconds?: number;
  };
}

export interface TqcSearchResponse {
  items: TqcCertificate[];
  total: number;
  page: number;
  page_size: number;
  search_scope: "local_index";
  index_last_updated_at: string | null;
  warning?: string;
  verification_status?: string;
}

export interface TqcImportResult {
  requested: number;
  processed: number;
  verified: number;
  cached: number;
  not_found: number;
  errors: Array<{ index: number; code: string; message: string }>;
  items: Array<Record<string, any>>;
}

export interface TqcImportJob {
  job_id: number;
  status: "running" | "success" | "failed";
  phase: string;
  progress: number;
  requested: number;
  result: TqcImportResult | null;
  error: string;
  started_at: string;
  finished_at: string | null;
}

export interface BkhcnRiskItem {
  id: number;
  annex: number;
  risk_level: "CAO" | "TRUNG_BINH" | string;
  risk_label: string;
  group: string;
  stt: string;
  product_name: string;
  qcvn: string;
  hs_codes: string[];
  hs_raw: string;
  description: string;
  management_requirement: string;
  page: number;
}

export interface BkhcnRiskStatistics {
  total_items: number;
  high_risk_count: number;
  medium_risk_count: number;
  unique_hs_count: number;
  groups_count: number;
  groups: string[];
  legal_basis: {
    circular_no: string;
    issued_by: string;
    title: string;
    under_laws: string[];
    annex_i: string;
    annex_ii: string;
  };
}

export interface BkhcnRiskClassifyResult {
  status: "matched_exact" | "matched_prefix" | "matched_text" | "low_risk" | string;
  risk_level: "CAO" | "TRUNG_BINH" | "THAP" | string;
  risk_label: string;
  annex: number;
  matched_item: BkhcnRiskItem | null;
  all_matches: BkhcnRiskItem[];
  guidance: string;
}

export interface BkhcnRiskCatalogResponse {
  total: number;
  page: number;
  limit: number;
  total_pages: number;
  items: BkhcnRiskItem[];
}
export interface TaxGrid {
  name: string;
  rows: string[][];
  ncols: number;
  merges: number[][]; // [r1,c1,r2,c2] 0-indexed
}

export interface Rect {
  page: number;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface Customer {
  id: number;
  name: string;
  tax_code: string;
  contact: string;
  address: string;
  email: string;
  logo_url: string;
  note: string;
  created_at: string;
  document_count: number;
  account_usernames: string[];
  aliases: string[];
}

export interface ContractDraft {
  id: number;
  customer_id: number;
  customer_name: string;
  title: string;
  version: number;
  status: "draft" | "finalized";
  document_id: number | null;
  finalized_at: string | null;
  payload: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface DocRecord {
  id: number;
  doc_id: string;
  filename: string;
  signer_name: string;
  signed: boolean;
  note: string;
  customer_id: number | null;
  customer_name: string | null;
  created_at: string;
  download_url: string;
  view_url?: string;
  nas_synced: boolean;
  doc_type: string;
  signed_upload_name: string;
  order_id: number | null;
  order_code: string;
  lio_session_id?: string;
  lio_status?: string;
  lio_placement_method?: string;
  lio_reason?: string;
  lio_signed_at?: string;
  lio_expires_at?: string;
  lio_countersigned_status?: string;
  lio_countersigned_at?: string;
  lio_countersigned_file_id?: string;
  lio_countersigned_error?: string;
  lio_countersigned_signatures?: Array<{
    signer: string;
    serial: string;
    signed_at: string;
    valid: boolean;
  }>;
}

export interface CustomerInvoice {
  id: number;
  invoice_number: string;
  invoice_series: string;
  invoice_date: string;
  buyer_tax_code: string;
  buyer_name: string;
  total_payment: number;
  status: string;
  adjustment_type: string;
  customer_id: number | null;
  customer_name: string | null;
  match_source: string;
  pdf_ready: boolean;
  xml_ready: boolean;
  sync_error: string;
  synced_at: string;
}

export interface OrderRec {
  id: number;
  code: string;
  name: string;
  customer_id: number | null;
  customer_name: string | null;
  note: string;
  created_at: string;
  document_count: number;
}

export const DOC_TYPES: Record<string, string> = {
  "": "Chưa phân loại",
  xuat_xuong: "Giấy chứng nhận xuất xưởng",
  bbbg: "Biên bản bàn giao",
  bbnt: "Biên bản nghiệm thu",
  hop_dong: "Hợp đồng",
  bao_gia: "Báo giá",
  de_nghi_tt: "Đề nghị thanh toán",
  hoa_don: "Hóa đơn",
  khac: "Khác",
};

export interface SignatureReport {
  field_name: string;
  signer_name: string;
  signing_time: string | null;
  certificate_issuer: string;
  certificate_valid_from: string | null;
  certificate_valid_to: string | null;
  intact: boolean;
  valid: boolean;
  trusted: boolean;
  revocation_ok: boolean | null;
  has_timestamp: boolean;
  ltv: string | null;
  coverage: string;
  summary: string;
  problems: string[];
}

function _detailToMessage(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // Loi validate 422 cua FastAPI: [{loc, msg, type}, ...]
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : JSON.stringify(d)))
      .join("; ");
  }
  if (detail && typeof detail === "object") {
    const d = detail as { message?: string; violations?: { ma_hang?: string; ten?: string; ngay?: string; thieu?: number }[] };
    if (d.message) {
      const vs = Array.isArray(d.violations)
        ? d.violations
            .map((v) => `${v.ma_hang || v.ten || "?"} tại ${v.ngay ?? "?"} (thiếu ${v.thieu ?? "?"})`)
            .join("; ")
        : "";
      return vs ? `${d.message} — ${vs}` : d.message;
    }
    return JSON.stringify(d);
  }
  return null;
}

export interface NegStockViolation {
  item_id?: number;
  ma_hang?: string;
  ten?: string;
  warehouse_id?: number;
  ngay?: string;
  thieu?: number;
}

export interface PayrollEmployee {
  id: number; code: string; name: string; position: string;
  base_salary: number; insurance_salary: number; meal_allowance: number;
  phone_allowance: number; fuel_allowance: number; responsibility_allowance: number;
  dependents: number; active: boolean;
}

export interface PayrollLine {
  id: number; employee_id: number; employee: PayrollEmployee;
  standard_days: number; actual_days: number; overtime_pay: number; bonus: number;
  other_taxable: number; unpaid_deduction: number;
  computed: Record<string, number>; overrides: Record<string, number>; override_reason: string;
}

export interface PayrollPeriod {
  id: number; month: string; version: number; status: "draft" | "reviewed" | "locked";
  findings: { level: "do" | "vang"; message: string; employee_code?: string }[];
  lines: PayrollLine[];
}

export interface PayrollImportItem {
  id: number; month: string; filename: string; imported_at: string;
  findings: { level: "do" | "vang"; code: string; message: string; cells?: string[] }[];
}

export interface PayrollImportDetail extends PayrollImportItem {
  snapshot: { sheet: string; month: string; grid: string[][]; ncols: number };
}

export interface PayrollWorkbookChange {
  row: number; meal_allowance?: number; attendance_bonus?: number;
  overtime_weekday_hours?: number; overtime_weekend_hours?: number; reason: string;
}

export interface PayrollWorkbookDraft {
  id: number; import_id: number; status: "draft" | "reviewed" | "uploaded";
  changes: PayrollWorkbookChange[]; findings: PayrollImportItem["findings"];
  drive_filename: string; updated_at: string;
}

export interface PayrollNetTargetPlan {
  feasible: boolean; current_net: number; target_net: number; proposed_net: number; shortfall: number;
  current_pit: number; proposed_pit: number;
  current_employee_insurance: number; proposed_employee_insurance: number;
  proposed: { meal_allowance: number; overtime_weekday_hours: number;
    overtime_weekend_hours: number; attendance_bonus: number | null; performance_bonus: number };
  cashflows: { key: string; label: string; current: number; proposed: number; delta: number }[];
  dependencies: string[]; warnings: string[];
}

export interface PayrollPayment {
  id: number; employee_id: number; month: string; amount: number;
  status: "prepared" | "completed" | "cancelled"; paid_at: string;
  bank_name: string; transaction_ref: string; note: string;
  evidence_name: string; evidence_missing: boolean; cancel_reason: string;
}

export interface PayrollHrMonth {
  month: string; statement_id: number; source_import_id: number;
  gross_income: number; employee_insurance: number; employer_insurance: number; pit_withheld: number;
  net_payable: number; paid: number; outstanding: number;
  reconciliation_status: "pending_revision" | "missing_evidence" | "paid" | "partial" | "unpaid";
  payments: PayrollPayment[];
}

export interface PayrollHrEmployee {
  employee_id: number; code: string; name: string; position: string;
  net_payable: number; paid: number; outstanding: number; gross_income: number;
  tax: { withheld: number; annual_pit: number; annual_taxable_income: number;
    balance: number; self_deduction: number; dependent_deduction: number;
    education_deduction: number; basis: string };
  months: PayrollHrMonth[];
}

export interface PayrollHrSummary {
  year: number; employees: PayrollHrEmployee[];
  totals: { net_payable: number; paid: number; outstanding: number;
    pit_withheld: number; annual_pit: number };
}

export interface PayrollBonusScenario {
  key: string; label: string; gross_bonus: number; additional_pit: number;
  net_bonus: number; effective_tax_rate: number;
}

export interface PayrollForecast {
  year: number; actual_through: string; growth_rate: number;
  future_months: { month: string; gross_income: number; net_payable: number; pit_estimate: number }[];
  baseline: { gross_income: number; net_payable: number; annual_pit: number; pit_withheld: number };
  recommended: PayrollBonusScenario;
  scenarios: PayrollBonusScenario[];
  employees: { employee_id: number; name: string; reference_monthly_gross: number;
    next_band_headroom: number; recommended_bonus: number; additional_pit: number; net_bonus: number }[];
  assumptions: string[];
}

export interface TrainingEvidence {
  title: string;
  url: string;
  quote?: string;
  timestamp?: string;
}

/** Output intent sent with Training requests; the server may use this to pick a playbook. */
export type TrainingMode = "technical" | "sales";

export interface TrainingAnswer {
  answer: string;
  sourceBasis?: string;
  generalGuidance?: string;
  warnings?: string[];
  followUps?: string[];
  videoEvidence?: TrainingEvidence[];
  documentationEvidence?: TrainingEvidence[];
}

export interface TrainingSearchResult {
  sourceType: "video" | "help" | "website";
  sourceId: string;
  sourceTitle: string;
  videoTitle?: string;
  timestamp?: string;
  text: string;
  citationUrl: string;
  score: number;
}

export interface TrainingPublicLead {
  id: number;
  phone: string;
  phoneLast4: string;
  locale: string;
  status: string;
  note: string;
  createdAt: string;
  lastSeenAt: string;
  questionCount: number;
  lastQuestion: string;
}

export interface TrainingPublicQuery {
  jobId: string;
  question: string;
  status: string;
  stage: string;
  // Older jobs stored the full Hermes response as { answer: TrainingAnswer }.
  answer: TrainingAnswer | { answer: TrainingAnswer };
  createdAt: string;
  completedAt: string | null;
  durationMs: number;
}

// Loi am kho: mang theo danh sach vi pham de UI mo modal nhap ly do (duyet am kho).
// --- Bidding / Procurement Interfaces (Mua Sắm Công) ---
export interface BiddingTenderSummary {
  tbmt_code: string;
  tender_name: string;
  procuring_entity: string;
  investor?: string;
  field: string;
  bid_price: number;
  bid_deadline?: string | null;
  bid_opening_date?: string | null;
  province: string;
  bidding_method?: string;
  source_url?: string;
  is_bookmarked?: boolean;
  bookmark_id?: number | null;
  bookmark_status?: "watching" | "preparing" | "submitted" | "won" | "lost" | null;
  is_closed?: boolean;
}

export interface BiddingTenderDetail extends BiddingTenderSummary {
  bid_validity_period_days?: number | null;
  execution_period_days?: number | null;
  decision_number?: string;
  description?: string;
  ai_summary?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface BiddingSearchResult {
  items: BiddingTenderSummary[];
  total: number;
  page: number;
  page_size?: number;
  per_page?: number;
  total_pages: number;
  is_mock?: boolean;
}

export interface BiddingBookmarkItem {
  id: number;
  tbmt_code: string;
  tender_name: string;
  procuring_entity: string;
  investor: string;
  field: string;
  bid_price: number;
  bid_deadline: string | null;
  bid_opening_date?: string | null;
  province: string;
  bidding_method?: string;
  source_url: string;
  status: "watching" | "preparing" | "submitted" | "won" | "lost";
  note: string;
  ai_summary: string;
  created_by?: number | null;
  created_at: string;
  updated_at: string;
}

export interface BiddingBookmarkListOut {
  items: BiddingBookmarkItem[];
  total: number;
}

export interface BiddingBookmarkCreate {
  tbmt_code: string;
  tender_name: string;
  procuring_entity?: string;
  investor?: string;
  field?: string;
  bid_price?: number;
  bid_deadline?: string | null;
  bid_opening_date?: string | null;
  province?: string;
  bidding_method?: string;
  source_url?: string;
  status?: "watching" | "preparing" | "submitted" | "won" | "lost";
  note?: string;
  ai_summary?: string;
}

export interface BiddingBookmarkUpdate {
  status?: "watching" | "preparing" | "submitted" | "won" | "lost";
  note?: string;
  ai_summary?: string;
  tender_name?: string;
  bid_price?: number;
  bid_deadline?: string | null;
}

export interface BiddingWatchlistItem {
  id: number;
  name: string;
  keyword: string;
  province: string;
  field: string;
  min_price: number | null;
  max_price: number | null;
  method?: string;
  notify_telegram: boolean;
  is_active: boolean;
  last_checked_at: string | null;
  created_by?: number | null;
  created_at: string;
  updated_at: string;
}

export interface BiddingWatchlistListOut {
  items: BiddingWatchlistItem[];
  total: number;
}

export interface BiddingWatchlistCreate {
  name: string;
  keyword?: string;
  province?: string;
  field?: string;
  min_price?: number | null;
  max_price?: number | null;
  method?: string;
  notify_telegram?: boolean;
  is_active?: boolean;
}

export interface BiddingWatchlistUpdate {
  name?: string;
  keyword?: string;
  province?: string;
  field?: string;
  min_price?: number | null;
  max_price?: number | null;
  method?: string;
  notify_telegram?: boolean;
  is_active?: boolean;
}

export interface BiddingAIAnalysisData {
  executive_summary?: string;
  summary?: string;
  scope_of_work?: string[];
  capacity_requirements?: string[] | string;
  revenue_requirements?: string;
  financial_requirements?: {
    min_annual_revenue?: number;
    financial_resources?: number;
    bid_security_amount?: number;
    summary?: string;
  } | string;
  key_personnel_requirements?: string[];
  equipment_requirements?: string[];
  critical_timeline?: {
    bid_closing_at?: string;
    clarification_deadline?: string;
    execution_period_days?: number;
    timeline_notes?: string;
  } | string;
  inut_fit_analysis?: {
    score: number;
    match_level?: string;
    strengths: string[];
    challenges?: string[];
    risks?: string[];
    recommendation: string;
    strategic_action_plan?: string;
  };
  inut_compatibility_score?: number;
  strengths?: string[];
  risks?: string[];
  recommendations?: string;
}

export interface BiddingAIAnalysisResult {
  tbmt_code: string;
  analysis: BiddingAIAnalysisData;
  saved_to_bookmark?: boolean;
}

export interface BiddingScanResult {
  ok?: boolean;
  watchlists_scanned?: number;
  new_tenders_found?: number;
  matched_count?: number;
  alerts_sent?: number;
  new_alerts_sent?: number;
  alerts_failed?: number;
  details?: any[];
  count_new?: number;
  new_matches_count?: number;
  message?: string;
}

export interface BiddingWonPackage {
  tbmt_code: string;
  tender_name: string;
  procuring_entity: string;
  bid_price: number;
  won_price: number;
  discount_percent: number;
  award_date: string;
  decision_number: string;
  status: string;
}

export interface BiddingDossierItemReviewItem {
  id: number;
  item_no: number;
  system_id: string;
  item_name: string;
  proposed_model: string;
  manufacturer: string;
  origin: string;
  unit: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  compliance_status: "compliant" | "clarification_needed" | "non_compliant";
  proof_documents: string;
  notes: string;
  inut_role: string;
}

export interface BiddingDossierFileReviewItem {
  id: number;
  file_code: string;
  file_name: string;
  file_title: string;
  doc_type: string;
  compliance_status: "pass" | "warning" | "fail";
  score: number;
  findings: string;
  critical_risks: string;
  remediation: string;
}

export interface BiddingDossierReviewItem {
  id: number;
  tbmt_code: string;
  package_name: string;
  procuring_entity: string;
  contractor_name: string;
  contractor_tax_code: string;
  drive_folder_url: string;
  drive_folder_id: string;
  total_bid_price: number;
  estimated_package_price: number;
  discount_amount: number;
  discount_rate_pct: number;
  overall_score: number;
  compliance_status: "qualified" | "needs_revision" | "high_risk";
  executive_summary: string;
  recommendations: string[];
  created_at: string;
}

export interface BiddingDossierReviewDetail extends BiddingDossierReviewItem {
  files: BiddingDossierFileReviewItem[];
  items: BiddingDossierItemReviewItem[];
}

export interface BiddingContractorItem {
  customer_id?: number | null;
  tax_code: string;
  name: string;
  short_name?: string;
  address?: string;
  email?: string;
  bidding_status: string;
  bidding_status_label: string;
  total_bids: number;
  total_won: number;
  total_lost: number;
  total_evaluating: number;
  win_rate_percent: number;
  total_won_value_vnd: number;
  total_won_value_formatted: string;
  average_discount_percent: number;
  top_procuring_entities: string[];
  highlight_won_packages: BiddingWonPackage[];
  ai_insight?: string;
}

export interface BiddingCrmScanResult {
  total_crm_customers: number;
  total_won_contractors: number;
  total_won_value_vnd: number;
  total_won_value_formatted: string;
  items: BiddingContractorItem[];
}

export class NegStockError extends Error {
  violations: NegStockViolation[];
  constructor(message: string, violations: NegStockViolation[]) {
    super(message);
    this.name = "NegStockError";
    this.violations = violations;
  }
}

export class DriveApiError extends Error {
  status: number;
  remainingAttempts?: number;
  retryAfterSeconds?: number;
  constructor(
    message: string,
    status: number,
    extra?: { remainingAttempts?: number; retryAfterSeconds?: number },
  ) {
    super(message);
    this.name = "DriveApiError";
    this.status = status;
    this.remainingAttempts = extra?.remainingAttempts;
    this.retryAfterSeconds = extra?.retryAfterSeconds;
  }
}

async function reqDrive<T>(url: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(url, { credentials: "include", ...options });
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    let remainingAttempts: number | undefined;
    let retryAfterSeconds: number | undefined;
    try {
      const j = (await res.json()) as {
        detail?: unknown;
        remaining_attempts?: number;
        retry_after_seconds?: number;
      };
      if (typeof j.remaining_attempts === "number") remainingAttempts = j.remaining_attempts;
      if (typeof j.retry_after_seconds === "number") retryAfterSeconds = j.retry_after_seconds;
      if (j.detail && typeof j.detail === "object") {
        const d = j.detail as {
          message?: string;
          detail?: string;
          remaining_attempts?: number;
          retry_after_seconds?: number;
        };
        if (typeof d.remaining_attempts === "number") remainingAttempts = d.remaining_attempts;
        if (typeof d.retry_after_seconds === "number") retryAfterSeconds = d.retry_after_seconds;
        msg = d.message || d.detail || _detailToMessage(j.detail) || msg;
      } else {
        msg = _detailToMessage(j.detail) ?? msg;
      }
    } catch {
      /* ignore */
    }
    throw new DriveApiError(msg, res.status, { remainingAttempts, retryAfterSeconds });
  }
  return res.json() as Promise<T>;
}

async function req<T>(url: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(url, { credentials: "include", ...options });
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    let detail: unknown = null;
    try {
      const j = await res.json();
      detail = j.detail;
      msg = _detailToMessage(detail) ?? msg;
    } catch {
      /* ignore */
    }
    // Loi am kho tra ve object {message, violations} -> nem NegStockError rieng
    if (detail && typeof detail === "object" && Array.isArray((detail as { violations?: unknown }).violations)) {
      throw new NegStockError(msg, (detail as { violations: NegStockViolation[] }).violations);
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}
export interface IpTrademarkFeeItem {
  code: string;
  name: string;
  amount: number;
  note: string;
}

export interface IpTrademarkValidity {
  filing_date: string;
  grant_date: string;
  expiry_date: string;
  renewal_window_start: string;
  grace_period_end: string;
  days_remaining: number;
  time_remaining_formatted: string;
  phase: "active" | "in_renewal_window" | "in_grace_period" | "expired" | "unknown";
  phase_label: string;
  is_renewable_now: boolean;
}

export interface IpTrademarkFeeBreakdown {
  num_classes: number;
  classes: string[];
  is_late: boolean;
  late_months: number;
  items: IpTrademarkFeeItem[];
  total_amount: number;
  total_formatted: string;
}

export interface IpTrademark {
  id: number;
  application_number: string;
  application_id: string;
  registration_number: string;
  mark_name: string;
  owner_name: string;
  owner_address: string;
  filing_date: string;
  publication_date: string;
  grant_date: string;
  expiry_date: string;
  nice_classes: string;
  goods_services: string;
  status: string;
  colors: string;
  mark_type: string;
  remote_logo_url: string;
  logo_doc_id: string | null;
  logo_suffix: string;
  renewal_window_start: string;
  created_at: string | null;
  updated_at: string | null;
  validity: IpTrademarkValidity;
  fee_breakdown: IpTrademarkFeeBreakdown;
}

export interface TrademarkLookupResult {
  application_number: string;
  application_id: string;
  mark_name: string;
  registration_number: string;
  filing_date: string;
  publication_date: string;
  grant_date: string;
  owner_name: string;
  nice_classes: string;
  status: string;
  thumbnail_url: string;
  detail_url: string;
  validity?: IpTrademarkValidity;
  fee_breakdown?: IpTrademarkFeeBreakdown;
}

// --- Web Ads Analytics & Lead Capture (/api/web-ads/*) ---
export type WebLeadStatus = "new" | "contacted" | "quoted" | "won" | "lost";

export interface WebAdsTotals {
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  sku_selects: number;
  coupon_applies: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
  visit_to_price_rate: number;
  price_to_lead_rate: number;
  visit_to_lead_rate: number;
  bot_pageviews_filtered?: number;
  bot_events_filtered?: number;
  bot_pageviews_detected?: number;
  bot_events_detected?: number;
}

export interface WebAdsChannelRow {
  channel: string;
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
  conversion_rate: number;
}

export interface WebAdsSectionRow {
  section: string;
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
  visit_to_price_rate: number;
  visit_to_lead_rate: number;
}

export interface WebAdsCampaignRow {
  utm_campaign: string;
  utm_source: string;
  utm_medium: string;
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
  conversion_rate: number;
}

export interface WebAdsPageRow {
  page_path: string;
  product_key: string;
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
  visit_to_price_rate: number;
  visit_to_lead_rate: number;
}

export interface WebAdsSkuRow {
  sku: string;
  sku_name: string;
  product_key: string;
  sku_selects: number;
  leads: number;
  total_quantity: number;
  estimated_revenue_vnd: number;
}

export interface WebAdsDailyRow {
  date: string;
  pageviews: number;
  unique_visitors: number;
  price_views: number;
  call_clicks: number;
  zalo_clicks: number;
  leads: number;
}

export interface WebAdsOverview {
  days: number;
  exclude_bots?: boolean;
  totals: WebAdsTotals;
  by_channel?: WebAdsChannelRow[];
  by_section?: WebAdsSectionRow[];
  by_campaign: WebAdsCampaignRow[];
  by_page: WebAdsPageRow[];
  by_sku: WebAdsSkuRow[];
  daily: WebAdsDailyRow[];
  filters: {
    product_keys: string[];
    utm_campaigns: string[];
  };
}

export interface WebAdsLead {
  id: number;
  visitor_id: string;
  name: string;
  phone: string;
  phone_masked: string;
  phone_last4: string;
  email: string;
  company: string;
  product_key: string;
  product_name: string;
  sku: string;
  quantity: number;
  coupon_code: string;
  discount_percent: number;
  quoted_price_vnd: number | null;
  device_info: string;
  need: string;
  message: string;
  page_path: string;
  locale: string;
  utm_source: string;
  utm_medium: string;
  utm_campaign: string;
  utm_content: string;
  utm_term: string;
  gclid: string;
  fbclid: string;
  referrer: string;
  visit_count: number;
  price_view_count: number;
  training_session_id: number | null;
  training_query_count: number;
  customer_id: number | null;
  customer_name: string | null;
  quote_document_id: number | null;
  status: WebLeadStatus;
  note: string;
  created_at: string;
  updated_at: string;
}

export interface WebAdsEventItem {
  id: number;
  event_type: string;
  page_path: string;
  product_key: string;
  sku: string;
  coupon: string;
  utm_source: string;
  utm_medium: string;
  utm_campaign: string;
  referrer: string;
  locale: string;
  meta: Record<string, unknown> | null;
  created_at: string;
}

export interface WebAdsTrainingQueryItem {
  id: number;
  job_id: string;
  question: string;
  answer_text: string;
  status: string;
  created_at: string;
  completed_at: string | null;
}

export interface WebAdsLeadDetail extends WebAdsLead {
  client_ip: string;
  user_agent: string;
  events: WebAdsEventItem[];
  training_queries: WebAdsTrainingQueryItem[];
}

export interface WebAdsLeadsResponse {
  total: number;
  limit: number;
  offset: number;
  items: WebAdsLead[];
}

export interface WebAdsLeadPatch {
  status?: WebLeadStatus;
  note?: string;
  sku?: string;
  quantity?: number;
  quoted_price_vnd?: number | null;
  customer_id?: number | null;
  quote_document_id?: number | null;
}

export interface WebAdsCreateCustomerResult {
  ok: boolean;
  customer_id: number;
  created: boolean;
  customer: {
    id: number;
    name: string;
    tax_code: string;
    contact: string;
    address: string;
    email: string;
    note: string;
  };
}

export interface WebAdsDraftQuoteItem {
  ten: string;
  dvt: string;
  so_luong: number;
  don_gia: number;
  thue_suat: number;
}

export interface WebAdsDraftQuote {
  lead_id: number;
  customer_id: number | null;
  customer_name: string;
  customer_contact: string;
  customer_phone: string;
  customer_email: string;
  customer_address: string;
  customer_tax_code: string;
  sku: string;
  contact_for_price?: boolean;
  coupon_code: string;
  discount_percent: number;
  volume_discount_percent: number;
  vat_rate?: number;
  unit_price_incl_vat_vnd?: number;
  items: WebAdsDraftQuoteItem[];
  subtotal_vnd: number;
  vat_vnd: number;
  total_vnd: number;
  note: string;
}

export interface WebAdsDailyDigestSummary {
  days: number;
  totals: WebAdsTotals;
  top_channels?: WebAdsChannelRow[];
  top_sections?: WebAdsSectionRow[];
  top_campaigns: WebAdsCampaignRow[];
  top_skus: WebAdsSkuRow[];
  message: string;
}

export interface WebAdsDailyDigestResult {
  ok: boolean;
  sent: boolean;
  delivered_count: number;
  summary: WebAdsDailyDigestSummary;
}


export const api = {
  bidding: {
    async search(params: {
      keyword?: string;
      province?: string;
      field?: string;
      min_price?: number | null;
      max_price?: number | null;
      method?: string;
      status?: string;
      page?: number;
      page_size?: number;
      per_page?: number;
    }) {
      const q = new URLSearchParams();
      if (params.keyword) q.set("keyword", params.keyword);
      if (params.province) q.set("province", params.province);
      if (params.field) q.set("field", params.field);
      if (params.min_price != null && !isNaN(params.min_price)) q.set("min_price", String(params.min_price));
      if (params.max_price != null && !isNaN(params.max_price)) q.set("max_price", String(params.max_price));
      if (params.method) q.set("method", params.method);
      if (params.status) q.set("status", params.status);
      if (params.page) q.set("page", String(params.page));
      const size = params.page_size || params.per_page;
      if (size) q.set("page_size", String(size));
      const qs = q.toString();
      return req<BiddingSearchResult>(`/api/bidding/search${qs ? `?${qs}` : ""}`);
    },

    async getTender(tbmtCode: string) {
      return req<BiddingTenderDetail>(`/api/bidding/tenders/${encodeURIComponent(tbmtCode)}`);
    },

    getHtmlPreviewUrl(tbmtCode: string) {
      return `/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/html-preview`;
    },

    async analyzeAI(tbmtCode: string, customContext?: string) {
      return req<BiddingAIAnalysisResult>(`/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/analyze-ai`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ custom_context: customContext || "" }),
      });
    },

    async listBookmarks(params?: { status?: string; field?: string; search?: string }) {
      const q = new URLSearchParams();
      if (params?.status) q.set("status", params.status);
      if (params?.field) q.set("field", params.field);
      if (params?.search) q.set("search", params.search);
      const qs = q.toString();
      const res = await req<BiddingBookmarkItem[] | BiddingBookmarkListOut | { items: BiddingBookmarkItem[]; total?: number }>(
        `/api/bidding/bookmarks${qs ? `?${qs}` : ""}`
      );
      const list = Array.isArray(res) ? res : (res?.items || []);
      return list as BiddingBookmarkItem[];
    },

    async createBookmark(data: BiddingBookmarkCreate) {
      return req<BiddingBookmarkItem>("/api/bidding/bookmarks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    },

    async updateBookmark(id: number, data: BiddingBookmarkUpdate) {
      return req<BiddingBookmarkItem>(`/api/bidding/bookmarks/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    },

    async deleteBookmark(id: number) {
      return req<{ ok: boolean }>(`/api/bidding/bookmarks/${id}`, {
        method: "DELETE",
      });
    },

    async listWatchlist() {
      const res = await req<BiddingWatchlistItem[] | BiddingWatchlistListOut | { items: BiddingWatchlistItem[]; total?: number }>(
        "/api/bidding/watchlist"
      );
      const list = Array.isArray(res) ? res : (res?.items || []);
      return list as BiddingWatchlistItem[];
    },

    async createWatchlist(data: BiddingWatchlistCreate) {
      return req<BiddingWatchlistItem>("/api/bidding/watchlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    },

    async updateWatchlist(id: number, data: BiddingWatchlistUpdate) {
      return req<BiddingWatchlistItem>(`/api/bidding/watchlist/${id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
    },

    async deleteWatchlist(id: number) {
      return req<{ ok: boolean }>(`/api/bidding/watchlist/${id}`, {
        method: "DELETE",
      });
    },

    async scanWatchlist(id: number) {
      return req<BiddingScanResult>(`/api/bidding/watchlist/${id}/scan`, {
        method: "POST",
      });
    },

    async scanAllWatchlists() {
      return req<BiddingScanResult>("/api/bidding/watchlist/scan-all", {
        method: "POST",
      });
    },

    async scanCrmContractors() {
      return req<BiddingCrmScanResult>("/api/bidding/contractors/crm-scan");
    },

    async searchContractors(query: string) {
      return req<BiddingContractorItem[]>(`/api/bidding/contractors/search?query=${encodeURIComponent(query)}`);
    },

    async getContractorProfile(taxCode: string) {
      return req<BiddingContractorItem>(`/api/bidding/contractors/${encodeURIComponent(taxCode)}`);
    },

    async getWonPackages(query = "", field = "") {
      const q = new URLSearchParams();
      if (query) q.set("query", query);
      if (field) q.set("field", field);
      const qs = q.toString();
      return req<{
        total_packages: number;
        total_won_value_vnd: number;
        total_won_value_formatted: string;
        average_discount_percent: number;
        packages: any[];
      }>(`/api/bidding/won-packages${qs ? `?${qs}` : ""}`);
    },

    async getPlaybook() {
      return req<{
        company_name: string;
        tax_code: string;
        strategic_sweet_spot_discount: string;
        standard_e_hsdt_kits: any[];
        subcontractor_partnership_action_plan: any[];
      }>("/api/bidding/playbook");
    },

    async getAttachments(tbmtCode: string) {
      return req<Array<{
        file_id: string;
        filename: string;
        title: string;
        file_type: string;
        file_size: string;
        badge: string;
        icon: string;
        description: string;
        download_url: string;
      }>>(`/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/attachments`);
    },

    getAttachmentDownloadUrl(tbmtCode: string, fileId: string) {
      return `/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/attachments/${encodeURIComponent(fileId)}/download`;
    },

    getFullDossierZipUrl(tbmtCode: string) {
      return `/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/download-all-zip`;
    },

    async getCompetitors(tbmtCode: string) {
      return req<Array<{
        ranking: number;
        status: string;
        status_label: string;
        contractor_name: string;
        tax_code: string;
        address: string;
        bid_price: number;
        bid_price_formatted: string;
        discount_percent: number;
        tech_score: number;
        eval_result: string;
        files: Array<{
          file_id: string;
          title: string;
          file_type: string;
          size: string;
        }>;
      }>>(`/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/competitors`);
    },

    getCompetitorFileDownloadUrl(tbmtCode: string, taxCode: string, fileId: string) {
      return `/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/competitors/${encodeURIComponent(taxCode)}/files/${encodeURIComponent(fileId)}/download`;
    },

    getAllCompetitorsZipUrl(tbmtCode: string) {
      return `/api/bidding/tenders/${encodeURIComponent(tbmtCode)}/competitors/download-all-zip`;
    },

    async listDossierReviews() {
      return req<BiddingDossierReviewItem[]>("/api/bidding/dossier-reviews");
    },

    async getDossierReview(id: number) {
      return req<BiddingDossierReviewDetail>(`/api/bidding/dossier-reviews/${id}`);
    },

    async importDossierFromDrive(driveUrl: string, customNotes = "") {
      return req<{ ok: boolean; review_id: number; tbmt_code: string; message: string }>("/api/bidding/dossier-reviews/import-drive", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ drive_url: driveUrl, custom_notes: customNotes }),
      });
    },

    getDossierExportMarkdownUrl(id: number) {
      return `/api/bidding/dossier-reviews/${id}/export-markdown`;
    },
  },

  standards: {
    async getStatistics() {
      return req<{
        total_standards: number;
        by_ministry: Record<string, number>;
        by_category: Record<string, number>;
        updated_at: string;
      }>("/api/standards/statistics");
    },

    async search(params: {
      q?: string;
      ministry?: string;
      category?: string;
      procedure_type?: string;
    } = {}) {
      const p = new URLSearchParams();
      if (params.q) p.set("q", params.q);
      if (params.ministry) p.set("ministry", params.ministry);
      if (params.category) p.set("category", params.category);
      if (params.procedure_type) p.set("procedure_type", params.procedure_type);
      const qs = p.toString();
      return req<Array<{
        code: string;
        name: string;
        ministry: string;
        ministry_label: string;
        category: string;
        category_label: string;
        circular: string;
        effective_date: string;
        status: string;
        procedure_type: string;
        procedure_label: string;
        target_equipment: string;
        applicable_hs_codes: string[];
        managing_agency: string;
        certification_method: string;
        testing_labs: string[];
        key_technical_requirements: string[];
        inut_product_match: string;
      }>>(`/api/standards/search${qs ? `?${qs}` : ""}`);
    },

    async getTqcStatus() {
      return req<{
        enabled: boolean;
        base_url: string;
        api_key_configured: boolean;
        rate_limit_per_minute: number;
        cache_ttl_seconds: number;
        search_mode: string;
      }>("/api/standards/tqc/status");
    },

    async searchTqc(params: {
      q?: string;
      model?: string;
      manufacturer?: string;
      applicant?: string;
      certificate_no?: string;
      status?: string;
      valid_on?: string;
      page?: number;
      page_size?: number;
    } = {}) {
      const p = new URLSearchParams();
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined && value !== null && String(value).trim() !== "") p.set(key, String(value));
      });
      const qs = p.toString();
      return req<TqcSearchResponse>(`/api/standards/tqc/search${qs ? `?${qs}` : ""}`);
    },

    async getTqcCertificate(certificateNo: string, refresh = false) {
      const suffix = refresh ? "?refresh=true" : "";
      return req<{ certificate: TqcCertificate }>(`/api/standards/tqc/certificates/${encodeURIComponent(certificateNo)}${suffix}`);
    },

    async importTqc(entries: Array<{ certificate_no?: string; qr_input?: string }>, refresh_existing = false) {
      return req<TqcImportResult>("/api/standards/tqc/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ entries, refresh_existing }),
      });
    },

    async importTqcCsv(file: File, refresh_existing = false) {
      const form = new FormData();
      form.append("file", file);
      return req<{
        job_id: number;
        status: "running";
        requested: number;
      }>(`/api/standards/tqc/import/csv?refresh_existing=${refresh_existing ? "true" : "false"}`, {
        method: "POST",
        body: form,
      });
    },

    async getTqcImportJob(jobId: number) {
      return req<TqcImportJob>(`/api/standards/tqc/import/jobs/${jobId}`);
    },

    async getLatestTqcImportJob() {
      return req<{ job: TqcImportJob | null }>("/api/standards/tqc/import/jobs/latest");
    },

    async retryTqcImportJob(jobId: number) {
      return req<TqcImportJob>(`/api/standards/tqc/import/jobs/${jobId}/retry`, { method: "POST" });
    },

    async lookupHsCode(hsCode: string) {
      return req<{
        hs_code: string;
        hs_description: string;
        applicable_standards: string[];
        customs_inspection_agency: string;
        inspection_type: string;
        required_procedure: string;
        customs_notes: string;
        exemption_cases: string;
      }>(`/api/standards/hs-lookup/${encodeURIComponent(hsCode)}`);
    },

    async getHsMappings() {
      return req<Array<{
        hs_code: string;
        hs_description: string;
        applicable_standards: string[];
        customs_inspection_agency: string;
        inspection_type: string;
        required_procedure: string;
        customs_notes: string;
        exemption_cases: string;
      }>>("/api/standards/hs-mappings");
    },

    async getTestingLabs() {
      return req<Array<{
        id: number;
        name: string;
        code: string;
        ministry: string;
        address: string;
        branch?: string;
        phone: string;
        email: string;
        scope: string[];
        average_testing_time_days: string;
        estimated_cost_vnd: string;
        badge: string;
      }>>("/api/standards/testing-labs");
    },

    async getPlaybooks() {
      return req<Array<{
        id: string;
        title: string;
        subtitle: string;
        category: string;
        badge: string;
        hs_codes: Array<{
          code: string;
          description: string;
          import_tax_mfn: string;
          import_tax_form_e: string;
          vat_rate: string;
          recommended: boolean;
        }>;
        required_standards: Array<{
          code: string;
          name: string;
          procedure: string;
          test_scope: string;
        }>;
        six_step_workflow?: Array<{
          step: number;
          title: string;
          description: string;
        }>;
        cost_estimate: {
          state_fees?: Array<{ name: string; cost: string; agency: string }>;
          lab_testing_fees?: Array<{ scope: string; cost: string; time: string }>;
          total_lab_cost_range?: string;
          forwarder_service_cost_range?: string;
        };
        practical_tips: string[];
      }>>("/api/standards/playbooks");
    },

    async getPlaybookDetail(playbookId: string) {
      return req<any>(`/api/standards/playbooks/${encodeURIComponent(playbookId)}`);
    },

    getStandardPdfUrl(code: string) {
      return `/api/standards/${encodeURIComponent(code)}/pdf`;
    },

    getCrDeclarationPdfUrl(payload: any) {
      return "/api/standards/generate-cr-declaration/pdf";
    },

    getCrDeclarationDocxUrl(payload: any) {
      return "/api/standards/generate-cr-declaration/docx";
    },

    async getGameState() {
      return req<{
        current_level: number;
        current_level_title: string;
        current_exp: number;
        max_exp: number;
        progress_percent: number;
        completed_quests_count: number;
        total_quests: number;
        ai_companion_cheer: string;
        quests: Array<{
          quest_id: number;
          title: string;
          subtitle: string;
          description: string;
          ai_companion_tip: string;
          secret_cheatsheet: string;
          exp_reward: number;
          level_title: string;
          status: "pending" | "in_progress" | "completed";
          completed_at?: string;
          personal_note?: string;
        }>;
      }>("/api/standards/game/state");
    },

    async completeGameQuest(questId: number, note: string = "") {
      return req<any>("/api/standards/game/complete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quest_id: questId, note }),
      });
    },

    async updateGameNote(questId: number, note: string) {
      return req<any>("/api/standards/game/note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quest_id: questId, note }),
      });
    },

    async resetGame() {
      return req<any>("/api/standards/game/reset", {
        method: "POST",
      });
    },

    async getRiskStatistics() {
      return req<BkhcnRiskStatistics>("/api/standards/risk-classification/statistics");
    },

    async classifyRisk(params: { hs_code?: string; q?: string } = {}) {
      const p = new URLSearchParams();
      if (params.hs_code) p.set("hs_code", params.hs_code);
      if (params.q) p.set("q", params.q);
      const qs = p.toString();
      return req<BkhcnRiskClassifyResult>(`/api/standards/risk-classification/classify${qs ? `?${qs}` : ""}`);
    },

    async getRiskCatalog(params: { risk_level?: string; group?: string; q?: string; page?: number; limit?: number } = {}) {
      const p = new URLSearchParams();
      if (params.risk_level) p.set("risk_level", params.risk_level);
      if (params.group) p.set("group", params.group);
      if (params.q) p.set("q", params.q);
      if (params.page) p.set("page", String(params.page));
      if (params.limit) p.set("limit", String(params.limit));
      const qs = p.toString();
      return req<BkhcnRiskCatalogResponse>(`/api/standards/risk-classification/catalog${qs ? `?${qs}` : ""}`);
    },

    getRiskCircularPdfUrl() {
      return "/api/standards/risk-classification/pdf";
    },
  },
  async trainingSearch(query: string) {
    return req<{ results: TrainingSearchResult[] }>(`/api/training/search?q=${encodeURIComponent(query)}`);
  },
  async trainingAsk(question: string, sessionId = "", mode: TrainingMode = "technical") {
    return req<{ sessionId: string; answer: TrainingAnswer }>("/api/training/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, session_id: sessionId, mode }),
    });
  },
  async trainingJobStart(question: string, sessionId = "", mode: TrainingMode = "technical") {
    return req<{ jobId: string; status: string; stage: string }>("/api/training/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, session_id: sessionId, mode }),
    });
  },
  async trainingJobStatus(jobId: string) {
    return req<{
      status: "running" | "done" | "failed";
      stage: string;
      error?: string;
      result?: { sessionId: string; answer: TrainingAnswer };
    }>(`/api/training/jobs/${encodeURIComponent(jobId)}`);
  },
  async trainingStats() {
    return req<{
      totals: { questions: number; tokens: number; successful: number };
      users: { username: string; questions: number; tokens: number; durationMs: number }[];
      recent: { username: string; question: string; status: string; tokens: number; durationMs: number; createdAt: string }[];
      runtime: {
        limit: number;
        windowSeconds: number;
        windowCount: number;
        active: number;
        total: number;
        completed: number;
        failed: number;
        rejected: number;
        lastError: string;
      };
      facebook: {
        total: number;
        inbound: number;
        outbound: number;
        replied: number;
        rejected: number;
        failed: number;
        statuses: Record<string, number>;
        latency: { count: number; averageMs: number; p50Ms: number; p95Ms: number; maxMs: number };
        stages: Record<string, { count: number; averageMs: number; p50Ms: number; p95Ms: number; maxMs: number }>;
        recent: { direction: string; status: string; name: string; text: string; error: string; createdAt: string; queueLatencyMs: number; latencyMs: number; hermesLatencyMs: number; contextLatencyMs: number; sendLatencyMs: number }[];
      };
      tokenNote: string;
    }>("/api/training/stats");
  },
  async facebookConversations(limit = 100) {
    return req<{ items: {
      conversationId: string;
      pageId: string;
      psid: string;
      name: string;
      messageCount: number;
      failedCount: number;
      lastText: string;
      lastDirection: string;
      lastStatus: string;
      lastAt: string;
      lastLatencyMs: number;
    }[] }>(`/api/facebook/conversations?limit=${limit}`);
  },
  async facebookConversationHistory(pageId: string, psid: string) {
    return req<{
      pageId: string;
      psid: string;
      name: string;
      items: { id: number; direction: string; text: string; status: string; error: string; createdAt: string; queueLatencyMs: number; latencyMs: number; hermesLatencyMs: number; contextLatencyMs: number; sendLatencyMs: number }[];
    }>(`/api/facebook/conversations/${encodeURIComponent(pageId)}/${encodeURIComponent(psid)}`);
  },
  async trainingHistory() {
    return req<{ items: { jobId: string; question: string; status: string; answer: TrainingAnswer; createdAt: string; completedAt: string | null; durationMs: number }[] }>("/api/training/history");
  },
  async trainingKnowledge(userId?: number) {
    const query = userId ? `?user_id=${userId}` : "";
    return req<{ items: { id: number; userId: number; title: string; content: string; enabled: boolean; updatedAt: string }[] }>(`/api/training/knowledge${query}`);
  },
  async createTrainingKnowledge(userId: number, title: string, content: string) {
    return req<{ id: number }>("/api/training/knowledge", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user_id: userId, title, content }) });
  },
  async deleteTrainingKnowledge(id: number) {
    return req<{ ok: boolean }>(`/api/training/knowledge/${id}`, { method: "DELETE" });
  },
  async trainingShare(question: string, answer: TrainingAnswer, days = 30) {
    return req<{ url: string; expires_at: string }>("/api/training/share", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, answer, days }),
    });
  },
  async trainingPublicLeads() {
    return req<{ items: TrainingPublicLead[] }>("/api/training/public-leads");
  },
  async trainingPublicLead(id: number, reveal = false) {
    return req<TrainingPublicLead & { queries: TrainingPublicQuery[] }>(`/api/training/public-leads/${id}?reveal=${reveal ? "true" : "false"}`);
  },
  async updateTrainingPublicLead(id: number, payload: { status?: string; note?: string }) {
    return req<TrainingPublicLead>(`/api/training/public-leads/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  },
  async deleteTrainingPublicLead(id: number) {
    return req<{ ok: boolean }>(`/api/training/public-leads/${id}`, { method: "DELETE" });
  },
  async login(username: string, password: string) {
    return req<{ ok: boolean; username: string }>("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
  },
  async logout() {
    return req("/api/logout", { method: "POST" });
  },
  async me() {
    return req<{
      username: string;
      role: string;
      portal_scope: string;
      customer_id: number | null;
      customer_name: string | null;
      agent_default_ip: string;
      default_location: string;
      using_default_secrets: boolean;
      must_change_password: boolean;
      training_access: boolean;
    }>("/api/me");
  },
  async upload(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ doc_id: string; filename: string }>("/api/upload", {
      method: "POST",
      body: fd,
    });
  },
  async uploadZip(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ files: { doc_id: string; filename: string; size: number }[] }>(
      "/api/upload-zip",
      { method: "POST", body: fd },
    );
  },
  docUrl(docId: string) {
    return `/api/doc/${docId}`;
  },
  async listCerts(ip: string, adminPassword: string) {
    return req<{ certs: CertInfo[] }>("/api/certs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ip, admin_password: adminPassword, pin: "" }),
    });
  },
  async sign(payload: {
    doc_id: string;
    rect: Rect;
    cert_id: string;
    agent: { ip: string; admin_password: string; pin: string };
    reason: string;
    location: string;
    signer_name: string;
    filename?: string;
    customer_id?: number | null;
    doc_type?: string;
    order_id?: number | null;
    existing_document_id?: number | null;
  }) {
    return req<{
      doc_id: string;
      signed: boolean;
      download_url: string;
      document_id: number | null;
    }>(
      "/api/sign",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    );
  },
  async verify(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      doc_id: string;
      signature_count: number;
      signatures: SignatureReport[];
    }>("/api/verify", { method: "POST", body: fd });
  },

  // --- Khach hang ---
  async listCustomers() {
    return req<Customer[]>("/api/customers");
  },
  async createCustomer(body: {
    name: string;
    tax_code?: string;
    contact?: string;
    address?: string;
    email?: string;
    note?: string;
    logo_url?: string;
    account_username?: string;
    account_password?: string;
  }) {
    return req<Customer>("/api/customers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async updateCustomer(id: number, body: Partial<Customer>) {
    return req<Customer>(`/api/customers/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async deleteCustomer(id: number) {
    return req(`/api/customers/${id}`, { method: "DELETE" });
  },
  async mergeCustomers(source_id: number, target_id: number) {
    return req<{ target: Customer; moved: Record<string, number> }>(
      "/api/customers/merge",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source_id, target_id }),
      }
    );
  },
  async createAccount(id: number, username: string, password: string) {
    return req<{ ok: boolean; username: string }>(`/api/customers/${id}/account`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
  },
  async createAccountAuto(id: number) {
    return req<{ ok: boolean; username: string; password: string; login_url: string }>(
      `/api/customers/${id}/account-auto`, { method: "POST" },
    );
  },
  async createCustomerLoginLink(id: number, days = 7) {
    return req<{ url: string; expires_at: string; username: string }>(
      `/api/customers/${id}/login-link?days=${days}`, { method: "POST" },
    );
  },

  // --- Ho so ---
  async listDocuments(
    opts: {
      customerId?: number;
      unassigned?: boolean;
      orderId?: number;
      search?: string;
      page?: number;
      perPage?: number;
    } = {},
  ) {
    const p = new URLSearchParams();
    if (opts.unassigned) p.set("unassigned", "true");
    if (opts.customerId != null) p.set("customer_id", String(opts.customerId));
    if (opts.orderId != null) p.set("order_id", String(opts.orderId));
    if (opts.search) p.set("search", opts.search);
    p.set("page", String(opts.page ?? 1));
    p.set("per_page", String(opts.perPage ?? 20));
    return req<{ items: DocRecord[]; total: number; page: number; per_page: number }>(
      `/api/documents?${p.toString()}`,
    );
  },
  documentViewUrl(docPk: number) {
    return `/api/documents/${docPk}/view`;
  },
  async uploadVaultDocument(
    file: File,
    opts: { docType?: string; customerId?: number | null; note?: string } = {},
  ) {
    const p = new URLSearchParams();
    if (opts.docType) p.set("doc_type", opts.docType);
    if (opts.customerId != null) p.set("customer_id", String(opts.customerId));
    if (opts.note) p.set("note", opts.note);
    const fd = new FormData();
    fd.append("file", file);
    const qs = p.toString();
    return req<DocRecord>(`/api/documents/upload${qs ? `?${qs}` : ""}`, {
      method: "POST",
      body: fd,
    });
  },
  async myDocuments() {
    return req<DocRecord[]>("/api/my/documents");
  },
  async myInvoices(opts: { from?: string; to?: string; q?: string } = {}) {
    const p = new URLSearchParams();
    if (opts.from) p.set("tu", opts.from);
    if (opts.to) p.set("den", opts.to);
    if (opts.q) p.set("q", opts.q);
    return req<CustomerInvoice[]>(`/api/my/invoices?${p.toString()}`);
  },
  myInvoiceFileUrl(id: number, kind: "pdf" | "xml") {
    return `/api/my/invoices/${id}/${kind}`;
  },
  myPortalZipUrl(from = "", to = "") {
    const p = new URLSearchParams();
    if (from) p.set("tu", from);
    if (to) p.set("den", to);
    return `/api/my/download.zip?${p.toString()}`;
  },
  async assignDocument(docPk: number, customerId: number | null) {
    return req<DocRecord>(`/api/documents/${docPk}/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_id: customerId }),
    });
  },
  async renameDocument(docPk: number, filename: string) {
    return req<DocRecord>(`/api/documents/${docPk}/rename`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename }),
    });
  },
  async deleteDocument(docPk: number) {
    return req(`/api/documents/${docPk}`, { method: "DELETE" });
  },
  async bulkAssign(ids: number[], customerId: number | null) {
    return req<{ ok: boolean; count: number }>("/api/documents/bulk-assign", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids, customer_id: customerId }),
    });
  },
  async bulkDelete(ids: number[]) {
    return req<{ ok: boolean; count: number }>("/api/documents/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
  },
  async createShare(docPk: number, days: number, includeAccount: boolean) {
    return req<{
      token: string;
      url: string;
      filename: string;
      expires_at: string;
      account: { username: string; password: string } | null;
    }>(`/api/documents/${docPk}/share`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ days, include_account: includeAccount }),
    });
  },
  async verifyDocument(docPk: number) {
    return req<{
      doc_id: string;
      signature_count: number;
      signatures: SignatureReport[];
    }>(`/api/documents/${docPk}/verify`);
  },

  // --- Logo chu ky ---
  logoUrl() {
    return `/api/logo?t=${Date.now()}`;
  },
  async uploadLogo(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean }>("/api/logo", { method: "POST", body: fd });
  },
  async resetLogo() {
    return req<{ ok: boolean }>("/api/logo", { method: "DELETE" });
  },

  // --- NAS ---
  async nasStatus() {
    return req<{
      enabled: boolean;
      host: string;
      share: string;
      total: number;
      synced: number;
      pending: number;
      last_error: string;
    }>("/api/nas/status");
  },
  async nasTest() {
    return req<{ ok: boolean; message: string }>("/api/nas/test", { method: "POST" });
  },
  async nasDisk() {
    return req<{
      ok: boolean;
      message?: string;
      total_gb?: number;
      used_gb?: number;
      free_gb?: number;
      percent_used?: number;
    }>("/api/nas/disk");
  },
  async getAppSettings() {
    return req<AppSettings>("/api/settings");
  },
  async saveAppSettings(body: Record<string, unknown>) {
    return req<{ ok: boolean }>("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async telegramStatus(): Promise<TelegramStatus> {
    return req<TelegramStatus>("/api/telegram/status");
  },
  async telegramConnect() {
    return req<{ ok: boolean; url: string; expires_at: string }>("/api/telegram/connect", {
      method: "POST",
    });
  },
  async telegramDisconnect() {
    return req<{ ok: boolean }>("/api/telegram/connection", { method: "DELETE" });
  },
  async telegramSend(message: string, speak_tts = true) {
    return req<{ ok: boolean; delivered_count: number; message: string }>("/api/telegram/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, speak_tts }),
    });
  },
  async listServiceKeys() {
    return req<{
      ok: boolean;
      allowed_scopes: string[];
      keys: ServiceApiKeyItem[];
    }>("/api/service-keys");
  },
  async createServiceKey(
    name: string,
    scopes: string[],
    allowedFolderIds?: number[] | null,
  ) {
    const payload: Record<string, unknown> = { name, scopes };
    if (allowedFolderIds && allowedFolderIds.length > 0) {
      payload.allowed_folder_ids = allowedFolderIds;
    }
    return req<{
      ok: boolean;
      key: ServiceApiKeyItem;
      api_key: string;
    }>("/api/service-keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async revokeServiceKey(keyId: number) {
    return req<{ ok: boolean; key: ServiceApiKeyItem }>(`/api/service-keys/${keyId}`, {
      method: "DELETE",
    });
  },
  async ttsStatus(): Promise<TtsStatus> {
    return req<TtsStatus>("/api/tts/status");
  },
  async ttsSaveConfig(body: {
    telegram_tts_speaker_enabled?: boolean;
    telegram_tts_filter_enabled?: boolean;
    telegram_tts_regex?: string;
    telegram_tts_alarm_sound?: string;
    tts_default_provider?: string;
    tts_default_voice?: string;
    tts_default_speed?: number;
  }) {
    return req<{
      ok: boolean;
      telegram_tts_speaker_enabled: boolean;
      telegram_tts_filter_enabled: boolean;
      telegram_tts_regex: string;
      telegram_tts_alarm_sound: string;
      default_provider: string;
      default_voice: string;
      default_speed: number;
    }>("/api/tts/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async ttsTestRegex(body: { message: string; regex?: string; filter_enabled?: boolean }) {
    return req<{
      ok: boolean;
      matched: boolean;
      filter_enabled: boolean;
      regex: string;
      matched_text: string;
      reason: string;
      spoken_preview: string;
    }>("/api/tts/test-regex", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async ttsSpeak(body: { text: string; voice?: string; speed?: number; provider?: string; alarm_sound?: string }) {
    return req<{
      ok: boolean;
      text: string;
      provider: string;
      voice: string;
      alarm_sound: string;
      audio_format: string;
      audio_bytes_len: number;
      request_id: string;
      async_url: string;
      fallback_errors: string[];
    }>("/api/tts/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async ttsSpeakerVolume(volume: number) {
    return req<{ ok: boolean; volume: number }>("/api/tts/speaker/volume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ volume }),
    });
  },
  async ttsSpeakerSound(sound: string) {
    return req<{ ok: boolean; playing: string }>("/api/tts/speaker/sound", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sound }),
    });
  },
  async ttsSpeakerStop() {
    return req<{ ok: boolean }>("/api/tts/speaker/stop", { method: "POST" });
  },
  async aiTest(prompt = "") {
    return req<{ ok: boolean; message: string; reply: string }>("/api/ai/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt }),
    });
  },
  async taxCaptcha() {
    return req<{ key: string; svg: string }>("/api/tax/captcha");
  },
  async taxSession() {
    return req<{ valid: boolean }>("/api/tax/session");
  },
  async taxGetCredentials() {
    return req<{ mst: string; has_password: boolean }>("/api/tax/credentials");
  },
  async taxPolicy(date = "") {
    return req<TaxPolicy>(`/api/tax/policy${date ? `?date_value=${encodeURIComponent(date)}` : ""}`);
  },
  async taxSaveCredentials(body: { mst: string; password: string }) {
    return req<{ ok: boolean }>("/api/tax/save-credentials", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async taxSync(body: {
    mst: string;
    password: string;
    ckey: string;
    cvalue: string;
    tu: string;
    den: string;
    do_import?: boolean;
  }) {
    return req<TaxSyncResult>("/api/tax/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async taxReviewUpload(file: File, ky: string, note: string) {
    const fd = new FormData();
    fd.append("file", file);
    const qs = new URLSearchParams({ ky, note }).toString();
    return req<{ id: number; findings: TaxFinding[]; summary: TaxReviewSummary }>(
      `/api/tax/review/upload?${qs}`,
      { method: "POST", body: fd },
    );
  },
  async taxReviewList(ky = "") {
    return req<TaxReviewItem[]>(`/api/tax/review?ky=${encodeURIComponent(ky)}`);
  },
  async taxReviewDetail(id: number) {
    return req<{
      id: number;
      ky: string;
      ten_file: string;
      note: string;
      findings: TaxFinding[];
      summary: TaxReviewSummary;
      grids: TaxGrid[];
    }>(`/api/tax/review/${id}`);
  },
  taxReviewFileUrl(id: number) {
    return `/api/tax/review/${id}/file`;
  },
  async taxReviewDelete(id: number) {
    return req<{ ok: boolean }>(`/api/tax/review/${id}`, { method: "DELETE" });
  },
  async operationsDashboard() {
    return req<OperationsDashboard>("/api/operations/dashboard");
  },
  async taxDefenseOverview(years = "2022,2023,2024,2025,2026") {
    return req<TaxDefenseOverview>(`/api/tax-defense/overview?years=${encodeURIComponent(years)}`);
  },
  async taxDefenseDossier(years = "2022,2023,2024,2025") {
    return req<TaxDefenseDossier>(`/api/tax-defense/justification-dossier?years=${encodeURIComponent(years)}`);
  },
  taxDefenseExcelUrl(years = "2022,2023,2024,2025,2026") {
    return `/api/tax-defense/export-excel?years=${encodeURIComponent(years)}`;
  },
  async importHistoricalPurchase(file: File, year: string) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ success: boolean; imported: number; skipped: number; year: string; errors: string[] }>(
      `/api/tax-defense/import-historical-purchase?year=${encodeURIComponent(year)}`,
      { method: "POST", body: fd }
    );
  },
  async taxDefensePartnerStatus(years = "2022,2023,2024,2025,2026", limit = 50) {
    return req<TaxDefensePartnerStatusReport>(`/api/tax-defense/partner-status?years=${encodeURIComponent(years)}&limit=${limit}`);
  },
  async taxDefenseCheckMst(mst: string) {
    return req<{
      mst: string;
      company_name: string;
      address?: string;
      status_code: string;
      status_desc: string;
      is_active: boolean;
      is_abandoned: boolean;
      is_suspended: boolean;
      is_closed: boolean;
      risk_level: string;
      defense_note: string;
      referers: Record<string, { name: string; url: string; desc: string; authority: string }>;
    }>(`/api/tax-defense/check-mst?mst=${encodeURIComponent(mst)}`);
  },
  async attachPurchasePdf(id: number, file: File) {
    const fd = new FormData(); fd.append("file", file);
    return req<{ ok: boolean; state: string }>(`/api/inv/purchase/${id}/attach-pdf`, { method: "POST", body: fd });
  },
  async taxSyncRuns() {
    return req<JobRun[]>("/api/jobs/tax-sync");
  },
  async runTaxSyncJob(range?: { tu: string; den: string }) {
    return req<JobRun>("/api/jobs/tax-sync/run", {
      method: "POST",
      ...(range ? {
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(range),
      } : {}),
    });
  },
  async taxReports() {
    return req<TaxReport[]>("/api/tax/reports");
  },
  async generateTaxReport(ky: string) {
    return req<TaxReport>(`/api/tax/reports/${encodeURIComponent(ky)}/generate`, { method: "POST" });
  },
  async lockTaxReport(id: number) {
    return req<TaxReport>(`/api/tax/reports/${id}/lock`, { method: "POST" });
  },
  taxReportFileUrl(id: number) {
    return `/api/tax/reports/${id}/xlsx`;
  },
  async compareTaxReport(reportId: number, reviewId: number) {
    return req<{ differences: { indicator: string; crm: number; accountant: number; difference: number; match: boolean }[] }>(
      `/api/tax/reports/${reportId}/compare/${reviewId}`,
    );
  },
  async taxDefenseInvestigationReport() {
    return req<TaxDefenseInvestigationReport>("/api/tax-defense/investigation-blacklist");
  },
  async syncGdtPurchases(from_year = 2022, to_year = 2025) {
    return req<{ success: boolean; total_fetched: number; total_new: number; total_skipped: number; from_year: number; to_year: number }>(
      `/api/tax-defense/sync-gdt-purchases?from_year=${from_year}&to_year=${to_year}`,
      { method: "POST" }
    );
  },
  async partnerDebtSummary(params?: {
    ledger_type?: "all" | "ar_131" | "ap_331";
    from_date?: string;
    to_date?: string;
    status?: string;
    q?: string;
    hide_bank_fees?: boolean;
    history_from?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.ledger_type) q.set("ledger_type", params.ledger_type);
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.status && params.status !== "all") q.set("status", params.status);
    if (params?.q) q.set("q", params.q);
    if (params?.hide_bank_fees !== undefined) q.set("hide_bank_fees", String(params.hide_bank_fees));
    if (params?.history_from) q.set("history_from", params.history_from);
    const qs = q.toString();
    return req<PartnerDebtSummaryResp>(`/api/partner-debt/summary${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtIndividuals(params?: {
    from_date?: string;
    to_date?: string;
    q?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.q) q.set("q", params.q);
    const qs = q.toString();
    return req<PartnerDebtIndividualsResp>(`/api/partner-debt/individuals${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtCardReconciliation(params?: {
    from_date?: string;
    to_date?: string;
    q?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.q) q.set("q", params.q);
    const qs = q.toString();
    return req<PartnerDebtCardReconResp>(`/api/partner-debt/card-reconciliation${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtCustomsReconciliation(params?: {
    from_date?: string;
    to_date?: string;
    q?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.q) q.set("q", params.q);
    const qs = q.toString();
    return req<PartnerDebtCustomsReconResp>(`/api/partner-debt/customs-reconciliation${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtFinancialRevenue(params?: {
    from_date?: string;
    to_date?: string;
    bank_code?: string;
    q?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.bank_code) q.set("bank_code", params.bank_code);
    if (params?.q) q.set("q", params.q);
    const qs = q.toString();
    return req<FinancialRevenueResp>(`/api/partner-debt/financial-revenue${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtCreateFinancialRevenueNote(body: FinancialRevenueNoteCreateIn) {
    return req<FinancialRevenueNoteItem>("/api/partner-debt/financial-revenue/notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtUpdateFinancialRevenueNote(noteId: number, body: FinancialRevenueNoteUpdateIn) {
    return req<FinancialRevenueNoteItem>(`/api/partner-debt/financial-revenue/notes/${noteId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtDeleteFinancialRevenueNote(noteId: number) {
    return req<{ ok: boolean }>(`/api/partner-debt/financial-revenue/notes/${noteId}`, {
      method: "DELETE",
    });
  },
  async partnerDebtPartners(q = "", refresh = false) {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (refresh) p.set("refresh", "true");
    const qs = p.toString();
    return req<{ items: PartnerListItem[]; total: number }>(`/api/partner-debt/partners${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtDetail(
    mst: string,
    params?: {
      ledger_type?: "ar_131" | "ap_331";
      from_date?: string;
      to_date?: string;
      hide_bank_fees?: boolean;
      history_from?: string;
    },
  ) {
    const q = new URLSearchParams();
    if (params?.ledger_type) q.set("ledger_type", params.ledger_type);
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.hide_bank_fees !== undefined) q.set("hide_bank_fees", String(params.hide_bank_fees));
    if (params?.history_from) q.set("history_from", params.history_from);
    const qs = q.toString();
    return req<PartnerDebtDetailResp>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}${qs ? `?${qs}` : ""}`,
    );
  },
  async partnerDebtUpdateProfile(
    mst: string,
    body: {
      short_name?: string;
      payment_terms_days?: number;
      credit_limit?: number;
      note?: string;
      is_customer?: boolean;
      is_supplier?: boolean;
    },
  ) {
    return req<PartnerListItem & { note: string }>(`/api/partner-debt/partners/${encodeURIComponent(mst)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtCreateAlias(
    mst: string,
    body: { alias_type: "account" | "name" | "keyword"; alias_value: string; bank_name?: string; run_rematch?: boolean },
  ) {
    return req<{ alias: PartnerBankAliasItem; remap_stats: Record<string, number> | null }>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/aliases`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
    );
  },
  async partnerDebtDeleteAlias(aliasId: number) {
    return req<{ ok: boolean; remap_stats: Record<string, number> }>(`/api/partner-debt/aliases/${aliasId}`, {
      method: "DELETE",
    });
  },
  async partnerDebtUpsertOpening(
    mst: string,
    body: {
      ledger_type: "ar_131" | "ap_331";
      as_of_date: string;
      opening_debit: number;
      opening_credit: number;
      source?: "manual" | "bctc" | "carryover";
      note?: string;
      locked?: boolean;
    },
  ) {
    return req<PartnerOpeningBalanceItem>(`/api/partner-debt/partners/${encodeURIComponent(mst)}/opening-balance`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtCreateManual(
    mst: string,
    body: {
      ledger_type: "ar_131" | "ap_331";
      entry_date: string;
      entry_kind: "cash_receipt" | "cash_payment" | "offset_131_331" | "adjustment_debit" | "adjustment_credit";
      amount: number;
      ref_code?: string;
      description?: string;
      mirror_other_ledger?: boolean;
    },
  ) {
    return req<DebtManualEntryItem & { mirrored_entry_id?: number | null }>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/manual-entries`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
    );
  },
  async partnerDebtDeleteManual(entryId: number) {
    return req<{ ok: boolean }>(`/api/partner-debt/manual-entries/${entryId}`, { method: "DELETE" });
  },
  async partnerDebtAutoReconcile(
    mst: string,
    body?: { ledger_type?: "ar_131" | "ap_331"; from_date?: string; to_date?: string; history_from?: string },
  ) {
    return req<{ created_allocations: number }>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/auto-reconcile`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
      },
    );
  },
  async partnerDebtSettleCashSmall(
    mst: string,
    body: {
      ledger_type?: "ar_131" | "ap_331";
      from_date?: string;
      to_date?: string;
      max_amount?: number;
      invoice_ids?: number[];
      note?: string;
      history_from?: string;
    },
  ) {
    return req<{
      mst_norm: string;
      ledger_type: "ar_131" | "ap_331";
      settled_count: number;
      settled_total: number;
      entries: Array<{
        manual_entry_id: number;
        invoice_id: number;
        ref_code: string;
        date: string;
        amount: number;
      }>;
    }>(`/api/partner-debt/partners/${encodeURIComponent(mst)}/settle-cash-small`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtCreateAllocation(
    mst: string,
    body: {
      ledger_type: "ar_131" | "ap_331";
      invoice_source: "ihoadon" | "purchase";
      invoice_id: number;
      settlement_source: "bank_tx" | "manual_entry";
      settlement_id: number;
      allocated_amount: number;
      note?: string;
    },
  ) {
    return req<DebtAllocationItem>(`/api/partner-debt/partners/${encodeURIComponent(mst)}/allocations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async partnerDebtDeleteAllocation(allocId: number) {
    return req<{ ok: boolean }>(`/api/partner-debt/allocations/${allocId}`, { method: "DELETE" });
  },
  async partnerDebtBankStatements() {
    return req<{ continuity: BankContinuityReport; items: BankStatementItem[] }>("/api/partner-debt/bank-statements");
  },
  async partnerDebtImportStatement(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      status: string;
      statement_id: number;
      filename: string;
      balance_verified?: boolean;
      verify_note?: string;
      inserted_txs: number;
      skipped_txs: number;
    }>("/api/partner-debt/bank-statements/import", { method: "POST", body: fd });
  },
  async partnerDebtSyncDrive(years?: string[]) {
    return req<{
      ok: boolean;
      years: string[];
      files_imported: number;
      files_duplicate: number;
      transactions_inserted: number;
      errors: string[];
    }>("/api/partner-debt/bank-statements/sync-drive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(years ? { years } : {}),
    });
  },
  async partnerDebtBankTransactions(params?: {
    statement_id?: number;
    category?: string;
    partner_mst?: string;
    bank_code?: string;
    from_date?: string;
    to_date?: string;
    q?: string;
    unmapped_only?: boolean;
    limit?: number;
    offset?: number;
  }) {
    const q = new URLSearchParams();
    if (params?.statement_id != null) q.set("statement_id", String(params.statement_id));
    if (params?.category) q.set("category", params.category);
    if (params?.partner_mst) q.set("partner_mst", params.partner_mst);
    if (params?.bank_code) q.set("bank_code", params.bank_code);
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.q) q.set("q", params.q);
    if (params?.unmapped_only) q.set("unmapped_only", "true");
    if (params?.limit != null) q.set("limit", String(params.limit));
    if (params?.offset != null) q.set("offset", String(params.offset));
    const qs = q.toString();
    return req<{
      total: number;
      limit: number;
      offset: number;
      stats_by_category: Record<string, number>;
      items: BankTransactionItem[];
    }>(`/api/partner-debt/bank-transactions${qs ? `?${qs}` : ""}`);
  },
  async partnerDebtUpdateTransaction(
    txId: number,
    body: {
      category?: string;
      partner_mst?: string;
      note?: string;
      remember_account?: boolean;
      remember_name?: boolean;
      lock_manual?: boolean;
    },
  ) {
    return req<{ item: BankTransactionItem; remap_stats: Record<string, number> | null }>(
      `/api/partner-debt/bank-transactions/${txId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
    );
  },
  async partnerDebtRematch(force_rematch = false) {
    return req<{ processed: number; mapped: number; non_partner: number; unmapped: number; skipped_manual: number }>(
      "/api/partner-debt/rematch",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ force_rematch }),
      },
    );
  },
  partnerDebtExportExcelUrl(params?: {
    mst?: string;
    ledger_type?: "all" | "ar_131" | "ap_331";
    from_date?: string;
    to_date?: string;
    hide_bank_fees?: boolean;
    history_from?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.mst) q.set("mst", params.mst);
    if (params?.ledger_type) q.set("ledger_type", params.ledger_type);
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.hide_bank_fees !== undefined) q.set("hide_bank_fees", String(params.hide_bank_fees));
    if (params?.history_from) q.set("history_from", params.history_from);
    const qs = q.toString();
    return `/api/partner-debt/export-excel${qs ? `?${qs}` : ""}`;
  },
  async partnerDebtExportPdf(
    mst: string,
    body?: { ledger_type?: "ar_131" | "ap_331"; from_date?: string; to_date?: string; note?: string; history_from?: string },
  ) {
    return req<{ document_id: number; doc_id: string; filename: string; customer_id: number | null }>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/export-pdf`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
      },
    );
  },
  async partnerDebtSyncInternalSheet(
    mst: string,
    body: {
      sheet_url: string;
      sheet_tab?: string;
      ledger_type?: "ar_131" | "ap_331";
      note?: string;
      from_date?: string;
      to_date?: string;
      history_from?: string;
    },
  ) {
    return req<PartnerInternalSheetReport>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/internal-sheet/sync`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
    );
  },
  async partnerDebtDeleteInternalSheet(mst: string, ledgerType: "ar_131" | "ap_331" = "ar_131") {
    return req<{ ok: boolean }>(
      `/api/partner-debt/partners/${encodeURIComponent(mst)}/internal-sheet?ledger_type=${encodeURIComponent(ledgerType)}`,
      { method: "DELETE" },
    );
  },
  async accountingPaymentTiming(params?: {
    from_date?: string;
    to_date?: string;
    threshold_vnd?: number;
    include_under_threshold?: boolean;
    q?: string;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.threshold_vnd !== undefined) q.set("threshold_vnd", String(params.threshold_vnd));
    if (params?.include_under_threshold !== undefined) {
      q.set("include_under_threshold", String(params.include_under_threshold));
    }
    if (params?.q) q.set("q", params.q);
    const qs = q.toString();
    return req<AccountingPaymentTimingResp>(
      `/api/partner-debt/accounting-assist/payment-timing${qs ? `?${qs}` : ""}`,
    );
  },
  accountingPaymentTimingExportUrl(params?: {
    from_date?: string;
    to_date?: string;
    threshold_vnd?: number;
  }) {
    const q = new URLSearchParams();
    if (params?.from_date) q.set("from_date", params.from_date);
    if (params?.to_date) q.set("to_date", params.to_date);
    if (params?.threshold_vnd !== undefined) q.set("threshold_vnd", String(params.threshold_vnd));
    const qs = q.toString();
    return `/api/partner-debt/accounting-assist/payment-timing/export-excel${qs ? `?${qs}` : ""}`;
  },
  async accountingUpsertAgreement(
    purchaseId: number,
    body: {
      agreement_status: "needed" | "has_contract" | "weekend_cutoff_ok" | "exempt";
      contract_number?: string;
      contract_date?: string;
      agreed_term_days?: number;
      agreed_due_date?: string;
      doc_id?: string;
      note?: string;
    },
  ) {
    return req<PurchasePaymentAgreementItem>(
      `/api/partner-debt/accounting-assist/agreements/${purchaseId}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
    );
  },
  async accountingDeleteAgreement(purchaseId: number) {
    return req<{ ok: boolean }>(
      `/api/partner-debt/accounting-assist/agreements/${purchaseId}`,
      { method: "DELETE" },
    );
  },
  async accountingReconcileMisa(files: File[]) {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    return req<MisaReconcileResp>("/api/partner-debt/accounting-assist/reconcile-misa", {
      method: "POST",
      body: fd,
    });
  },
  async accountingDownloadAnnotatedMisa(files: File[]): Promise<{ blob: Blob; filename: string }> {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    const resp = await fetch("/api/partner-debt/accounting-assist/annotate-misa", {
      method: "POST",
      credentials: "include",
      body: fd,
    });
    if (!resp.ok) {
      let msg = `HTTP ${resp.status}`;
      try {
        const j = await resp.json();
        if (j?.detail) msg = String(j.detail);
      } catch {
        // ignore
      }
      throw new Error(msg);
    }
    const cd = resp.headers.get("content-disposition") || "";
    const m = cd.match(/filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i);
    const filename = m ? decodeURIComponent(m[1] || m[2] || "INUT_DOI_CHIEU_MISA.zip") : "INUT_DOI_CHIEU_MISA.zip";
    return { blob: await resp.blob(), filename };
  },
  async nasSyncAll() {
    return req<{ ok: boolean; synced: number; failed: number }>("/api/nas/sync-all", {
      method: "POST",
    });
  },
  async nasBrowse(path: string) {
    return req<{
      path: string;
      entries: { name: string; is_dir: boolean; size: number }[];
    }>(`/api/nas/browse?path=${encodeURIComponent(path)}`);
  },
  nasFileUrl(path: string, inline: boolean) {
    return `/api/nas/file?path=${encodeURIComponent(path)}${inline ? "&inline=true" : ""}`;
  },

  // --- Mat khau / users ---
  async changeMyPassword(oldPassword: string, newPassword: string) {
    return req<{ ok: boolean }>("/api/me/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
    });
  },
  async listUsers() {
    return req<
      { id: number; username: string; role: string; customer_name: string | null; training_access: boolean }[]
    >("/api/users");
  },
  async setTrainingAccess(uid: number, enabled: boolean) {
    return req<{ ok: boolean; training_access: boolean }>(`/api/users/${uid}/training-access`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
  },
  async adminResetPassword(uid: number, newPassword: string) {
    return req<{ ok: boolean; username: string }>(`/api/users/${uid}/password`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_password: newPassword }),
    });
  },

  // --- Hóa đơn -> BBBG ---
  async parseInvoice(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{
      buyer: { name: string; mst: string; address: string; email?: string; phone?: string };
      items: {
        stt: number;
        ten: string;
        dvt: string;
        so_luong: string;
        don_gia?: string;
        thanh_tien?: string;
        thue_suat?: string;
      }[];
      ngay: { day: number; month: number; year: number } | null;
      ky_hieu: string;
      raw_text: string;
      source?: string;
      suggested_customer: { id: number; name: string } | null;
      products_learned?: number;
    }>("/api/invoice/parse", { method: "POST", body: fd });
  },
  async bbbgTemplates() {
    return req<{ templates: { key: string; label: string }[] }>("/api/bbbg/templates");
  },
  async bbbgGenerate(body: unknown) {
    return req<{ doc_id: string; filename: string; customer_id: number | null }>("/api/bbbg/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  // --- Báo giá / Đề nghị thanh toán ---
  async parseInvoiceDoc(docPk: number) {
    return req<{
      buyer: { name: string; mst: string; address: string; email?: string; phone?: string };
      items: {
        stt: number;
        ten: string;
        dvt: string;
        so_luong: string;
        don_gia?: string;
        thanh_tien?: string;
      }[];
      ngay: { day: number; month: number; year: number } | null;
      suggested_customer: { id: number; name: string } | null;
    }>(`/api/invoice/parse-doc/${docPk}`, { method: "POST" });
  },
  async quoteTemplates() {
    return req<{ templates: { key: string; label: string }[] }>("/api/quote/templates");
  },
  async pymidCatalog(documentDate?: string) {
    const query = documentDate ? `?document_date=${encodeURIComponent(documentDate)}` : "";
    return req<PymidCatalog>(`/api/pymid/catalog${query}`);
  },
  async pymidOrders() {
    return req<PymidOrder[]>("/api/pymid/orders");
  },
  async pymidStaff() {
    return req<PymidStaffAccount[]>("/api/pymid/staff");
  },
  async pymidCreateStaff(body: { username: string; display_name: string; password: string }) {
    return req<PymidStaffAccount>("/api/pymid/staff", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async pymidCreateOrder(body: { level: number; document_date: string; customer_reference: string; note: string; items: { product_id: number; quantity: number }[] }) {
    return req<PymidOrder>("/api/pymid/orders", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  },
  async pymidUpdateOrder(id: number, body: { level: number; document_date: string; customer_reference: string; note: string; items: { product_id: number; quantity: number }[] }) {
    return req<PymidOrder>(`/api/pymid/orders/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  },
  async pymidSubmitOrder(id: number) {
    return req<PymidOrder>(`/api/pymid/orders/${id}/submit`, { method: "POST" });
  },
  async pymidApproveOrder(id: number) {
    return req<PymidOrder>(`/api/pymid/orders/${id}/approve`, { method: "POST" });
  },
  pymidOrderXlsxUrl(id: number) {
    return `/api/pymid/orders/${id}/xlsx`;
  },
  pymidCatalogXlsxUrl(documentDate: string) {
    return `/api/pymid/catalog.xlsx?document_date=${encodeURIComponent(documentDate)}`;
  },
  // --- Đơn hàng (gom bộ hồ sơ) ---
  async listOrders(opts: { customerId?: number; search?: string } = {}) {
    const p = new URLSearchParams();
    if (opts.customerId != null) p.set("customer_id", String(opts.customerId));
    if (opts.search) p.set("search", opts.search);
    return req<OrderRec[]>(`/api/orders?${p.toString()}`);
  },
  async createOrder(body: { name: string; customer_id?: number | null; note?: string }) {
    return req<OrderRec>("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async deleteOrder(id: number) {
    return req(`/api/orders/${id}`, { method: "DELETE" });
  },
  async setDocumentOrder(docPk: number, orderId: number | null) {
    return req<DocRecord>(`/api/documents/${docPk}/order`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_id: orderId }),
    });
  },

  async listProducts(search = "") {
    const p = new URLSearchParams();
    if (search) p.set("search", search);
    return req<
      { id: number; ten: string; dvt: string; don_gia: number; thue_suat: number; use_count: number }[]
    >(`/api/products?${p.toString()}`);
  },
  async deleteProduct(id: number) {
    return req(`/api/products/${id}`, { method: "DELETE" });
  },
  async quotePreview(body: unknown): Promise<Blob> {
    const res = await fetch("/api/quote/preview", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let msg = `Lỗi ${res.status}`;
      try {
        msg = (await res.json()).detail || msg;
      } catch {
        /* ignore */
      }
      throw new Error(msg);
    }
    return res.blob();
  },
  async quoteGenerate(body: unknown) {
    return req<{
      doc_id: string;
      filename: string;
      customer_id: number | null;
      doc_type: string;
      totals: {
        tong_truoc_thue: number;
        tong_thue: number;
        tong_thanh_toan: number;
        con_lai: number;
      };
    }>("/api/quote/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async billiardEstimate(params: { tables: number; agency?: string; include_camera?: boolean; include_software?: boolean; client_name?: string }) {
    const q = new URLSearchParams();
    q.set("tables", params.tables.toString());
    if (params.agency) q.set("agency", params.agency);
    if (params.include_camera !== undefined) q.set("include_camera", params.include_camera ? "true" : "false");
    if (params.include_software !== undefined) q.set("include_software", params.include_software ? "true" : "false");
    if (params.client_name) q.set("client_name", params.client_name);
    return req<{ ok: boolean; data: any }>(`/api/billiard/quote/estimate?${q.toString()}`);
  },
  async billiardQuotePreview(body: unknown): Promise<Blob> {
    const res = await fetch("/api/billiard/quote/preview", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let msg = `Lỗi ${res.status}`;
      try {
        const err = await res.json();
        if (err.detail) msg = err.detail;
      } catch {
        /* ignore */
      }
      throw new Error(msg);
    }
    return res.blob();
  },
  async billiardQuoteGenerate(body: unknown) {
    return req<{
      ok: boolean;
      doc_id: string;
      id: number;
      filename: string;
      pdf_url: string;
      download_url: string;
      data: any;
    }>("/api/billiard/quote/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async aiStatus() {
    return req<{ enabled: boolean; model: string }>("/api/ai/status");
  },
  async aiQuoteNarrative(body: {
    items: { ten: string; dvt: string; so_luong: number; don_gia: number; thue_suat: number }[];
    khach: string;
    tong: number;
    note: string;
    loai: string;
  }) {
    return req<{ text: string }>("/api/ai/quote-narrative", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async contractDefaults() {
    return req<{
      ben_a: Record<string, string>;
      dieu_khoan: string;
      bank: { account_name: string; account_number: string; bank_name: string };
      baotoan: { name: string; mst: string; address: string; email: string };
    }>("/api/contract/defaults");
  },
  async contractDrafts(customerId?: number) {
    const q = customerId ? `?customer_id=${customerId}` : "";
    return req<ContractDraft[]>(`/api/contract/drafts${q}`);
  },
  async saveContractDraft(body: { customer_id: number; title: string; payload: unknown }, draftId?: number) {
    return req<ContractDraft>(draftId ? `/api/contract/drafts/${draftId}` : "/api/contract/drafts", {
      method: draftId ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async deleteContractDraft(draftId: number) {
    return req<{ ok: boolean }>(`/api/contract/drafts/${draftId}`, { method: "DELETE" });
  },
  async contractPreview(body: unknown): Promise<Blob> {
    const res = await fetch("/api/contract/preview", {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `Lỗi ${res.status}`);
    }
    return res.blob();
  },
  async contractGenerate(body: unknown) {
    return req<{
      doc_id: string; document_id: number; filename: string; customer_id: number;
      is_draft: boolean; share_url: string; login_url: string; username: string;
      temporary_password: string; share_expires_at: string; login_expires_at: string;
      session_finalized: boolean; session_version: number | null;
    }>("/api/contract/generate", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  async aiContractDraft(body: { ben_b_name: string; dieu_khoan_hien_tai: string; yeu_cau: string }) {
    return req<{ text: string }>("/api/ai/contract-draft", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  async setDocType(docPk: number, docType: string) {
    return req<DocRecord>(`/api/documents/${docPk}/type`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ doc_type: docType }),
    });
  },
  async uploadSigned(docPk: number, file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<DocRecord>(`/api/documents/${docPk}/upload-signed`, {
      method: "POST",
      body: fd,
    });
  },
  signedFileUrl(docPk: number, inline: boolean) {
    return `/api/documents/${docPk}/signed-file${inline ? "?inline=true" : ""}`;
  },
  async lioSignerStatus() {
    return req<{
      enabled: boolean;
      configured: boolean;
      base_url: string;
      webhook_configured: boolean;
      poll_interval_seconds: number;
      reachable: boolean;
      error: string;
    }>("/api/lio-signer/status");
  },
  async requestLioSign(docPk: number, forceNew = false) {
    return req<DocRecord>(`/api/documents/${docPk}/lio-sign${forceNew ? "?force_new=true" : ""}`, {
      method: "POST",
    });
  },
  async pollLioSign(docPk: number) {
    return req<DocRecord>(`/api/documents/${docPk}/lio-poll`, {
      method: "POST",
    });
  },
  async sendLioCountersigned(docPk: number, file?: File) {
    if (file) {
      const fd = new FormData();
      fd.append("file", file);
      return req<DocRecord>(`/api/documents/${docPk}/lio-countersigned`, {
        method: "POST",
        body: fd,
      });
    }
    return req<DocRecord>(`/api/documents/${docPk}/lio-countersigned`, {
      method: "POST",
    });
  },

  // --- Nhật ký thao tác ---
  async auditLog(
    opts: {
      search?: string;
      action?: string;
      tsFrom?: string;
      tsTo?: string;
      page?: number;
      perPage?: number;
    } = {},
  ) {
    const p = new URLSearchParams();
    if (opts.search) p.set("search", opts.search);
    if (opts.action) p.set("action", opts.action);
    if (opts.tsFrom) p.set("ts_from", opts.tsFrom);
    if (opts.tsTo) p.set("ts_to", opts.tsTo);
    p.set("page", String(opts.page ?? 1));
    p.set("per_page", String(opts.perPage ?? 50));
    return req<{
      items: {
        id: number;
        ts: string;
        username: string;
        role: string;
        ip: string;
        action: string;
        action_label: string;
        target: string;
        detail: string;
      }[];
      total: number;
      page: number;
      per_page: number;
    }>(`/api/audit?${p.toString()}`);
  },

  // --- Ton kho ---
  async invWarehouses() {
    return req<InvWarehouse[]>("/api/inv/warehouses");
  },
  async invItems(q = "") {
    return req<InvItem[]>(`/api/inv/items?q=${encodeURIComponent(q)}`);
  },
  async invCreateItem(body: { ma_hang: string; ten: string; dvt?: string }) {
    return req<InvItem>("/api/inv/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invUpdateItem(
    id: number,
    body: { ten?: string; dvt?: string; note?: string; active?: boolean },
  ) {
    return req<InvItem>(`/api/inv/items/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invMergeItems(sourceId: number, targetId: number) {
    return req<InvItem>(`/api/inv/items/merge?source_id=${sourceId}&target_id=${targetId}`, {
      method: "POST",
    });
  },
  async invStock(opts: { warehouseId?: number; date?: string; allItems?: boolean } = {}) {
    const p = new URLSearchParams();
    if (opts.warehouseId) p.set("warehouse_id", String(opts.warehouseId));
    if (opts.date) p.set("date", opts.date);
    if (opts.allItems) p.set("all_items", "true");
    return req<StockReport>(`/api/inv/stock?${p.toString()}`);
  },
  async invAvailability(date: string, warehouseId?: number) {
    const p = new URLSearchParams({ date });
    if (warehouseId) p.set("warehouse_id", String(warehouseId));
    return req<StockReport>(`/api/inv/availability?${p.toString()}`);
  },
  async invStockCard(itemId: number, warehouseId: number) {
    return req<StockCardRow[]>(
      `/api/inv/items/${itemId}/card?warehouse_id=${warehouseId}`,
    );
  },
  async invItemFlow(itemId: number) {
    return req<ItemFlow>(`/api/inv/items/${itemId}/flow`);
  },
  async invOpeningImport(file: File, dryRun: boolean) {
    const fd = new FormData();
    fd.append("file", file);
    return req<OpeningImportResult>(
      `/api/inv/opening/import?dry_run=${dryRun}`,
      { method: "POST", body: fd },
    );
  },
  async invPurchaseUpload(files: File[]) {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    return req<{ results: { filename: string; ok: boolean; purchase_id?: number; error?: string; dup_of?: number | null }[] }>(
      "/api/inv/purchase/upload",
      { method: "POST", body: fd },
    );
  },
  async invPurchaseImportUrl(url: string) {
    return req<{ results: { filename: string; ok: boolean; purchase_id?: number; error?: string; dup_of?: number | null }[] }>(
      "/api/inv/purchase/import-url",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      },
    );
  },
  async invPurchaseBangKe(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<BangKeResult>("/api/inv/purchase/bang-ke", { method: "POST", body: fd });
  },
  async invSuggestItemCode() {
    return req<{ code: string }>("/api/inv/items/suggest-code");
  },
  async invPurchases(statusF = "", filters: { tu?: string; den?: string; vat?: string } = {}) {
    const p = new URLSearchParams({ status_f: statusF });
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    if (filters.vat != null && filters.vat !== "") p.set("vat", filters.vat);
    return req<InvPurchase[]>(`/api/inv/purchase?${p.toString()}`);
  },
  async invPurchase(id: number) {
    return req<InvPurchase>(`/api/inv/purchase/${id}`);
  },
  async invPurchaseSyncNas() {
    return req<{ ok: boolean; synced: number; skipped: number; failed: number }>(
      "/api/inv/purchase/sync-nas",
      { method: "POST" },
    );
  },
  async invPurchaseSave(id: number, body: unknown) {
    return req<InvPurchase>(`/api/inv/purchase/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invPurchaseRecalcTotals(id: number) {
    return req<InvPurchase>(`/api/inv/purchase/${id}/recalc-totals`, { method: "POST" });
  },
  async invPurchaseCreate(body: unknown) {
    return req<InvPurchase>("/api/inv/purchase", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invPurchasePost(id: number) {
    return req<InvPurchase>(`/api/inv/purchase/${id}/post`, { method: "POST" });
  },
  async invPurchaseVoid(id: number) {
    return req<InvPurchase>(`/api/inv/purchase/${id}/void`, { method: "POST" });
  },
  async invPurchaseDelete(id: number) {
    return req(`/api/inv/purchase/${id}`, { method: "DELETE" });
  },
  async invPurchaseBulkDelete(ids: number[]) {
    return req<{ deleted: number; skipped: number }>("/api/inv/purchase/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
  },
  async invPurchaseBulkPost(ids: number[]) {
    return req<{ results: { id: number; ok: boolean; ten?: string; error?: string }[]; ok: number; total: number }>(
      "/api/inv/purchase/bulk-post",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids }) },
    );
  },
  // --- Dong bo hoa don PDF/XML tu Zoho Mail (IMAP) ---
  async emailSyncSettings() {
    return req<EmailSyncSettings>("/api/inv/email-sync/settings");
  },
  async emailSyncSaveSettings(body: Partial<EmailSyncSettings> & { password?: string; client_secret?: string; refresh_token?: string; grant_token?: string }) {
    return req<EmailSyncSettings>("/api/inv/email-sync/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async emailSyncTest(body: {
    mode?: string;
    client_id?: string;
    client_secret?: string;
    refresh_token?: string;
    grant_token?: string;
    accounts_url?: string;
    mail_api_url?: string;
    server?: string;
    port?: number;
    username?: string;
    password?: string;
    mailbox?: string;
  }) {
    return req<EmailSyncTestResult>("/api/inv/email-sync/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async emailSyncRun(days = 30) {
    return req<EmailSyncJobRun>("/api/inv/email-sync/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ days }),
    });
  },
  async emailSyncRuns() {
    return req<EmailSyncJobRun[]>("/api/inv/email-sync/runs");
  },
  // --- Hoa don BAN RA ---
  async invSaleUpload(files: File[]) {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    return req<{ results: { filename: string; ok: boolean; sale_id?: number; error?: string; dup_of?: number | null; is_dieu_chinh?: boolean }[] }>(
      "/api/inv/sale/upload",
      { method: "POST", body: fd },
    );
  },
  async invSaleImportUrl(url: string) {
    return req<{ results: { filename: string; ok: boolean; sale_id?: number; error?: string; dup_of?: number | null }[] }>(
      "/api/inv/sale/import-url",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) },
    );
  },
  async invSaleSyncIhoadon() {
    return req<{ imported: number; skipped: number; errors: number; details: string[]; sync_status: string; from_date: string }>(
      "/api/inv/sale/sync-ihoadon", { method: "POST" },
    );
  },
  async invSales(statusF = "", filters: { tu?: string; den?: string } = {}) {
    const p = new URLSearchParams({ status_f: statusF });
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    return req<InvSale[]>(`/api/inv/sale?${p.toString()}`);
  },
  async invSaleSummary(statusF = "", filters: { tu?: string; den?: string } = {}) {
    const p = new URLSearchParams({ status_f: statusF });
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    return req<InvSaleSummary>(`/api/inv/sale/summary?${p.toString()}`);
  },
  // Xuat Excel bang ke iHoadon tu danh sach dong da soan (tai file ve may)
  async invSaleDraftExportXlsx(lines: SaleDraftLine[]) {
    const res = await fetch("/api/inv/sale-draft/export-xlsx", {
      credentials: "include",
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lines }),
    });
    if (!res.ok) {
      let msg = `Lỗi ${res.status}`;
      try {
        msg = _detailToMessage((await res.json()).detail) ?? msg;
      } catch {
        /* ignore */
      }
      throw new Error(msg);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bang-ke-hoa-don.xlsx";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  async ihoadonDashboard() {
    return req<IhoadonDashboard>("/api/inv/ihoadon/dashboard");
  },
  async ihoadonCustomerSync() {
    return req<{ ok: boolean }>("/api/ihoadon/customer-sync", { method: "POST" });
  },
  async ihoadonCustomerSyncStatus() {
    return req<{
      job: null | { id: number; status: string; stats: Record<string, number>; error: string; started_at: string; finished_at: string };
      total: number;
      unmatched: number;
    }>("/api/ihoadon/customer-sync/status");
  },
  async ihoadonUnmatched() {
    return req<CustomerInvoice[]>("/api/ihoadon/customer-invoices/unmatched");
  },
  async ihoadonAssignCustomer(invoiceId: number, customerId: number | null) {
    return req<CustomerInvoice>(`/api/ihoadon/customer-invoices/${invoiceId}/assign`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_id: customerId }),
    });
  },
  async ihoadonDrafts() {
    return req<{ items: IhoadonDraft[]; total: number }>("/api/inv/ihoadon/drafts");
  },
  async ihoadonCreateDraft(body: IhoadonDraftCreate) {
    return req<{ id: string; other_id: string; status: string; template_code: string; invoice_series: string; web_url: string }>(
      "/api/inv/ihoadon/drafts",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
  },
  async ihoadonUpdateDraft(invoiceId: string, body: IhoadonDraftCreate) {
    return req<{ id: string; other_id: string; status: string; template_code: string; invoice_series: string; web_url: string }>(
      `/api/inv/ihoadon/drafts/${encodeURIComponent(invoiceId)}`,
      { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
  },
  async ihoadonCreateDraftDelivery(body: IhoadonDraftDelivery) {
    return req<IhoadonDraftDeliveryResult>("/api/inv/ihoadon/drafts/deliver", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async ihoadonSyncDraftToCrm(invoiceId: string) {
    return req<IhoadonDraftSyncResult>(
      `/api/inv/ihoadon/drafts/${encodeURIComponent(invoiceId)}/sync-to-crm`,
      { method: "POST" },
    );
  },
  async ihoadonSignCheckDraft(invoiceId: string, body: { host_ip?: string; run_token_self_test?: boolean } = {}) {
    return req<Record<string, unknown>>(
      `/api/inv/ihoadon/drafts/${encodeURIComponent(invoiceId)}/sign-check`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ dry_run: true, ...body }) },
    );
  },
  async ihoadonSignIssueDraft(invoiceId: string, body: { confirm: boolean; dry_run?: boolean; host_ip?: string }) {
    return req<Record<string, unknown>>(
      `/api/inv/ihoadon/drafts/${encodeURIComponent(invoiceId)}/sign`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
  },
  async invSaleDraftSuggestStart(mo_ta: string, context = "") {
    return req<{ job_id: string }>("/api/inv/sale-draft/suggest-lines/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mo_ta, context }),
    });
  },
  async invSaleDraftSuggestJob(jobId: string) {
    return req<{
      status: string;
      result?: { lines: SuggestedInvoiceLine[]; note: string };
      error?: string;
    }>(`/api/inv/sale-draft/suggest-lines-job/${jobId}`);
  },
  async invSale(id: number) {
    return req<InvSale>(`/api/inv/sale/${id}`);
  },
  async invSaleSave(id: number, body: unknown) {
    return req<InvSale>(`/api/inv/sale/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invSaleDelete(id: number) {
    return req(`/api/inv/sale/${id}`, { method: "DELETE" });
  },
  async invSaleBulkDelete(ids: number[]) {
    return req<{ deleted: number; skipped: number }>("/api/inv/sale/bulk-delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
  },
  async invSaleGenerate(id: number) {
    return req<{ issues: number[]; productions: number[]; warnings: string[] }>(
      `/api/inv/sale/${id}/generate`,
      { method: "POST" },
    );
  },
  async invSaleRematch(sid: number, lineId: number) {
    return req<{
      changed: boolean;
      item_id: number | null;
      ma_hang?: string;
      ten?: string;
      match_kind: string;
      warehouse_id?: number | null;
      suggestions?: { item_id: number; ma_hang: string; ten: string; score: number }[];
    }>(`/api/inv/sale/${sid}/rematch/${lineId}`, { method: "POST" });
  },
  async invSaleSuggestBom(
    sid: number,
    lineId: number,
    context = "",
    existing: { ten: string; so_luong: number; dvt?: string }[] = [],
  ) {
    return req<SuggestBomResult>(`/api/inv/sale/${sid}/suggest-bom/${lineId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ context, existing }),
    });
  },
  // AI cham (>60s) co the bi proxy cat 504 -> chay job nen + tham do ket qua
  async invSaleSuggestBomStart(
    sid: number,
    lineId: number,
    context = "",
    existing: { ten: string; so_luong: number; dvt?: string }[] = [],
  ) {
    return req<{ job_id: string }>(`/api/inv/sale/${sid}/suggest-bom/${lineId}/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ context, existing }),
    });
  },
  async invSaleSuggestBomJob(jobId: string) {
    return req<{ status: "running" | "done" | "error"; result?: SuggestBomResult; error?: string }>(
      `/api/inv/suggest-bom-job/${jobId}`,
    );
  },
  async invItemCost(itemId: number, ngay = "") {
    return req<{
      dvt: string; don_gia_bq: number; thue_suat_est: number; ton_hien_tai: number; kha_dung_tai_ngay: number;
      warehouse_id: number | null;
    }>(`/api/inv/items/${itemId}/cost?ngay=${encodeURIComponent(ngay)}`);
  },
  async invSaleAssemble(
    sid: number,
    lineId: number,
    body: {
      output_item_id?: number | null;
      output_ma_hang?: string;
      output_warehouse_id: number;
      components: { item_id: number; warehouse_id: number; so_luong: number; note?: string }[];
      save_recipe?: boolean;
      recipe_name?: string;
    },
  ) {
    return req<{ production_id: number; output_item_id: number; recipe_id: number | null; warnings: string[] }>(
      `/api/inv/sale/${sid}/assemble/${lineId}`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
    );
  },
  async invIssues(statusF = "", filters: { tu?: string; den?: string } = {}) {
    const p = new URLSearchParams({ status_f: statusF });
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    return req<InvIssue[]>(`/api/inv/issues?${p.toString()}`);
  },
  async invIssueCreate(body: unknown) {
    return req<InvIssue>("/api/inv/issues", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invIssueSave(id: number, body: unknown) {
    return req<InvIssue>(`/api/inv/issues/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invIssuePost(id: number, overrideReason?: string) {
    return req<InvIssue>(`/api/inv/issues/${id}/post`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ override_reason: overrideReason ?? null }),
    });
  },
  async invIssueVoid(id: number) {
    return req<InvIssue>(`/api/inv/issues/${id}/void`, { method: "POST" });
  },
  async invIssueDelete(id: number) {
    return req(`/api/inv/issues/${id}`, { method: "DELETE" });
  },
  async invProductions(statusF = "", filters: { tu?: string; den?: string } = {}) {
    const p = new URLSearchParams({ status_f: statusF });
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    return req<InvProduction[]>(`/api/inv/productions?${p.toString()}`);
  },
  async invProductionCreate(body: unknown) {
    return req<InvProduction>("/api/inv/productions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invProductionSave(id: number, body: unknown) {
    return req<InvProduction>(`/api/inv/productions/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invProductionPost(id: number, overrideReason?: string) {
    return req<InvProduction>(`/api/inv/productions/${id}/post`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ override_reason: overrideReason ?? null }),
    });
  },
  async invProductionVoid(id: number) {
    return req<InvProduction>(`/api/inv/productions/${id}/void`, { method: "POST" });
  },
  async invProductionDelete(id: number) {
    return req(`/api/inv/productions/${id}`, { method: "DELETE" });
  },
  async invRecipes() {
    return req<InvRecipe[]>("/api/inv/recipes");
  },
  async invRecipeCreate(body: unknown) {
    return req<InvRecipe>("/api/inv/recipes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invRecipeUpdate(id: number, body: unknown) {
    return req<InvRecipe>(`/api/inv/recipes/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invRecipeDelete(id: number) {
    return req(`/api/inv/recipes/${id}`, { method: "DELETE" });
  },
  async invRecipeDescribe(id: number) {
    return req<InvRecipe>(`/api/inv/recipes/${id}/describe`, { method: "POST" });
  },
  async invProductionDescribe(id: number) {
    return req<InvProduction>(`/api/inv/productions/${id}/describe`, { method: "POST" });
  },
  async invDescribeBom(body: {
    output_ten: string;
    output_dvt?: string;
    output_qty?: number;
    lines: { ten: string; so_luong: number; dvt: string }[];
  }) {
    return req<{ description: string }>("/api/inv/describe-bom", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invProductionCheckShortage(payload: ShortageCheckIn) {
    return req<ShortageCheckOut>("/api/inv/productions/check-shortage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async invProductionReadiness(id: number) {
    return req<ShortageCheckOut>(`/api/inv/productions/${id}/readiness`);
  },
  async invTraceability(params: {
    batch_no?: string;
    serial_no?: string;
    item_id?: number;
    production_id?: number;
    tu?: string;
    den?: string;
  } = {}) {
    const p = new URLSearchParams();
    if (params.batch_no) p.set("batch_no", params.batch_no);
    if (params.serial_no) p.set("serial_no", params.serial_no);
    if (params.item_id != null) p.set("item_id", String(params.item_id));
    if (params.production_id != null) p.set("production_id", String(params.production_id));
    if (params.tu) p.set("tu", params.tu);
    if (params.den) p.set("den", params.den);
    const qs = p.toString();
    return req<TraceabilityResponseOut>(`/api/inv/traceability${qs ? `?${qs}` : ""}`);
  },
  // --- To khai nhap khau (customs) ---
  async invCustomsList(filters: { statusF?: string; tu?: string; den?: string } = {}) {
    const p = new URLSearchParams();
    if (filters.statusF) p.set("status_f", filters.statusF);
    if (filters.tu) p.set("tu", filters.tu);
    if (filters.den) p.set("den", filters.den);
    return req<InvCustomsDecl[]>(`/api/inv/customs?${p.toString()}`);
  },
  async invCustomsGet(id: number) {
    return req<InvCustomsDecl>(`/api/inv/customs/${id}`);
  },
  async invCustomsUpload(files: File[]) {
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    return req<{
      results: { filename: string; ok: boolean; customs_id?: number; so_to_khai?: string; error?: string }[];
    }>("/api/inv/customs/upload", { method: "POST", body: fd });
  },
  async invCustomsSave(id: number, body: unknown) {
    return req<InvCustomsDecl>(`/api/inv/customs/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async invCustomsPost(id: number) {
    return req<InvCustomsDecl>(`/api/inv/customs/${id}/post`, { method: "POST" });
  },
  async invCustomsVoid(id: number) {
    return req<InvCustomsDecl>(`/api/inv/customs/${id}/void`, { method: "POST" });
  },
  async invCustomsDelete(id: number) {
    return req(`/api/inv/customs/${id}`, { method: "DELETE" });
  },
  async invCustomsAttach(id: number, file: File) {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ decl: InvCustomsDecl; parse_info: CustomsParseInfo }>(
      `/api/inv/customs/${id}/attach`,
      { method: "POST", body: fd },
    );
  },
  async customsDriveSources() {
    return req<CustomsDriveSource[]>("/api/inv/customs-drive/sources");
  },
  async customsDriveSaveSource(body: { year: number; folder_id: string }) {
    return req<CustomsDriveSource>("/api/inv/customs-drive/sources", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  async customsDriveSync(year: number) {
    return req<{ job_id: number; status: string; stats: Record<string, number | string> }>(
      `/api/inv/customs-drive/sync/${year}`, { method: "POST" },
    );
  },
  async customsDriveFolders(year?: number) {
    return req<CustomsDriveFolder[]>(`/api/inv/customs-drive/folders${year ? `?year=${year}` : ""}`);
  },
  async customsDriveAssign(folderId: number, customsId: number) {
    return req<CustomsDriveFolder>(`/api/inv/customs-drive/folders/${folderId}/assign`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ customs_id: customsId }),
    });
  },
  async customsDriveReview(folderId: number) {
    return req<CustomsDriveFolder>(`/api/inv/customs-drive/folders/${folderId}/review`, { method: "POST" });
  },
  async customsDriveSetDocumentKind(documentId: number, kind: string) {
    return req<CustomsDriveFolder>(`/api/inv/customs-drive/documents/${documentId}/kind`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kind }),
    });
  },
  async customsCheckTasks() {
    return req<CustomsCheckTask[]>("/api/inv/customs-drive/check-tasks");
  },
  async customsCheckCreateTask(body: {
    so_to_khai: string;
    ma_doanh_nghiep?: string;
    so_cmt?: string;
    folder_name?: string;
    phan_luong?: string;
    interval_minutes?: number;
    telegram_notify?: boolean;
    notify_mode?: "always" | "on_change";
  }) {
    return req<CustomsCheckTask>("/api/inv/customs-drive/check-tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async customsCheckAutoSeed() {
    return req<CustomsCheckTask[]>("/api/inv/customs-drive/check-tasks/auto-seed", {
      method: "POST",
    });
  },
  async customsCheckRunTask(taskId: number) {
    return req<{ result: any; task: CustomsCheckTask }>(
      `/api/inv/customs-drive/check-tasks/${taskId}/run`,
      { method: "POST" }
    );
  },
  async customsCheckToggleTask(taskId: number) {
    return req<CustomsCheckTask>(
      `/api/inv/customs-drive/check-tasks/${taskId}/toggle`,
      { method: "POST" }
    );
  },
  async customsCheckToggleMode(taskId: number) {
    return req<CustomsCheckTask>(
      `/api/inv/customs-drive/check-tasks/${taskId}/toggle-mode`,
      { method: "POST" }
    );
  },
  async customsCheckDeleteTask(taskId: number) {
    return req<{ ok: boolean; id: number }>(
      `/api/inv/customs-drive/check-tasks/${taskId}`,
      { method: "DELETE" }
    );
  },
  async customsCheckTaskLogs(taskId: number) {
    return req<CustomsCheckLog[]>(
      `/api/inv/customs-drive/check-tasks/${taskId}/logs`
    );
  },
  async customsPortalLookup(ref: string, so_cmt?: string) {
    return req<any>("/api/inv/customs-drive/lookup-customs-portal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ref, so_cmt }),
    });
  },
  invCustomsFileUrl(id: number) {
    return `/api/inv/customs/${id}/file`;
  },
  invCustomsCostFileUrl(costId: number) {
    return `/api/inv/customs/costs/${costId}/file`;
  },
  async invRecalcCost() {
    return req<{ ok: boolean; pairs: number }>("/api/inv/recalc-cost", { method: "POST" });
  },
  async invHangingValue() {
    return req<{ rows: HangingValueRow[] }>("/api/inv/hanging-value");
  },
  // URL tai ZIP/Excel hang loat (FE mo bang window.open, cookie session tu gui kem)
  invExportUrl(
    kind: "purchase" | "sale" | "issues" | "productions",
    fmt: "zip" | "xlsx",
    params: { tu?: string; den?: string; status_f?: string; ids?: string } = {},
  ) {
    const p = new URLSearchParams();
    if (params.tu) p.set("tu", params.tu);
    if (params.den) p.set("den", params.den);
    if (params.status_f) p.set("status_f", params.status_f);
    if (params.ids) p.set("ids", params.ids);
    return `/api/inv/${kind}/export-${fmt}?${p.toString()}`;
  },
  payrollEmployees() { return req<PayrollEmployee[]>("/api/payroll/employees"); },
  payrollCreateEmployee(body: Omit<PayrollEmployee, "id" | "active">) {
    return req<PayrollEmployee>("/api/payroll/employees", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  payrollPeriods() { return req<PayrollPeriod[]>("/api/payroll/periods"); },
  payrollCreatePeriod(month: string) {
    return req<PayrollPeriod>("/api/payroll/periods", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ month }),
    });
  },
  payrollUpdateLine(periodId: number, lineId: number, body: Record<string, unknown>) {
    return req<PayrollPeriod>(`/api/payroll/periods/${periodId}/lines/${lineId}`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  payrollReview(periodId: number) {
    return req<PayrollPeriod>(`/api/payroll/periods/${periodId}/review`, { method: "POST" });
  },
  payrollLock(periodId: number) {
    return req<PayrollPeriod>(`/api/payroll/periods/${periodId}/lock`, { method: "POST" });
  },
  payrollSyncDrive() {
    return req<{ job_id: number; status: string }>("/api/payroll/sync-drive", { method: "POST" });
  },
  payrollSyncStatus() {
    return req<{ job: null | { id: number; status: string; error: string; started_at: string;
      finished_at: string; stats: { progress?: number; phase?: string; message?: string;
        files?: string[]; imported?: number; summaries?: { filename: string; findings: number; error?: string }[] } } }>("/api/payroll/sync-drive/status");
  },
  payrollImports() { return req<PayrollImportItem[]>("/api/payroll/imports"); },
  payrollImportDetail(id: number) { return req<PayrollImportDetail>(`/api/payroll/imports/${id}`); },
  payrollLatestDraft(importId: number) {
    return req<{ draft: PayrollWorkbookDraft | null }>(`/api/payroll/imports/${importId}/draft`);
  },
  payrollNetTarget(importId: number, body: { row: number; target_net: number; allow_taxable_bonus: boolean }) {
    return req<PayrollNetTargetPlan>(`/api/payroll/imports/${importId}/net-target`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  payrollSaveDraft(importId: number, changes: PayrollWorkbookChange[]) {
    return req<PayrollWorkbookDraft>(`/api/payroll/imports/${importId}/draft`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ changes }),
    });
  },
  payrollReviewDraft(id: number) {
    return req<PayrollWorkbookDraft>(`/api/payroll/drafts/${id}/review`, { method: "POST" });
  },
  payrollUploadDraft(id: number) {
    return req<PayrollWorkbookDraft>(`/api/payroll/drafts/${id}/upload-drive`, { method: "POST" });
  },
  payrollHrSummary(year: number) {
    return req<PayrollHrSummary>(`/api/payroll/hr-summary?year=${year}`);
  },
  payrollForecast(year: number, growthRate = 0) {
    return req<PayrollForecast>(`/api/payroll/forecast?year=${year}&growth_rate=${growthRate}`);
  },
  payrollCreatePayment(body: { employee_id: number; month: string; amount: number;
    status: "prepared" | "completed"; paid_at?: string; bank_name?: string;
    transaction_ref?: string; note?: string }) {
    return req<PayrollPayment>("/api/payroll/payments", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  },
  payrollUploadPaymentEvidence(id: number, file: File) {
    const body = new FormData(); body.append("file", file);
    return req<PayrollPayment>(`/api/payroll/payments/${id}/evidence`, { method: "POST", body });
  },
  payrollPaymentEvidenceUrl(id: number) { return `/api/payroll/payments/${id}/evidence`; },
  payrollCancelPayment(id: number, reason: string) {
    return req<PayrollPayment>(`/api/payroll/payments/${id}/cancel`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason }),
    });
  },
  payrollExportUrl(periodId: number) { return `/api/payroll/periods/${periodId}/export`; },
  trademarks: {
    list() {
      return req<IpTrademark[]>("/api/trademarks");
    },
    getDetail(id: number) {
      return req<IpTrademark>(`/api/trademarks/${id}`);
    },
    sync(query = "APNA:(INUT)", download_logos = true) {
      return req<{
        ok: boolean;
        synced_count: number;
        total_in_db: number;
        message: string;
        items?: IpTrademark[];
      }>("/api/trademarks/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, download_logos }),
      });
    },
    lookupOnline(query: string) {
      return req<{
        ok: boolean;
        query: string;
        total: number;
        items: TrademarkLookupResult[];
      }>("/api/trademarks/lookup-online", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
    },
    getLogoUrl(id: number) {
      return `/api/trademarks/${id}/logo`;
    },
  },
  trademarksList() {
    return req<IpTrademark[]>("/api/trademarks");
  },
  trademarkDetail(id: number) {
    return req<IpTrademark>(`/api/trademarks/${id}`);
  },
  trademarksSync(query = "APNA:(INUT)", download_logos = true) {
    return req<{
      ok: boolean;
      synced_count: number;
      total_in_db: number;
      message: string;
      items?: IpTrademark[];
    }>("/api/trademarks/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, download_logos }),
    });
  },
  trademarksLookupOnline(query: string) {
    return req<{
      ok: boolean;
      query: string;
      total: number;
      items: TrademarkLookupResult[];
    }>("/api/trademarks/lookup-online", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
  },
  // --- Hợp đồng giao khoán & Hồ sơ CTV thợ ngoài ---
  listPieceworkContracts(opts: { q?: string; status_f?: string; contract_type?: string } = {}) {
    const p = new URLSearchParams();
    if (opts.q) p.set("q", opts.q);
    if (opts.status_f) p.set("status_f", opts.status_f);
    if (opts.contract_type) p.set("contract_type", opts.contract_type);
    return req<{ contracts: PieceworkContractItem[]; total: number }>(`/api/piecework/contracts?${p.toString()}`);
  },
  getPieceworkContract(cid: number) {
    return req<PieceworkContractDetail>(`/api/piecework/contracts/${cid}`);
  },
  createPieceworkContract(body: any) {
    return req<{ ok: boolean; id: number; contract_code: string; portal_token: string }>(
      "/api/piecework/contracts",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }
    );
  },
  updatePieceworkContract(cid: number, body: any) {
    return req<{ ok: boolean; id: number; deficiency: PieceworkDeficiency }>(
      `/api/piecework/contracts/${cid}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }
    );
  },
  signInutPieceworkContract(cid: number, body?: { sign_date?: string; cert_id?: string; pin?: string }) {
    return req<{ ok: boolean; doc_id: string; signed_at: string }>(
      `/api/piecework/contracts/${cid}/sign-inut`,
      {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      }
    );
  },
  listPieceworkCertificates() {
    return req<{ certificates: PieceworkCertificateInfo[] }>("/api/piecework/certificates");
  },
  uploadPieceworkDoc(cid: number, file: File, docKind: string) {
    const data = new FormData();
    data.append("file", file);
    data.append("doc_kind", docKind);
    return req<{
      ok: boolean;
      doc_id: string;
      doc_kind: string;
      filename: string;
      deficiency: PieceworkDeficiency;
    }>(`/api/piecework/contracts/${cid}/upload-doc`, {
      method: "POST",
      body: data,
    });
  },
  deletePieceworkDoc(cid: number, docKind: string, docId?: string) {
    const p = new URLSearchParams();
    if (docId) p.set("doc_id", docId);
    return req<{ ok: boolean; doc_kind: string; deficiency: PieceworkDeficiency }>(
      `/api/piecework/contracts/${cid}/docs/${docKind}?${p.toString()}`,
      { method: "DELETE" }
    );
  },
  deletePieceworkContract(cid: number) {
    return req<{ ok: boolean; contract_code: string }>(
      `/api/piecework/contracts/${cid}`,
      { method: "DELETE" }
    );
  },
  validatePieceworkContract(cid: number) {
    return req<{
      ok: boolean;
      contract_code: string;
      worker_name?: string;
      deficiency: PieceworkDeficiency;
      can_pay: boolean;
      status_code: string;
      status_label: string;
      attachments?: PieceworkAttachments;
      worker_signature_data?: string;
      worker_face_photo_data?: string;
    }>(`/api/piecework/contracts/${cid}/validate`, { method: "POST" });
  },
  verifyPieceworkSignature(cid: number) {
    return req<PieceworkSignatureVerifyResult>(`/api/piecework/contracts/${cid}/verify-signature`);
  },
  syncPieceworkContractToDrive(cid: number) {
    return req<{
      ok: boolean;
      message: string;
      quarter: string;
      remote_dest: string;
      drive_link: string;
      files: string[];
      synced_at: string;
    }>(`/api/piecework/contracts/${cid}/sync-drive`, { method: "POST" });
  },
  syncQuarterlyPieceworkToDrive(opts: { year?: number; quarter?: number } = {}) {
    const p = new URLSearchParams();
    if (opts.year) p.set("year", opts.year.toString());
    if (opts.quarter) p.set("quarter", opts.quarter.toString());
    return req<{
      ok: boolean;
      synced_count: number;
      message: string;
      contracts: any[];
    }>(`/api/piecework/sync-quarterly-drive?${p.toString()}`, { method: "POST" });
  },
  listPieceworkContractors(q?: string) {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    const qs = params.toString();
    return req<{ contractors: PieceworkContractorItem[]; total: number }>(
      `/api/piecework/contractors${qs ? `?${qs}` : ""}`
    );
  },
  createPieceworkContractor(body: PieceworkContractorCreatePayload) {
    return req<{ ok: boolean; id: number; code: string; name: string }>(
      "/api/piecework/contractors",
      { method: "POST", body: JSON.stringify(body) }
    );
  },
  getPieceworkContractor(cid: number) {
    return req<PieceworkContractorDetail>(`/api/piecework/contractors/${cid}`);
  },
  updatePieceworkContractor(cid: number, body: Partial<PieceworkContractorCreatePayload>) {
    return req<{ ok: boolean; id: number; name: string }>(
      `/api/piecework/contractors/${cid}`,
      { method: "PATCH", body: JSON.stringify(body) }
    );
  },
  deletePieceworkContractor(cid: number) {
    return req<{ ok: boolean; code: string; name: string }>(
      `/api/piecework/contractors/${cid}`,
      { method: "DELETE" }
    );
  },
  parsePieceworkContractorText(text: string) {
    return req<{
      ok: boolean;
      parsed: {
        name: string;
        id_card: string;
        id_card_date: string;
        id_card_place: string;
        tax_code: string;
        phone: string;
        address: string;
        bank_account: string;
        bank_name: string;
      };
    }>("/api/piecework/contractors/parse-text", {
      method: "POST",
      body: JSON.stringify({ text }),
    });
  },
  getPieceworkContractorTaxSummary(cid: number, year: number = 2026) {
    return req<PieceworkContractorTaxSummary>(
      `/api/piecework/contractors/${cid}/tax-summary?year=${year}`
    );
  },

  // --- Hop dong Ho Kinh Doanh (Ky tay eKYC) ---
  listHkdPartners(q = "") {
    const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}` : "";
    return req<{ items: HkdPartnerItem[]; total: number }>(`/api/hkd/partners${qs}`);
  },
  createHkdPartner(body: HkdPartnerPayload) {
    return req<HkdPartnerItem>("/api/hkd/partners", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  updateHkdPartner(pid: number, body: HkdPartnerPayload) {
    return req<HkdPartnerItem>(`/api/hkd/partners/${pid}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
  },
  deleteHkdPartner(pid: number) {
    return req<{ ok: boolean }>(`/api/hkd/partners/${pid}`, { method: "DELETE" });
  },
  uploadHkdPartnerDoc(pid: number, kind: string, file: File) {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    return req<{ ok: boolean; kind: string; doc_id: string; partner: HkdPartnerItem }>(
      `/api/hkd/partners/${pid}/upload-doc`,
      { method: "POST", body: fd }
    );
  },
  listHkdContracts(params?: { q?: string; status?: string }) {
    const sp = new URLSearchParams();
    if (params?.q?.trim()) sp.set("q", params.q.trim());
    if (params?.status) sp.set("status", params.status);
    const qs = sp.toString();
    return req<{
      items: HkdContractItem[];
      summary: {
        total_contracts: number;
        total_value: number;
        signed_contracts: number;
        completed_contracts: number;
      };
    }>(`/api/hkd/contracts${qs ? `?${qs}` : ""}`);
  },
  getHkdContract(cid: number) {
    return req<HkdContractDetail>(`/api/hkd/contracts/${cid}`);
  },
  createHkdContract(body: HkdContractPayload) {
    return req<HkdContractDetail>("/api/hkd/contracts", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  updateHkdContract(cid: number, body: HkdContractPayload) {
    return req<HkdContractDetail>(`/api/hkd/contracts/${cid}`, {
      method: "PUT",
      body: JSON.stringify(body),
    });
  },
  deleteHkdContract(cid: number) {
    return req<{ ok: boolean }>(`/api/hkd/contracts/${cid}`, { method: "DELETE" });
  },
  uploadHkdContractDoc(cid: number, kind: string, file: File, caption = "") {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("caption", caption);
    fd.append("file", file);
    return req<{ ok: boolean; kind: string; doc_id: string; contract: HkdContractDetail }>(
      `/api/hkd/contracts/${cid}/upload-doc`,
      { method: "POST", body: fd }
    );
  },
  deleteHkdResultPhoto(cid: number, idx: number) {
    return req<{ ok: boolean; contract: HkdContractDetail }>(
      `/api/hkd/contracts/${cid}/result-photos/${idx}`,
      { method: "DELETE" }
    );
  },
  reuseHkdOwnerEkyc(cid: number, body: { stage: "contract" | "acceptance"; signed_at?: string }) {
    return req<{ ok: boolean; contract: HkdContractDetail }>(
      `/api/hkd/contracts/${cid}/reuse-owner-ekyc`,
      { method: "POST", body: JSON.stringify(body) }
    );
  },
  unlockHkdOwnerSign(cid: number, stage: "contract" | "acceptance") {
    return req<{ ok: boolean; contract: HkdContractDetail }>(
      `/api/hkd/contracts/${cid}/unlock-owner`,
      { method: "POST", body: JSON.stringify({ stage }) }
    );
  },
  signHkdContractInut(
    cid: number,
    body: {
      stage: "contract" | "acceptance";
      sign_date?: string;
      decision_sign_date?: string;
      cert_id?: string;
      pin?: string;
      allow_unsigned_owner?: boolean;
      sign_decision?: boolean;
    }
  ) {
    return req<{ ok: boolean; stage: string; signed_at: string; contract: HkdContractDetail }>(
      `/api/hkd/contracts/${cid}/sign-inut`,
      { method: "POST", body: JSON.stringify(body) }
    );
  },
  verifyHkdContractSignatures(cid: number) {
    return req<HkdVerifyResult>(`/api/hkd/contracts/${cid}/verify-signature`);
  },
  syncHkdContractDrive(cid: number) {
    return req<{ ok: boolean; files: string[]; drive_folder: string; drive_link: string }>(
      `/api/hkd/contracts/${cid}/sync-drive`,
      { method: "POST" }
    );
  },

  // --- Doc Tracking (Theo doi luot xem) ---
  async getDocTracking(docPk: number) {
    return req<{
      enabled: boolean;
      note: string;
      milestone_date: string;
      expires_at: string | null;
      document_id: number;
    }>(`/api/documents/${docPk}/tracking`);
  },
  async setDocTracking(
    docPk: number,
    body: { enabled: boolean; note: string; milestone_date: string; expires_days: number | null }
  ) {
    return req<{
      enabled: boolean;
      note: string;
      milestone_date: string;
      expires_at: string | null;
      document_id: number;
    }>(`/api/documents/${docPk}/tracking`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  },
  async listTrackedDocs() {
    return req<
      {
        document_id: number;
        filename: string;
        customer_name: string;
        enabled: boolean;
        note: string;
        milestone_date: string;
        expires_at: string | null;
        total_views: number;
        downloads: number;
        neac_checks: number;
        last_view_at: string | null;
      }[]
    >("/api/doc-views");
  },
  async getDocViews(docPk: number, page = 1, perPage = 50) {
    return req<{
      document_id: number;
      filename: string;
      total: number;
      page: number;
      per_page: number;
      views: {
        id: number;
        action: string;
        ip: string;
        city: string;
        region: string;
        isp: string;
        country_code: string;
        device_type: string;
        source: string;
        notified: boolean;
        created_at: string;
      }[];
    }>(`/api/doc-views/${docPk}?page=${page}&per_page=${perPage}`);
  },
  async listGovRadar(params?: {
    portal?: string;
    category?: string;
    q?: string;
    applies_only?: boolean;
  }) {
    const sp = new URLSearchParams();
    if (params?.portal) sp.set("portal", params.portal);
    if (params?.category) sp.set("category", params.category);
    if (params?.q) sp.set("q", params.q);
    if (params?.applies_only) sp.set("applies_only", "true");
    const qs = sp.toString();
    return req<{
      sources: {
        id: string;
        name: string;
        jurisdiction: string;
        portal_url: string;
        fb_url: string;
        badge: string;
      }[];
      schedule?: {
        scan_interval_days: number;
        reminder_delay_days: number;
        last_scan_at: string | null;
        next_scan_at: string | null;
        pending_3day_reminders: number;
      };
      total: number;
      items: {
        id: number;
        source_key: string;
        source_portal: string;
        source_label: string;
        doc_number: string;
        doc_type: string;
        published_date: string;
        title: string;
        detail_url: string;
        pdf_url: string;
        category: string;
        relevance_score: number;
        applies_to_inut: boolean;
        impact_summary: string;
        matched_keywords: string;
        notified: boolean;
        notify_count: number;
        first_notified_at: string;
        last_notified_at: string;
        acknowledged: boolean;
        created_at: string;
      }[];
    }>(`/api/gov-radar${qs ? `?${qs}` : ""}`);
  },
  async syncGovRadar(notify = true) {
    return req<{
      ok: boolean;
      added: number;
      updated: number;
      total: number;
      notified_count: number;
      reminder_count?: number;
    }>(`/api/gov-radar/sync?notify=${notify ? "true" : "false"}`, {
      method: "POST",
    });
  },
  async verifyGovDoc(query: string) {
    return req<{
      ok: boolean;
      query: string;
      found_in_gov: boolean;
      applies_to_inut: boolean;
      verdict_badge: string;
      verdict_color: string;
      origin: string;
      root_legal_basis: string;
      daklak_equivalent: string;
      inut_action: string;
      matches: {
        doc_number: string;
        title: string;
        source_label: string;
        detail_url: string;
        pdf_url?: string;
        impact_summary: string;
        applies_to_inut: boolean;
      }[];
    }>("/api/gov-radar/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
  },
  async ackGovDoc(docId: number, acknowledged: boolean) {
    return req<{
      id: number;
      doc_number: string;
      acknowledged: boolean;
      notify_count: number;
    }>(`/api/gov-radar/${docId}/ack`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acknowledged }),
    });
  },
  async webAdsOverview(params?: {
    days?: number;
    product_key?: string;
    utm_campaign?: string;
    exclude_bots?: boolean;
  }) {
    const sp = new URLSearchParams();
    if (params?.days) sp.set("days", String(params.days));
    if (params?.product_key) sp.set("product_key", params.product_key);
    if (params?.utm_campaign) sp.set("utm_campaign", params.utm_campaign);
    sp.set("exclude_bots", params?.exclude_bots === false ? "false" : "true");
    const qs = sp.toString();
    return req<WebAdsOverview>(`/api/web-ads/overview${qs ? `?${qs}` : ""}`);
  },
  async webAdsLeads(params?: {
    status?: string;
    product_key?: string;
    utm_campaign?: string;
    q?: string;
    limit?: number;
    offset?: number;
    mask_phone?: boolean;
  }) {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.product_key) sp.set("product_key", params.product_key);
    if (params?.utm_campaign) sp.set("utm_campaign", params.utm_campaign);
    if (params?.q) sp.set("q", params.q);
    if (params?.limit != null) sp.set("limit", String(params.limit));
    if (params?.offset != null) sp.set("offset", String(params.offset));
    if (params?.mask_phone !== undefined) sp.set("mask_phone", params.mask_phone ? "true" : "false");
    const qs = sp.toString();
    return req<WebAdsLeadsResponse>(`/api/web-ads/leads${qs ? `?${qs}` : ""}`);
  },
  async webAdsLeadDetail(leadId: number, maskPhone = false) {
    return req<WebAdsLeadDetail>(
      `/api/web-ads/leads/${leadId}?mask_phone=${maskPhone ? "true" : "false"}`,
    );
  },
  async updateWebAdsLead(leadId: number, payload: WebAdsLeadPatch) {
    return req<WebAdsLead>(`/api/web-ads/leads/${leadId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async deleteWebAdsLead(leadId: number) {
    return req<{ ok: boolean; deleted_id: number }>(`/api/web-ads/leads/${leadId}`, {
      method: "DELETE",
    });
  },
  async createCustomerFromWebLead(leadId: number) {
    return req<WebAdsCreateCustomerResult>(`/api/web-ads/leads/${leadId}/create-customer`, {
      method: "POST",
    });
  },
  async draftQuoteFromWebLead(leadId: number) {
    return req<WebAdsDraftQuote>(`/api/web-ads/leads/${leadId}/draft-quote`, {
      method: "POST",
    });
  },
  async sendWebAdsDailyDigest(days = 1) {
    return req<WebAdsDailyDigestResult>(`/api/web-ads/daily-digest?days=${days}`, {
      method: "POST",
    });
  },

  // --- Drive Ho So Du An (Admin) ---
  async driveListFolders(
    opts: {
      parentId?: number | null;
      customerId?: number | null;
      search?: string;
      archived?: boolean;
      all?: boolean;
    } = {},
  ) {
    const p = new URLSearchParams();
    if (opts.parentId != null) p.set("parent_id", String(opts.parentId));
    if (opts.customerId != null) p.set("customer_id", String(opts.customerId));
    if (opts.search) p.set("search", opts.search);
    if (opts.archived !== undefined) p.set("archived", String(opts.archived));
    if (opts.all) p.set("all", "true");
    const qs = p.toString();
    return req<DriveFolderListResponse>(`/api/drive/folders${qs ? `?${qs}` : ""}`);
  },
  async driveGetTree(opts: { customerId?: number | null; archived?: boolean } = {}) {
    const p = new URLSearchParams();
    if (opts.customerId != null) p.set("customer_id", String(opts.customerId));
    if (opts.archived !== undefined) p.set("archived", String(opts.archived));
    const qs = p.toString();
    return req<{ items: DriveTreeNode[] }>(`/api/drive/tree${qs ? `?${qs}` : ""}`);
  },
  async driveGetFolderTree(folderId: number) {
    return req<DriveTreeNode>(`/api/drive/folders/${folderId}/tree`);
  },
  async driveCreateFolder(payload: DriveFolderCreatePayload) {
    return req<DriveFolderDetail>("/api/drive/folders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveGetFolder(folderId: number) {
    return req<DriveFolderDetail>(`/api/drive/folders/${folderId}`);
  },
  async driveUpdateFolder(folderId: number, payload: DriveFolderUpdatePayload) {
    return req<DriveFolderSummary>(`/api/drive/folders/${folderId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveDeleteFolder(folderId: number) {
    return req<{ ok: boolean; deleted_folder_id: number; removed_items: number; gc_assets: number }>(
      `/api/drive/folders/${folderId}`,
      { method: "DELETE" },
    );
  },
  async driveAttachDocuments(folderId: number, documentIds: number[], sectionTag?: string) {
    return req<{ attached: DriveItem[]; skipped_document_ids: number[]; total_attached: number }>(
      `/api/drive/folders/${folderId}/attach-documents`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          document_ids: documentIds,
          ...(sectionTag ? { section_tag: sectionTag } : {}),
        }),
      },
    );
  },
  async driveUploadFile(
    folderId: number,
    file: File,
    opts: {
      sectionTag?: string;
      note?: string;
      displayName?: string;
      onProgress?: (p: DriveUploadProgress) => void;
    } = {},
  ): Promise<DriveItem> {
    const CHUNK_THRESHOLD = 20 * 1024 * 1024;
    const CHUNK_SIZE = 16 * 1024 * 1024;
    if (file.size > CHUNK_THRESHOLD) {
      const init = await req<{
        upload_id: string;
        chunk_size: number;
        total_chunks: number;
        expires_at: string;
      }>("/api/drive/uploads/init", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          folder_id: folderId,
          filename: file.name,
          file_size: file.size,
          mime_type: file.type || "application/octet-stream",
          chunk_size: CHUNK_SIZE,
          section_tag: opts.sectionTag || "",
          note: opts.note || "",
          display_name: opts.displayName || "",
        }),
      });
      const step = init.chunk_size || CHUNK_SIZE;
      const totalChunks = Math.max(1, Math.ceil(file.size / step));
      let uploaded = 0;
      for (let idx = 0; idx < totalChunks; idx += 1) {
        const start = idx * step;
        const end = Math.min(file.size, start + step);
        const slice = file.slice(start, end);
        await new Promise<void>((resolve, reject) => {
          const xhr = new XMLHttpRequest();
          xhr.open(
            "PUT",
            `/api/drive/uploads/${encodeURIComponent(init.upload_id)}/chunk?index=${idx}`,
          );
          xhr.withCredentials = true;
          xhr.setRequestHeader("Content-Type", "application/octet-stream");
          xhr.upload.onprogress = (ev) => {
            if (!opts.onProgress) return;
            const cur = uploaded + (ev.lengthComputable ? ev.loaded : 0);
            opts.onProgress({
              loaded: Math.min(file.size, cur),
              total: file.size,
              percent: Math.min(99, Math.round((cur / Math.max(1, file.size)) * 100)),
              chunkIndex: idx + 1,
              totalChunks,
            });
          };
          xhr.onload = () => {
            if (xhr.status >= 200 && xhr.status < 300) {
              uploaded = end;
              opts.onProgress?.({
                loaded: uploaded,
                total: file.size,
                percent: Math.min(99, Math.round((uploaded / Math.max(1, file.size)) * 100)),
                chunkIndex: idx + 1,
                totalChunks,
              });
              resolve();
            } else {
              let msg = `Lỗi tải chunk ${idx + 1}/${totalChunks} (${xhr.status})`;
              try {
                const j = JSON.parse(xhr.responseText);
                msg = _detailToMessage(j.detail) ?? msg;
              } catch {
                /* ignore */
              }
              reject(new Error(msg));
            }
          };
          xhr.onerror = () => reject(new Error(`Lỗi mạng khi tải chunk ${idx + 1}/${totalChunks}`));
          xhr.send(slice);
        });
      }
      const item = await req<DriveItem>(
        `/api/drive/uploads/${encodeURIComponent(init.upload_id)}/complete`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            display_name: opts.displayName || "",
            section_tag: opts.sectionTag || "",
            note: opts.note || "",
          }),
        },
      );
      opts.onProgress?.({
        loaded: file.size,
        total: file.size,
        percent: 100,
        chunkIndex: totalChunks,
        totalChunks,
      });
      return item;
    }

    return new Promise<DriveItem>((resolve, reject) => {
      const fd = new FormData();
      fd.append("files", file);
      if (opts.sectionTag) fd.append("section_tag", opts.sectionTag);
      if (opts.note) fd.append("note", opts.note);
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/drive/folders/${folderId}/upload`);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (ev) => {
        if (!opts.onProgress || !ev.lengthComputable) return;
        opts.onProgress({
          loaded: ev.loaded,
          total: ev.total,
          percent: Math.min(99, Math.round((ev.loaded / Math.max(1, ev.total)) * 100)),
        });
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            const parsed = JSON.parse(xhr.responseText) as { items?: DriveItem[] } | DriveItem;
            const created =
              "items" in parsed && Array.isArray(parsed.items) && parsed.items.length > 0
                ? parsed.items[0]
                : (parsed as DriveItem);
            opts.onProgress?.({ loaded: file.size, total: file.size, percent: 100 });
            resolve(created);
          } catch {
            reject(new Error("Phản hồi tải lên không hợp lệ"));
          }
        } else {
          let msg = `Lỗi tải lên (${xhr.status})`;
          try {
            const j = JSON.parse(xhr.responseText);
            msg = _detailToMessage(j.detail) ?? msg;
          } catch {
            /* ignore */
          }
          reject(new Error(msg));
        }
      };
      xhr.onerror = () => reject(new Error("Lỗi kết nối khi tải tệp lên"));
      xhr.send(fd);
    });
  },
  async driveUpdateItem(itemId: number, payload: DriveItemUpdatePayload) {
    return req<DriveItem>(`/api/drive/items/${itemId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveReorderFolder(
    folderId: number,
    payload: { item_ids?: number[]; subfolder_ids?: number[] },
  ) {
    return req<{ ok: boolean }>(`/api/drive/folders/${folderId}/reorder`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveDeleteItem(itemId: number) {
    return req<{ ok: boolean; deleted_item_id: number }>(`/api/drive/items/${itemId}`, {
      method: "DELETE",
    });
  },
  driveItemFileUrl(itemId: number, opts: { download?: boolean; format?: string } = {}) {
    const p = new URLSearchParams();
    if (opts.download) p.set("download", "1");
    if (opts.format) p.set("format", opts.format);
    const qs = p.toString();
    return `/api/drive/items/${itemId}/file${qs ? `?${qs}` : ""}`;
  },
  driveItemThumbUrl(itemId: number) {
    return `/api/drive/items/${itemId}/thumb`;
  },
  driveFolderZipUrl(folderId: number) {
    return `/api/drive/folders/${folderId}/download.zip`;
  },
  async driveListShares(folderId: number) {
    return req<{ items: DriveShare[] }>(`/api/drive/folders/${folderId}/shares`);
  },
  async driveCreateShare(folderId: number, payload: DriveShareCreatePayload) {
    return req<DriveShare>(`/api/drive/folders/${folderId}/shares`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveUpdateShare(shareId: number, payload: DriveShareUpdatePayload) {
    return req<DriveShare>(`/api/drive/shares/${shareId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async driveRevokeShare(shareId: number) {
    return req<{ ok: boolean; id: number; revoked: boolean }>(`/api/drive/shares/${shareId}`, {
      method: "DELETE",
    });
  },
  driveShareQrUrl(shareId: number) {
    return `/api/drive/shares/${shareId}/qr.svg`;
  },
  async driveAccessLogs(
    folderId: number,
    opts: { page?: number; pageSize?: number; shareId?: number; action?: string } = {},
  ) {
    const p = new URLSearchParams();
    p.set("page", String(opts.page ?? 1));
    p.set("page_size", String(opts.pageSize ?? 50));
    if (opts.shareId != null) p.set("share_id", String(opts.shareId));
    if (opts.action) p.set("action", opts.action);
    return req<DriveAccessLogResponse>(
      `/api/drive/folders/${folderId}/access-logs?${p.toString()}`,
    );
  },
  driveAccessLogsCsvUrl(folderId: number, shareId?: number) {
    const p = new URLSearchParams({ format: "csv" });
    if (shareId != null) p.set("share_id", String(shareId));
    return `/api/drive/folders/${folderId}/access-logs?${p.toString()}`;
  },

  // --- Drive Cong Khai (Khach Hang /d/:token) ---
  async publicDriveGet(token: string) {
    return reqDrive<DrivePublicResponse>(`/api/public/drive/${encodeURIComponent(token)}`);
  },
  async publicDriveUnlock(token: string, passcode: string) {
    return reqDrive<{ ok: boolean; unlocked: boolean }>(
      `/api/public/drive/${encodeURIComponent(token)}/unlock`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode }),
      },
    );
  },
  async publicDriveSubfolder(token: string, subId: number) {
    return reqDrive<DrivePublicUnlockedResponse>(
      `/api/public/drive/${encodeURIComponent(token)}/folders/${subId}`,
    );
  },
  async publicDriveAlbum(token: string, subfolderId?: number | null) {
    const qs = subfolderId != null ? `?subfolder_id=${subfolderId}` : "";
    return reqDrive<DrivePublicAlbumResponse>(
      `/api/public/drive/${encodeURIComponent(token)}/album${qs}`,
    );
  },
  publicDriveItemViewUrl(token: string, itemId: number, format?: string, preload?: boolean) {
    const params = new URLSearchParams();
    if (format) params.set("format", format);
    if (preload) params.set("preload", "1");
    const qs = params.toString();
    return `/api/public/drive/${encodeURIComponent(token)}/items/${itemId}/view${qs ? `?${qs}` : ""}`;
  },
  publicDriveItemThumbUrl(token: string, itemId: number, size: "sm" | "md" = "sm") {
    const qs = size === "md" ? "?size=md" : "";
    return `/api/public/drive/${encodeURIComponent(token)}/items/${itemId}/thumb${qs}`;
  },
  publicDriveItemDownloadUrl(token: string, itemId: number) {
    return `/api/public/drive/${encodeURIComponent(token)}/items/${itemId}/download`;
  },
  async publicDriveVerifyNeac(token: string, itemId: number) {
    return reqDrive<DriveNeacVerifyResponse>(
      `/api/public/drive/${encodeURIComponent(token)}/items/${itemId}/verify-neac`,
    );
  },
  publicDriveZipUrl(token: string, subfolderId?: number | null) {
    const qs = subfolderId != null ? `?subfolder_id=${subfolderId}` : "";
    return `/api/public/drive/${encodeURIComponent(token)}/download.zip${qs}`;
  },
  async publicDriveTelemetry(token: string, payload: Record<string, unknown>) {
    return reqDrive<{ ok: boolean; next_nonce?: string }>(
      `/api/public/drive/${encodeURIComponent(token)}/telemetry`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    );
  },

  // --- In A4 Brother ---
  async printDocumentA4(
    docPk: number,
    options: {
      duplex?: "simplex" | "long" | "short" | "duplexlong" | "duplexshort";
      copies?: number;
      paper_size?: "A4" | "A5" | "A6" | "B5" | "Letter" | "Legal";
      page_range?: string | null;
      prefer_signed?: boolean;
    } = {},
  ) {
    return req<{
      ok?: boolean;
      success?: boolean;
      message?: string;
      job_id?: number;
      printer_name?: string;
    }>(`/api/brother/print-document/${docPk}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(options),
    });
  },

  // --- May scan tu xa (AArch64 Remote Scanner) ---
  async scannerStatus() {
    return req<ScannerStatusResponse>("/api/scanner/status");
  },
  async scannerGetConfig() {
    return req<ScannerConfig>("/api/scanner/config");
  },
  async scannerUpdateConfig(payload: ScannerConfigUpdate) {
    return req<ScannerConfig>("/api/scanner/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async scannerStartJob(payload: ScannerJobStartPayload) {
    return req<ScannerJobStartResponse>("/api/scanner/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  async scannerGetJob(jobId: string) {
    return req<ScannerSessionState>(
      `/api/scanner/jobs/${encodeURIComponent(jobId)}`,
    );
  },
  async scannerCancelJob(jobId: string) {
    return req<ScannerCancelResponse>(
      `/api/scanner/jobs/${encodeURIComponent(jobId)}/cancel`,
      { method: "POST" },
    );
  },
  async scannerGetSession(sessionId: string) {
    return req<ScannerSessionState>(
      `/api/scanner/sessions/${encodeURIComponent(sessionId)}`,
    );
  },
  async scannerPatchPages(sessionId: string, payload: ScannerPatchPagesPayload) {
    return req<ScannerSessionState>(
      `/api/scanner/sessions/${encodeURIComponent(sessionId)}/pages`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    );
  },
  async scannerOcrTitle(sessionId: string) {
    return req<ScannerSessionState>(
      `/api/scanner/sessions/${encodeURIComponent(sessionId)}/ocr-title`,
      { method: "POST" },
    );
  },
  async scannerSaveSession(sessionId: string, payload: ScannerSavePayload) {
    return req<ScannerSaveResponse>(
      `/api/scanner/sessions/${encodeURIComponent(sessionId)}/save`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    );
  },
  async scannerDeleteSession(sessionId: string) {
    return req<{ ok: boolean }>(
      `/api/scanner/sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    );
  },
};

// --- Kieu du lieu ton kho ---
export interface InvWarehouse {
  id: number;
  code: string;
  name: string;
}

export interface InvItem {
  id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  note: string;
  active: boolean;
  product_id: number | null;
}

// --- To khai nhap khau (customs) ---
export interface InvCustomsLine {
  id: number;
  stt: number;
  ma_hs: string;
  mo_ta: string;
  so_luong: number;
  dvt: string;
  don_gia_nt: number;
  tri_gia_nt: number;
  tri_gia_tinh_thue: number;
  thue_suat_nk: number;
  tien_thue_nk: number;
  thue_suat_vat: number;
  tien_thue_vat: number;
  item_id: number | null;
  item_ma_hang: string;
  item_ten: string;
  warehouse_id: number | null;
  warehouse_code: string;
  match_kind: string;
  gia_von: number;
  suggestions: { item_id: number; ma_hang: string; ten: string; dvt: string; score?: number; reason?: string }[];
}

export interface InvCustomsCost {
  id: number;
  loai: string;
  ten: string;
  so_tien: number;
  ghi_chu: string;
  doc_url: string;
}

export interface InvCustomsDecl {
  id: number;
  so_to_khai: string;
  ngay_dang_ky: string;
  ma_loai_hinh: string;
  phan_luong: string;
  co_quan_hq: string;
  nguoi_xk: string;
  nuoc_xk: string;
  so_van_don: string;
  so_hoa_don: string;
  ngay_hoa_don: string;
  phuong_thuc_tt: string;
  incoterm: string;
  nguyen_te: string;
  tri_gia_nt: number;
  phi_ship_nt: number;
  ti_gia: number;
  tri_gia_tinh_thue: number;
  tong_thue_nk: number;
  tong_thue_vat: number;
  status: string;
  note: string;
  created_at: string;
  doc_url: string;
  tong_costs: number;
  lines: InvCustomsLine[];
  costs: InvCustomsCost[];
}

export interface CustomsDriveDocument {
  id: number; name: string; path: string; kind: string; mime_type: string;
  size: number; parse_error: string; file_url: string; kind_manual?: boolean;
}

export interface CustomsDriveFolder {
  id: number; year: number; drive_folder_id: string; name: string; path: string;
  drive_url: string; customs_id: number | null; link_status: string;
  dossier_status: string; match_reason: string;
  checklist: Record<string, { state: string }>;
  findings: { level: string; code: string; message: string }[];
  synced_at: string; documents: CustomsDriveDocument[];
}

export interface CustomsDriveSource {
  id: number; year: number; folder_id: string; enabled: boolean; last_synced_at: string;
}

export interface CustomsKhoanNop {
  noi_dung: string;
  so_tien: number;
  ma_chuong: string;
  ma_ndkt: string;
  phan_loai: string;
}

export interface CustomsMt103 {
  ngay: string;
  nguyen_te: string;
  so_tien_nt: number;
  remittance: string;
  beneficiary: string;
}

export type CustomsParseInfo =
  | { kind: "giay_nop_tien"; khoan_nop: CustomsKhoanNop[]; vat_paid: CustomsKhoanNop[] }
  | { kind: "mt103"; mt103: CustomsMt103 };

export interface StockRow {
  item_id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  warehouse_id: number;
  warehouse_code: string;
  ton: number;
  don_gia_bq: number;
  gia_tri: number;
  kha_dung: number | null;
  nhap_cuoi: string;
}

export interface StockReport {
  rows: StockRow[];
  tong_gia_tri: number;
  ngay: string | null;
}

export interface StockCardRow {
  id: number;
  ngay: string;
  loai: string;
  loai_label: string;
  nhap: number;
  xuat: number;
  don_gia: number;
  gia_tri: number;
  ton: number;
  ton_gia_tri: number;
  ref_type: string;
  ref_id: number | null;
  lot_number?: string;
  serial_numbers?: string;
}

export interface ItemFlowDoc {
  kind: string;
  id: number | null;
  label: string;
  status: string;
}

export interface ItemFlowStep {
  ngay: string;
  loai: string;
  loai_label: string;
  warehouse_code: string;
  so_luong: number;
  gia_tri: number;
  so_du: number;
  doc: ItemFlowDoc | null;
  flow_to: { ma_hang: string; ten: string; so_luong: number }[] | null;
}

export interface ItemFlowStuck {
  kind: string;
  id: number;
  label: string;
  ngay: string;
  so_luong: number;
  warehouse_code: string;
}

export interface ItemFlow {
  item: { id: number; ma_hang: string; ten: string; dvt: string };
  ton: { warehouse_code: string; ton: number; gia_tri: number }[];
  steps: ItemFlowStep[];
  stuck: ItemFlowStuck[];
}

export interface OpeningImportResult {
  dry_run: boolean;
  tong: { so_ma: number; so_dong: number; so_ma_ton: number; tong_sl: number; tong_gia_tri: number };
  warnings: { code: string; msg: string }[];
  preview: { ma_hang: string; ten: string; dvt: string; kho: string; so_luong: number; gia_tri: number; don_gia: number }[];
  applied: { items_new: number; items_total: number; moves: number } | null;
}

export interface BangKeRow {
  so_hd: string;
  ngay: string;
  ten_ban: string;
  gia_tri: number;
  purchase_id?: number;
  purchase_gia_tri?: number;
}

export interface BangKeResult {
  khop: BangKeRow[];
  lech_tien: BangKeRow[];
  thieu_file: BangKeRow[];
  ngoai_bang_ke: BangKeRow[];
}

export interface InvPurchaseLine {
  id: number;
  stt: number;
  ten_raw: string;
  dvt: string;
  so_luong: number;
  don_gia: number;
  thanh_tien: number;
  thue_suat: number;
  item_id: number | null;
  item_ma_hang: string;
  item_ten: string;
  warehouse_id: number | null;
  match_kind: string;
  confidence: number;
  warnings: { code: string; msg: string }[];
  suggestions: { item_id: number; ma_hang: string; ten: string; dvt: string; score?: number; reason?: string }[];
}

export interface InvPurchase {
  id: number;
  so_hd: string;
  ky_hieu: string;
  mst_ban: string;
  ten_ban: string;
  ngay: string;
  tong_truoc_thue: number;
  tong_thue: number;
  tong_tien: number;
  source: string;
  status: string;
  loai: string; // hang_hoa | dich_vu
  confidence: number;
  warnings: { code: string; msg: string }[];
  dup_of: number | null;
  created_at: string;
  doc_url: string;
  lines: InvPurchaseLine[];
}

export interface InvSaleLine {
  id: number;
  stt: number;
  ten_raw: string;
  dvt: string;
  so_luong: number;
  don_gia_ban: number;
  thanh_tien: number;
  thue_suat: number;
  thue_kct: boolean;
  item_id: number | null;
  item_ma_hang: string;
  item_ten: string;
  warehouse_id: number | null;
  match_kind: string;
  line_class: string; // inut | camera | phan_mem | other
  fulfil_kind: string; // ton | sx | doanh_thu | none
  confidence: number;
  warnings: { code: string; msg: string }[];
  suggestions: { item_id: number; ma_hang: string; ten: string; dvt: string; score?: number; reason?: string }[];
  ton_hien_co: number;
  kha_dung_tai_ngay: number;
  de_xuat: string;
  warn_am_kho: boolean;
  lech_dong: boolean;
}

export interface InvSale {
  id: number;
  so_hd: string;
  ky_hieu: string;
  mst_mua: string;
  ten_mua: string;
  customer_id: number | null;
  ngay: string;
  tong_truoc_thue: number;
  tong_thue: number;
  tong_tien: number;
  source: string;
  status: string; // draft | reviewed | void
  is_dieu_chinh: boolean;
  dc_ref: string;
  confidence: number;
  warnings: { code: string; msg: string }[];
  dup_of: number | null;
  created_at: string;
  doc_url: string;
  lines: InvSaleLine[];
  fulfil_status: string; // du | mot_phan | chua | na
  fulfil_note: string[];
  ln_truoc_nc: number | null;
  nhan_cong_uoc: number;
  ln_sau_nc: number | null;
  ln_uoc: boolean;
}

export interface TaxSyncResult {
  mua_cong: number;
  mua_he_thong: number;
  ban_cong: number;
  ban_he_thong: number;
  missing_mua: {
    ngay: string;
    so_hd: number | string;
    ky_hieu: string;
    ten_ban: string;
    mst_ban: string;
    tong_tien: number;
    co_ma: boolean;
  }[];
  missing_ban: {
    ngay: string;
    so_hd: number | string;
    ky_hieu: string;
    ten_mua: string;
    tong_tien: number;
  }[];
  mismatch_mua?: {
    ngay: string;
    so_hd: number | string;
    ky_hieu: string;
    ten_ban: string;
    mst_ban: string;
    tien_he_thong: number;
    tien_cong_thue: number;
    lech: number;
  }[];
  orphan_mua?: {
    ngay: string;
    so_hd: number | string;
    ten_ban: string;
    mst_ban: string;
    tong_tien: number;
    source: string;
    status: string;
  }[];
  orphan_ban?: {
    ngay: string;
    so_hd: number | string;
    ky_hieu: string;
    ten_mua: string;
    tong_tien: number;
    status: string;
  }[];
  import?: { imported: number; skipped: number; errors: number };
}

export interface AppSettings {
  ai_enabled: boolean;
  ai_base_url: string;
  ai_api_key_set: boolean;
  ai_model: string;
  ai_max_tokens: number;
  ai_timeout: number;
  training_rate_limit_per_minute: number;
  training_rate_window_seconds: number;
  public_training_rate_limit: number;
  public_training_rate_window_seconds: number;
  nas_enabled: boolean;
  nas_host: string;
  nas_share: string;
  nas_user: string;
  nas_password_set: boolean;
  nas_base_path: string;
  nas_timeout: number;
  ihoadon_enabled: boolean;
  ihoadon_base_url: string;
  ihoadon_tax_code: string;
  ihoadon_username: string;
  ihoadon_password_set: boolean;
  ihoadon_timeout: number;
  smtp_host: string;
  smtp_port: number;
  smtp_username: string;
  smtp_password_set: boolean;
  smtp_from: string;
  smtp_to: string;
}

export interface JobRun {
  id: number;
  kind: string;
  status: "running" | "success" | "failed" | "needs_action";
  period_from: string;
  period_to: string;
  stats: Record<string, unknown>;
  error: string;
  needs_action: boolean;
  started_at: string;
  finished_at: string | null;
}

export interface TaxReport {
  id: number;
  ky: string;
  tu: string;
  den: string;
  version: number;
  status: "draft" | "locked";
  snapshot: Record<string, number>;
  warnings: { level: string; message: string; invoice_id?: number }[];
  created_by: string;
  updated_at: string;
}

export interface OperationsDashboard {
  purchases: number;
  purchase_drafts: number;
  sales: number;
  sale_drafts: number;
  documents: { missing: number; renderable: number; source_only: number; ready: number };
  document_queue: {
    kind: "purchase" | "sale";
    id: number;
    state: "missing" | "renderable" | "source_only";
    ngay: string;
    so_hd: string;
    partner: string;
    status: string;
  }[];
  latest_sync: JobRun | null;
  latest_report: TaxReport | null;
}

export interface IhoadonDashboard {
  connected: boolean;
  account_name: string;
  tax_code: string;
  total: number;
  draft: number;
  issued: number;
  waiting: number;
  web_url: string;
}

export interface IhoadonDraft {
  id: string;
  other_id: string | null;
  customer_name: string;
  buyer_tax_code: string;
  total_payment: number;
  created_at: string;
  template_code: string;
  invoice_series: string;
  status: string;
}

export interface IhoadonDraftCreate {
  customer_name: string;
  buyer_tax_code: string;
  buyer_name: string;
  buyer_email: string;
  buyer_address: string;
  payment_method_name: string;
  note: string;
  lines: SaleDraftLine[];
}

export interface IhoadonDraftDelivery extends IhoadonDraftCreate {
  expected_issue_date: string;
  share_days: number;
}

export interface IhoadonDraftDeliveryResult {
  draft_id: string;
  status: string;
  template_code: string;
  invoice_series: string;
  document_id: number;
  customer_id: number | null;
  share_token: string;
  share_url: string;
  share_expires_at: string;
  zip_url: string;
  zip_filename: string;
  web_url: string;
  stock_warnings: string[];
}

export interface IhoadonDraftSyncResult {
  document_id: number;
  customer_id: number;
  share_url: string;
  synced_at: string;
  checks: Record<"customer_name" | "buyer_tax_code" | "buyer_address" | "total_payment_in_word", boolean>;
}

export interface SaleDraftLine {
  ma_hang: string;
  ten: string;
  dvt: string;
  so_luong: number;
  don_gia: number;
  thanh_tien: number;
  vat_name: string;
  tien_thue?: number | null;
  is_dich_vu: boolean;
}

export interface SuggestedInvoiceLine {
  ten: string;
  so_luong: number;
  dvt: string;
  don_gia: number;
  ly_do: string;
  match?: { item_id: number; ma_hang: string; ten: string; dvt: string; kind: string };
}

export interface InvSaleSummary {
  so_hd_count: number;
  dt_phan_mem: number;
  dt_hang_hoa: number;
  doanh_thu_truoc_thue: number;
  ln_truoc_nc: number;
  ln_sau_nc: number;
  ti_suat_ln: number;
  co_uoc_tinh: boolean;
}

export interface InvIssueLine {
  id: number;
  item_id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  warehouse_id: number;
  warehouse_code: string;
  so_luong: number;
  don_gia_ban: number;
  thanh_tien_ban: number;
  gia_von: number;
  gia_von_uoc: number;
  don_gia_von_uoc: number;
}

// Muc dich xuat kho -> dinh khoan goi y (dong bo backend inventory.DINH_KHOAN_XUAT)
export type MucDichXuat = "ban" | "san_xuat" | "noi_bo" | "dieu_chuyen" | "huy";
export const MUC_DICH_XUAT: Record<MucDichXuat, { label: string; no: string; co: string }> = {
  ban: { label: "Bán hàng", no: "632", co: "156" },
  san_xuat: { label: "Xuất cho sản xuất", no: "621", co: "152" },
  noi_bo: { label: "Sử dụng nội bộ", no: "642", co: "152" },
  dieu_chuyen: { label: "Điều chuyển kho", no: "156", co: "156" },
  huy: { label: "Xuất huỷ/thanh lý", no: "811", co: "152" },
};

export interface InvIssue {
  id: number;
  so_ct: string;
  ngay: string;
  customer_id: number | null;
  customer_name: string;
  muc_dich: MucDichXuat;
  ly_do: string;
  nguoi_nhan: string;
  bo_phan: string;
  tk_no: string;
  tk_co: string;
  tong_gia_von: number;
  tong_gia_von_uoc: number;
  note: string;
  status: string;
  created_at: string;
  lines: InvIssueLine[];
}

export interface InvProductionLine {
  id: number;
  chieu: string;
  item_id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  warehouse_id: number;
  so_luong: number;
  don_gia_tam: number;
  gia_tri: number;
  gia_tri_uoc: number;
  so_luong_dinh_muc: number | null;
  gia_tri_dinh_muc: number | null;
  lot_number?: string;
  serial_numbers?: string;
  note: string;
  orig_item_id: number | null;
}

export interface InvProduction {
  id: number;
  so_ct: string;
  ngay: string;
  note: string;
  description: string;
  status: string;
  recipe_id: number | null;
  cp_nhan_cong: number;
  cp_sxc: number;
  tong_gia_thanh: number;
  tong_gia_thanh_uoc: number;
  gia_thanh_dv_uoc: number;
  gia_ban_du_kien: number;
  sale_id: number | null;
  lot_number?: string;
  serial_numbers?: string;
  mfg_date?: string;
  exp_date?: string;
  am_kho_override?: boolean;
  created_at: string;
  lines: InvProductionLine[];
}

export interface ShortageCheckLineIn {
  item_id: number;
  so_luong: number;
  warehouse_id?: number;
}

export interface ShortageCheckIn {
  recipe_id?: number;
  output_item_id?: number;
  output_qty?: number;
  warehouse_id?: number;
  ngay?: string;
  lines?: ShortageCheckLineIn[];
}

export interface ShortageItemOut {
  item_id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  warehouse_id: number;
  warehouse_code: string;
  required_qty: number;
  available_qty: number;
  shortage_qty: number;
  is_shortage: boolean;
  warning_level: string; // "ok" | "amber" | "red"
}

export interface ShortageCheckOut {
  has_shortage: boolean;
  can_produce: boolean;
  items: ShortageItemOut[];
}

export interface TraceabilityOutputItemOut {
  id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  qty: number;
  warehouse_id: number;
  warehouse_code: string;
}

export interface TraceabilityConsumedMaterialOut {
  item_id: number;
  ma_hang: string;
  ten: string;
  dvt: string;
  so_luong: number;
  lot_number: string;
  batch_no: string;
  serial_numbers: string[];
  warehouse_id: number;
  warehouse_code: string;
}

export interface TraceabilityRecordOut {
  production_id: number;
  so_ct: string;
  ngay: string;
  status: string;
  batch_no: string;
  lot_number: string;
  serial_numbers: string[];
  mfg_date: string;
  exp_date: string;
  output_item: TraceabilityOutputItemOut | null;
  consumed_materials: TraceabilityConsumedMaterialOut[];
}

export interface TraceabilityResponseOut {
  records: TraceabilityRecordOut[];
}

export interface InvRecipe {
  id: number;
  name: string;
  output_item_id: number;
  output_ten: string;
  output_qty: number;
  description: string;
  tong_gia_tri: number;
  gia_thanh_dv: number;
  thieu_gia: boolean;
  lines: {
    item_id: number;
    ma_hang: string;
    ten: string;
    dvt: string;
    warehouse_id: number;
    so_luong: number;
    don_gia_bq?: number;
    gia_tri?: number;
  }[];
}

export interface HangingValueRow {
  item_id: number;
  ma_hang: string;
  ten: string;
  warehouse_code: string;
  ton: number;
  gia_tri: number;
}

export interface SuggestBomResult {
  components: {
    ten: string;
    so_luong: number;
    ly_do: string;
    match: {
      item_id: number; ma_hang: string; ten: string; dvt: string; score: number;
      warehouse_id: number | null;
    } | null;
    dvt: string;
    don_gia_bq: number;
    thue_suat_est: number;
    kha_dung_tai_ngay: number;
  }[];
  cost_est: number | null;
  margin_est: number | null;
  note: string;
  totals: {
    cost_pretax: number;
    cost_with_tax: number;
    unmatched_count: number;
    suggested_price_low: number;
    suggested_price_high: number;
    actual_gia_ban: number;
    actual_margin_pct: number | null;
  };
}

export interface PymidCatalogItem {
  id: number; code: string; name: string; unit: string; source_price: number;
  category: "hardware" | "software"; level: number | null; valid_from: string;
  net_price: number; tax_amount: number; gross_price: number;
  vat_rate: number | null; vat_label: string; tax_treatment: "taxable" | "exempt";
}

export interface PymidCatalog {
  policy: { code: string; vat_rate: number; label: string; valid_to: string };
  items: PymidCatalogItem[];
}

export interface PymidStaffAccount {
  id: number;
  username: string;
  display_name: string;
  role: "pymid_staff";
}

export interface PymidOrderLine {
  name: string; unit: string; quantity: number; tax_treatment: "taxable" | "exempt";
  vat_rate: number | null; vat_label: string; net_amount: number; tax_amount: number; gross_amount: number;
}

export interface PymidOrderItem extends PymidCatalogItem {
  product_id: number;
  quantity: number;
  net_amount: number;
  tax_amount: number;
  gross_amount: number;
}

export interface PymidOrder {
  id: number; customer_id: number; level: number; status: string; document_date: string;
  customer_reference: string; note: string; policy_code: string; items: PymidOrderItem[];
  invoice_lines: PymidOrderLine[]; total_net: number; total_tax: number; total_gross: number;
  created_at: string; updated_at: string;
}

export interface EmailSyncSettings {
  enabled: boolean;
  mode: "rest_api" | "imap";
  // REST API OAuth
  client_id: string;
  has_client_secret: boolean;
  has_refresh_token: boolean;
  accounts_url: string;
  mail_api_url: string;
  // IMAP
  server: string;
  port: number;
  username: string;
  has_password: boolean;
  mailbox: string;
  days: number;
}

export interface EmailSyncTestResult {
  ok: boolean;
  message: string;
  mailbox?: string;
  total_emails?: number;
  account_name?: string;
  account_id?: string;
  refresh_token?: string;
}

export interface EmailSyncJobRun {
  id: number;
  kind: string;
  status: "running" | "success" | "needs_action" | "failed";
  started_at: string | null;
  finished_at: string | null;
  needs_action: boolean;
  error: string;
  stats: {
    emails_scanned?: number;
    attachments_found?: number;
    pdf_attached_to_existing?: number;
    created_new_draft?: number;
    skipped_existing?: number;
    errors?: number;
    details?: string[];
  };
}

// SPX Express Logistics Integration
export interface SpxSettings {
  spx_username: string;
  spx_password: string;
  spx_shop_id: string;
  spx_api_token: string;
  spx_cookies: string;
  spx_sender_name: string;
  spx_sender_phone: string;
  spx_sender_address: string;
  spx_sender_province: string;
  spx_sender_district: string;
  spx_sender_ward: string;
}

export interface SpxOrder {
  id: number;
  tracking_no: string;
  order_code: string;
  recipient_name: string;
  recipient_phone: string;
  recipient_address: string;
  province: string;
  district: string;
  ward: string;
  cod_amount: number;
  weight_gram: number;
  length_cm: number;
  width_cm: number;
  height_cm: number;
  item_description: string;
  note: string;
  payer: string;
  status: "ready_to_ship" | "picking" | "delivering" | "delivered" | "cancelled";
  shipping_fee: number;
  label_doc_id: string;
  sender_name: string;
  sender_phone: string;
  sender_address: string;
  is_printed: boolean;
  printed_at: string;
  created_at: string;
  updated_at: string;
}

export interface SpxOrderCreatePayload {
  recipient_name: string;
  recipient_phone: string;
  recipient_address: string;
  province?: string;
  district?: string;
  ward?: string;
  cod_amount?: number;
  weight_gram?: number;
  length_cm?: number;
  width_cm?: number;
  height_cm?: number;
  item_description?: string;
  note?: string;
  payer?: string;
  order_code?: string;
  sender_name?: string;
  sender_phone?: string;
  sender_address?: string;
}

export interface SpxOrderListResponse {
  items: SpxOrder[];
  total: number;
  unprinted_count?: number;
  printed_count?: number;
}

export interface SpxStatsResponse {
  total: number;
  unprinted: number;
  printed: number;
}

export async function fetchSpxSettings(): Promise<SpxSettings> {
  const res = await fetch("/api/spx/settings", { credentials: "include" });
  if (!res.ok) throw new Error("Không thể tải cấu hình SPX Express");
  return res.json();
}

export async function saveSpxSettings(payload: Partial<SpxSettings>): Promise<SpxSettings> {
  const res = await fetch("/api/spx/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi lưu cấu hình" }));
    throw new Error(err.detail || "Không thể lưu cấu hình SPX Express");
  }
  return res.json();
}

export async function testSpxConnection(payload: {
  username?: string;
  password?: string;
  shop_id?: string;
  api_token?: string;
  cookies?: string;
}): Promise<{ success: boolean; message: string; user_info?: any }> {
  const res = await fetch("/api/spx/test-connection", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  return res.json();
}

export async function fetchSpxStats(): Promise<SpxStatsResponse> {
  const res = await fetch("/api/spx/stats", { credentials: "include" });
  if (!res.ok) return { total: 0, unprinted: 0, printed: 0 };
  return res.json();
}

export async function quickPrintSpxOrder(payload: {
  tracking_no: string;
  printer_name?: string;
  host?: string;
  print_remote?: boolean;
}): Promise<{ success: boolean; message: string; tracking_no: string; is_printed: boolean; printed_at: string }> {
  const res = await fetch("/api/spx/quick-print", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi in nhanh" }));
    throw new Error(err.detail || "Không thể thực hiện in nhanh đơn SPX");
  }
  return res.json();
}

export async function printCustomShippingLabel(payload: {
  code: string;
  recipient_name: string;
  recipient_phone: string;
  recipient_address: string;
  item_desc?: string;
  note?: string;
  sender_name?: string;
  sender_phone?: string;
  sender_address?: string;
  printer_name?: string;
  host?: string;
  print_remote?: boolean;
}): Promise<{ success: boolean; message: string; code: string; tracking_no: string; label_doc_id: string; is_printed: boolean }> {
  const res = await fetch("/api/spx/custom-label/print", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi in tem giao hàng" }));
    throw new Error(err.detail || "Không thể in tem giao hàng");
  }
  return res.json();
}

export async function syncSpxOrders(payload: {
  raw_text?: string;
  from_date?: string;
  to_date?: string;
}): Promise<{ success: boolean; message: string; total_synced: number; tracking_numbers: string[] }> {
  const res = await fetch("/api/spx/sync-orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi đồng bộ" }));
    throw new Error(err.detail || "Không thể đồng bộ danh sách đơn SPX");
  }
  return res.json();
}

export async function batchPrintSpxOrders(payload: {
  tracking_numbers?: string[];
  from_date?: string;
  to_date?: string;
  printer_name?: string;
  host?: string;
}): Promise<{ success: boolean; message: string; total_printed: number; tracking_numbers: string[]; errors?: string[] }> {
  const res = await fetch("/api/spx/batch-print", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi in hàng loạt" }));
    throw new Error(err.detail || "Không thể in hàng loạt đơn SPX");
  }
  return res.json();
}

export async function markSpxOrderPrinted(trackingNo: string, isPrinted: boolean = true): Promise<SpxOrder> {
  const endpoint = isPrinted ? "mark-printed" : "mark-unprinted";
  const res = await fetch(`/api/spx/orders/${encodeURIComponent(trackingNo)}/${endpoint}`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) throw new Error("Không thể cập nhật trạng thái in");
  return res.json();
}

export async function createSpxOrder(payload: SpxOrderCreatePayload): Promise<SpxOrder> {
  const res = await fetch("/api/spx/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi tạo vận đơn" }));
    throw new Error(err.detail || "Không thể tạo vận đơn SPX");
  }
  return res.json();
}

export async function fetchSpxOrders(params?: {
  status?: string;
  is_printed?: boolean;
  from_date?: string;
  to_date?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<SpxOrderListResponse> {
  const q = new URLSearchParams();
  if (params?.status) q.set("status", params.status);
  if (params?.is_printed !== undefined) q.set("is_printed", String(params.is_printed));
  if (params?.from_date) q.set("from_date", params.from_date);
  if (params?.to_date) q.set("to_date", params.to_date);
  if (params?.search) q.set("search", params.search);
  if (params?.limit) q.set("limit", String(params.limit));
  if (params?.offset) q.set("offset", String(params.offset));

  const res = await fetch(`/api/spx/orders?${q.toString()}`, { credentials: "include" });
  if (!res.ok) throw new Error("Không thể tải danh sách vận đơn SPX");
  return res.json();
}

export async function getSpxOrder(trackingNo: string): Promise<SpxOrder> {
  const res = await fetch(`/api/spx/orders/${encodeURIComponent(trackingNo)}`, { credentials: "include" });
  if (!res.ok) throw new Error("Không thể tải thông tin vận đơn");
  return res.json();
}

export async function cancelSpxOrder(trackingNo: string): Promise<SpxOrder> {
  const res = await fetch(`/api/spx/orders/${encodeURIComponent(trackingNo)}/cancel`, {
    method: "POST",
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi hủy đơn" }));
    throw new Error(err.detail || "Không thể hủy vận đơn");
  }
  return res.json();
}

export function getSpxOrderLabelUrl(trackingNo: string): string {
  return `/api/spx/orders/${encodeURIComponent(trackingNo)}/label`;
}

export interface RemotePrinter {
  name: string;
  driver: string;
  port: string;
  is_thermal?: boolean;
}

export async function listRemotePrinters(host = "192.168.1.10"): Promise<RemotePrinter[]> {
  const res = await fetch(`/api/spx/printers?host=${encodeURIComponent(host)}`, { credentials: "include" });
  if (!res.ok) return [];
  return res.json();
}

export async function printSpxOrderRemote(
  trackingNo: string,
  host = "192.168.1.10",
  printerName = "TP732H"
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(
    `/api/spx/orders/${encodeURIComponent(trackingNo)}/print-remote?host=${encodeURIComponent(host)}&printer_name=${encodeURIComponent(printerName)}`,
    { method: "POST", credentials: "include" }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Lỗi in từ xa" }));
    throw new Error(err.detail || "Không thể gửi lệnh in tới máy in");
  }
  return res.json();
}

export interface CustomsCheckTask {
  id: number;
  so_to_khai: string;
  ma_doanh_nghiep: string;
  so_cmt: string;
  folder_name: string;
  phan_luong: string;
  interval_minutes: number;
  status: "active" | "completed" | "paused";
  last_checked_at: string;
  next_check_at: string;
  last_status_text: string;
  last_officer: string;
  last_error: string;
  ngay_thong_quan: string;
  ngay_qua_kvgs: string;
  completed_at: string;
  telegram_notify: boolean;
  notify_mode: "always" | "on_change";
  created_at: string;
}

export interface CustomsCheckLog {
  id: number;
  task_id: number;
  checked_at: string;
  trang_thai_xu_ly: string;
  cong_chuc_kiem_tra: string;
  ngay_thong_quan: string;
  thue_da_nop: number;
  is_completed: boolean;
  telegram_sent: boolean;
  message: string;
}

export interface PieceworkWorkItem {
  ten: string;
  dvt: string;
  so_luong: number;
  don_gia: number;
  thanh_tien: number;
}

export interface PieceworkCheckItem {
  key: string;
  label: string;
  ok: boolean;
  detail: string;
}

export interface PieceworkDeficiency {
  checklist: PieceworkCheckItem[];
  missing_count: number;
  missing_keys: string[];
  can_pay: boolean;
  status_code: string;
  status_label: string;
  status_color: string;
  is_sub_5m: boolean;
}

export interface PieceworkContractItem {
  id: number;
  contract_code: string;
  contract_type: string;
  title: string;
  project_name: string;
  location: string;
  contract_date: string;
  worker_name: string;
  worker_id_card: string;
  worker_id_card_date: string;
  worker_id_card_place: string;
  worker_tax_code: string;
  worker_phone: string;
  worker_address: string;
  worker_bank_account: string;
  worker_bank_name: string;
  payment_method?: "bank_transfer" | "cash";
  total_amount: number;
  tax_rate: number;
  tax_amount: number;
  net_amount: number;
  items: PieceworkWorkItem[];
  note: string;
  status: string;
  is_signed_by_worker: boolean;
  is_signed_by_inut: boolean;
  portal_token: string;
  portal_url: string;
  pdf_doc_id: string;
  deficiency: PieceworkDeficiency;
  drive_synced_at?: string | null;
  drive_folder?: string;
  drive_link?: string;
}

export interface PieceworkSignatureVerifyResult {
  ok: boolean;
  has_signature: boolean;
  intact: boolean;
  valid: boolean;
  signer_name?: string;
  signer_tax_code?: string;
  ca_issuer?: string;
  cert_serial?: string;
  valid_from?: string;
  valid_to?: string;
  sign_date_m?: string;
  signing_time?: string;
  subfilter?: string;
  digest_algorithm?: string;
  signature_algorithm?: string;
  tax_compliance?: {
    compliant: boolean;
    signer_mst: string;
    signer_org: string;
    ca_issuer: string;
    cert_serial: string;
    valid_from: string;
    valid_to: string;
    digest_algorithm: string;
    signature_algorithm: string;
    subfilter: string;
    document_integrity: string;
    legal_bases: string[];
    foxit_reader_verdict: string;
    tax_authority_status: string;
  };
  message?: string;
}

export interface PieceworkContractDetail extends PieceworkContractItem {
  has_id_card_front: boolean;
  has_id_card_back: boolean;
  id_card_front_doc_id?: string;
  id_card_back_doc_id?: string;
  has_acceptance: boolean;
  acceptance_doc_id?: string;
  site_photos: string[];
  has_tax_commitment: boolean;
  tax_commitment_doc_id?: string;
  has_bank_proof: boolean;
  bank_proof_doc_id?: string;
  worker_signature_data?: string;
  worker_face_photo_data?: string;
  worker_face_doc_id?: string;
  worker_signed_at?: string;
  inut_signed_at?: string;
  attachments?: PieceworkAttachments;
}

export interface PieceworkAttachmentInfo {
  doc_id: string;
  label: string;
  suffix?: string;
  is_pdf?: boolean;
  url: string;
  download_url: string;
  validation?: {
    valid: boolean;
    kind?: string;
    format?: string;
    dimensions?: string;
    pages?: number;
    size_kb?: number;
    note?: string;
    error?: string;
  };
}

export interface PieceworkCertificateInfo {
  id: string;
  subject: string;
  issuer: string;
  serial: string;
  valid_from: string;
  valid_to: string;
  expired: boolean;
  is_default: boolean;
  source: string;
}

export interface PieceworkAttachments {
  id_card_front?: PieceworkAttachmentInfo | null;
  id_card_back?: PieceworkAttachmentInfo | null;
  acceptance?: PieceworkAttachmentInfo | null;
  tax_commitment?: PieceworkAttachmentInfo | null;
  bank_proof?: PieceworkAttachmentInfo | null;
  worker_face?: PieceworkAttachmentInfo | null;
  site_photos?: PieceworkAttachmentInfo[];
}

export interface PieceworkContractorItem {
  id: number;
  code: string;
  name: string;
  id_card: string;
  id_card_date: string;
  id_card_place: string;
  tax_code: string;
  phone: string;
  address: string;
  bank_account: string;
  bank_name: string;
  skills: string;
  notes: string;
  id_card_front_doc_id: string;
  id_card_back_doc_id: string;
  has_id_card_front: boolean;
  has_id_card_back: boolean;
  contracts_count: number;
  total_gross: number;
  total_tax: number;
  total_net: number;
  last_contract_date: string;
  created_at?: string;
}

export interface PieceworkContractorDetail extends PieceworkContractorItem {
  attachments?: {
    id_card_front?: PieceworkAttachmentInfo | null;
    id_card_back?: PieceworkAttachmentInfo | null;
  };
  contracts: Array<{
    id: number;
    contract_code: string;
    contract_type: string;
    title: string;
    project_name: string;
    contract_date: string;
    total_amount: number;
    tax_amount: number;
    net_amount: number;
    status: string;
    is_signed_by_worker: boolean;
    is_signed_by_inut: boolean;
    portal_token: string;
    deficiency_status: string;
    can_pay: boolean;
  }>;
  total_contracts: number;
}

export interface PieceworkContractorCreatePayload {
  code?: string;
  name: string;
  id_card: string;
  id_card_date?: string;
  id_card_place?: string;
  tax_code?: string;
  phone?: string;
  address?: string;
  bank_account?: string;
  bank_name?: string;
  skills?: string;
  notes?: string;
  id_card_front_doc_id?: string;
  id_card_back_doc_id?: string;
}

export interface PieceworkContractorTaxSummary {
  ok: boolean;
  year: number;
  contractor: {
    id: number;
    code: string;
    name: string;
    id_card: string;
    id_card_date: string;
    id_card_place: string;
    tax_code: string;
    phone: string;
    address: string;
    bank_account: string;
    bank_name: string;
  };
  payer: {
    company_name: string;
    tax_code: string;
    address: string;
  };
  summary: {
    total_contracts: number;
    total_gross_income: number;
    total_tax_withheld: number;
    total_net_paid: number;
  };
  contracts: Array<{
    stt: number;
    contract_code: string;
    contract_date: string;
    project_name: string;
    contract_type_label: string;
    gross_amount: number;
    tax_rate: number;
    tax_withheld: number;
    net_paid: number;
    has_unc: boolean;
    is_signed_by_inut: boolean;
    pdf_url: string;
  }>;
  legal_bases: string[];
  tax_refund_guidance: string;
}

// --- Drive Ho So Du An (Admin & Public Share) ---
export interface DriveFolderStats {
  total_items: number;
  subfolder_count: number;
  signed_pdfs: number;
  pdfs: number;
  images: number;
  videos: number;
  others: number;
  total_bytes: number;
  active_shares: number;
  views_7d: number;
}

export interface DriveKpiSummary {
  total_folders: number;
  total_items: number;
  signed_pdfs: number;
  images: number;
  videos: number;
  total_bytes: number;
  active_shares: number;
  views_7d: number;
}

export interface DriveBreadcrumb {
  id: number;
  name: string;
  slug: string;
}

export interface DriveFolderSummary {
  id: number;
  parent_id: number | null;
  root_id: number;
  slug: string;
  name: string;
  customer_id: number | null;
  order_id: number | null;
  customer_name: string;
  project_code: string;
  description: string;
  cover_meta?: Record<string, unknown> | null;
  sort_order: number;
  is_archived: boolean;
  created_by?: number | null;
  created_at: string;
  updated_at: string;
  stats: DriveFolderStats;
  cover_thumb_url?: string | null;
  preview_thumbs?: string[];
}

export interface DriveTreeNode {
  id: number;
  parent_id: number | null;
  root_id: number;
  name: string;
  slug: string;
  customer_id: number | null;
  customer_name: string;
  project_code: string;
  is_archived: boolean;
  sort_order: number;
  item_count: number;
  children: DriveTreeNode[];
}

export interface DriveMediaMeta {
  width?: number;
  height?: number;
  duration_sec?: number;
  station_code?: string;
  sig_valid?: boolean;
  sig_count?: number;
  signer_summary?: string;
  [key: string]: unknown;
}

export interface DriveItem {
  id: number;
  folder_id: number;
  item_kind: "document" | "asset";
  document_id: number | null;
  display_name: string;
  original_filename: string;
  section_tag: string;
  mime_type: string;
  file_ext: string;
  file_category?: "pdf" | "image" | "video" | "office" | "other";
  file_size: number;
  sha256: string;
  media_meta?: DriveMediaMeta | null;
  note: string;
  sort_order: number;
  is_pinned: boolean;
  signed: boolean;
  signer_name?: string;
  doc_type?: string;
  has_thumb?: boolean;
  thumb_url?: string | null;
  preview_url?: string | null;
  view_url?: string | null;
  download_url?: string | null;
  verify_neac_url?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DriveShare {
  id: number;
  folder_id: number;
  token: string;
  share_url: string;
  public_path: string;
  qr_svg_url: string;
  label: string;
  has_passcode: boolean;
  permission: "view_download" | "view_only";
  allow_zip_download: boolean;
  allow_neac_verify: boolean;
  include_subfolders: boolean;
  notify_telegram: boolean;
  expires_at: string | null;
  expired: boolean;
  max_views: number | null;
  view_count: number;
  revoked: boolean;
  revoked_at: string | null;
  created_at: string;
  last_accessed_at: string | null;
}

export interface DriveFolderDetail {
  folder: DriveFolderSummary;
  breadcrumbs: DriveBreadcrumb[];
  subfolders: DriveFolderSummary[];
  items: DriveItem[];
  shares: DriveShare[];
}

export interface DriveFolderListResponse {
  items: DriveFolderSummary[];
  kpi: DriveKpiSummary;
}

export interface DriveAccessLogItem {
  id: number;
  folder_id: number;
  share_id: number | null;
  share_label?: string;
  item_id: number | null;
  action: string;
  item_name: string;
  ip: string;
  city: string;
  region: string;
  isp: string;
  country_code: string;
  device_type: string;
  notified: boolean;
  created_at: string;
}

export interface DriveAccessLogResponse {
  items: DriveAccessLogItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface DriveFolderCreatePayload {
  name: string;
  parent_id?: number | null;
  customer_id?: number | null;
  order_id?: number | null;
  customer_name?: string;
  project_code?: string;
  description?: string;
  cover_meta?: Record<string, unknown>;
  sort_order?: number;
  preset?: "" | "solar_handover";
}

export interface DriveFolderUpdatePayload {
  name?: string;
  parent_id?: number | null;
  move_to_root?: boolean;
  customer_id?: number | null;
  clear_customer?: boolean;
  order_id?: number | null;
  customer_name?: string;
  project_code?: string;
  description?: string;
  cover_meta?: Record<string, unknown>;
  sort_order?: number;
  is_archived?: boolean;
}

export interface DriveItemUpdatePayload {
  display_name?: string;
  folder_id?: number;
  section_tag?: string;
  note?: string;
  sort_order?: number;
  is_pinned?: boolean;
  media_meta?: Record<string, unknown>;
}

export interface DriveShareCreatePayload {
  label?: string;
  passcode?: string;
  permission?: "view_download" | "view_only";
  allow_zip_download?: boolean;
  allow_neac_verify?: boolean;
  include_subfolders?: boolean;
  notify_telegram?: boolean;
  expires_days?: number | null;
  expires_at?: string | null;
  max_views?: number | null;
}

export interface DriveShareUpdatePayload extends DriveShareCreatePayload {
  clear_passcode?: boolean;
  clear_expiry?: boolean;
  clear_max_views?: boolean;
  revoked?: boolean;
}

export interface DriveUploadProgress {
  loaded: number;
  total: number;
  percent: number;
  chunkIndex?: number;
  totalChunks?: number;
}

export interface DrivePublicBranding {
  company?: string;
  logo_url?: string;
}

export interface DrivePublicLockedResponse {
  locked: true;
  has_passcode: true;
  folder_name: string;
  customer_name: string;
  project_code: string;
  description?: string;
  cover_meta?: Record<string, unknown> | null;
  label?: string;
  expires_at: string | null;
  branding?: DrivePublicBranding;
}

export interface DrivePublicShareMeta {
  label: string;
  permission: "view_download" | "view_only";
  allow_zip_download: boolean;
  allow_neac_verify: boolean;
  include_subfolders: boolean;
  expires_at: string | null;
  max_views: number | null;
  view_count: number;
}

export interface DrivePublicUnlockedResponse {
  locked: false;
  has_passcode: boolean;
  share: DrivePublicShareMeta;
  branding?: DrivePublicBranding;
  root_folder?: DriveFolderSummary;
  folder: DriveFolderSummary;
  breadcrumbs: DriveBreadcrumb[];
  subfolders: DriveFolderSummary[];
  items: DriveItem[];
  stats: DriveFolderStats;
  telemetry_nonce?: string;
}

export interface DriveAlbumFolder extends DriveFolderSummary {
  depth: number;
}

export interface DriveAlbumMediaItem extends DriveItem {
  folder_name: string;
  parent_folder_id: number | null;
  parent_folder_name: string;
  folder_description: string;
  width: number | null;
  height: number | null;
}

export interface DrivePublicAlbumResponse {
  locked: false;
  has_passcode: boolean;
  share: DrivePublicShareMeta;
  branding?: DrivePublicBranding;
  root_folder: DriveFolderSummary;
  folder: DriveFolderSummary;
  stats: DriveFolderStats;
  folders: DriveAlbumFolder[];
  media: DriveAlbumMediaItem[];
}

export type DrivePublicResponse = DrivePublicLockedResponse | DrivePublicUnlockedResponse;

export interface DriveNeacVerifyResponse {
  ok: boolean;
  item_id?: number;
  doc_label?: string;
  internal_verification?: {
    valid: boolean;
    signatures: SignatureReport[];
  };
  neac_result?: {
    signature?: {
      data?: Array<{
        signer?: { cn?: string; o?: string };
        issuer?: { cn?: string; o?: string };
        signedTime?: string;
        ocsp?: string;
        [key: string]: unknown;
      }>;
    };
    [key: string]: unknown;
  } | null;
  verified_at?: string;
  neac_portal_url?: string;
}

// =========================================================================
// Partner Debt Tracking (Theo dõi & Đối chiếu Công nợ đối tác theo MST)
// =========================================================================

export interface BankContinuityIssue {
  severity: "info" | "warning" | "danger";
  code: string;
  bank_code?: string;
  account_number?: string;
  filename?: string;
  date_from?: string;
  date_to?: string;
  message: string;
}

export interface BankContinuityAccount {
  bank_code: string;
  account_number: string;
  statement_count: number;
  period_from: string;
  period_to: string;
  verified: boolean;
}

export interface BankContinuityReport {
  ok: boolean;
  accounts: BankContinuityAccount[];
  issues: BankContinuityIssue[];
}

export interface PartnerDebtAlert {
  severity: "info" | "warning" | "danger";
  code: string;
  title: string;
  detail: string;
}

export interface PartnerDebtSummaryItem {
  mst_norm: string;
  mst_display: string;
  name: string;
  customer_id: number | null;
  is_customer: boolean;
  is_supplier: boolean;
  ledger_type: "ar_131" | "ap_331";
  from_date: string;
  to_date: string;
  anchor_date: string;
  opening_basis: string;
  opening_net: number;
  invoices_total: number;
  invoice_count: number;
  gross_paid: number;
  refunds_total: number;
  net_paid: number;
  period_debit: number;
  period_credit: number;
  closing_net: number;
  status: "owing" | "credit" | "settled";
  alert_count: number;
  alerts: PartnerDebtAlert[];
}

export interface PartnerDebtSummaryResp {
  from_date: string;
  to_date: string;
  min_statement_date: string;
  kpi: {
    ar_owing_total: number;
    ar_credit_total: number;
    ap_owing_total: number;
    ap_credit_total: number;
    unmapped_bank_tx_count: number;
    partner_count: number;
  };
  continuity: BankContinuityReport;
  items: PartnerDebtSummaryItem[];
}

export interface PartnerListItem {
  id?: number;
  mst_norm: string;
  mst_display: string;
  name: string;
  short_name: string;
  customer_id: number | null;
  is_customer: boolean;
  is_supplier: boolean;
  payment_terms_days: number;
  credit_limit: number;
}

export interface PartnerBankAliasItem {
  id: number;
  alias_type: "account" | "name" | "keyword";
  alias_value_norm: string;
  alias_display: string;
  bank_name: string;
  partner_mst_norm?: string;
  source: string;
}

export interface PartnerOpeningBalanceItem {
  id: number;
  ledger_type: "ar_131" | "ap_331";
  as_of_date: string;
  opening_debit: number;
  opening_credit: number;
  source: string;
  note: string;
  locked: boolean;
}

export interface DebtManualEntryItem {
  id: number;
  ledger_type: "ar_131" | "ap_331";
  entry_date: string;
  entry_kind: string;
  amount: number;
  ref_code: string;
  description: string;
  created_by?: string;
}

export interface DebtAllocationItem {
  id: number;
  invoice_source: "ihoadon" | "purchase";
  invoice_id: number;
  settlement_source: "bank_tx" | "manual_entry";
  settlement_id: number;
  allocated_amount: number;
  match_mode: string;
  note: string;
}

export interface PartnerDebtLedgerRow {
  date: string;
  date_vn: string;
  kind: string;
  entry_type_label: string;
  ref_code: string;
  description: string;
  debit: number;
  credit: number;
  running_balance: number;
  source: string;
  source_id: number;
  counterparty_account?: string;
}

export interface PartnerDebtInvoiceReconItem {
  source: "ihoadon" | "purchase";
  source_id: number;
  date: string;
  ref_code: string;
  description: string;
  amount: number;
  saved_allocated: number;
  suggested_allocated: number;
  paid_amount: number;
  remaining_amount: number;
  status: "paid" | "partial" | "unpaid";
  match_kind: string;
  matched_refs: string[];
  shortfall_note: string;
}

export interface PartnerInternalSheetRow {
  row_num: number;
  date: string;
  date_vn: string;
  description: string;
  unit: string;
  qty: number;
  unit_price: number;
  charge: number;
  payment: number;
  sheet_balance: number | null;
  true_balance: number;
  discrepancy: number | null;
  balance_formula: string;
  row_kind: "opening_debt" | "charge" | "refund_out" | "payment_bank" | "payment_cash" | "unpriced_item" | "note";
  note: string;
  has_formula_bug: boolean;
  formula_bug_note: string;
}

export interface PartnerInternalSheetIssue {
  severity: "info" | "warning" | "danger" | string;
  code: string;
  row: number;
  title: string;
  detail: string;
  amount_impact: number;
}

export interface PartnerInternalSheetTwoBookBridge {
  tax_opening_net: number;
  tax_invoices_total: number;
  tax_total_billed: number;
  tax_bank_in: number;
  tax_bank_refund: number;
  tax_closing_net: number;
  internal_opening_debt: number;
  internal_goods_total: number;
  internal_bank_in: number;
  internal_cash_in: number;
  internal_refund_out: number;
  internal_true_closing: number;
  internal_sheet_closing: number;
  bank_in_diff: number;
  refund_diff: number;
  net_unbilled_gap: number;
  vat_needed_current_bank: number;
  vat_needed_if_shortfall_paid: number;
  alerts: Array<{ severity: string; code: string; title: string; detail: string }>;
}

export interface PartnerInternalSheetReport {
  id: number;
  partner_mst_norm: string;
  ledger_type: "ar_131" | "ap_331";
  sheet_id: string;
  sheet_url: string;
  sheet_tab: string;
  available_tabs: string[];
  note: string;
  last_synced_at: string | null;
  updated_by: string;
  kpi: {
    opening_debt: number;
    goods_charges_total: number;
    refund_out_total: number;
    total_debits: number;
    bank_payments_total: number;
    cash_payments_total: number;
    total_credits: number;
    sheet_claimed_closing: number;
    true_closing_balance: number;
    formula_discrepancy: number;
    row_count: number;
    unpriced_rows_count: number;
  };
  audit_issues: PartnerInternalSheetIssue[];
  rows: PartnerInternalSheetRow[];
  two_book_bridge: PartnerInternalSheetTwoBookBridge;
}

export interface PartnerDebtDetailResp {
  partner: {
    mst_norm: string;
    mst_display: string;
    name: string;
    short_name: string;
    customer_id: number | null;
    address: string;
    contact: string;
    email: string;
    is_customer: boolean;
    is_supplier: boolean;
    payment_terms_days: number;
    credit_limit: number;
    note: string;
  };
  ledger_type: "ar_131" | "ap_331";
  summary: {
    from_date: string;
    to_date: string;
    anchor_date: string;
    opening_basis: string;
    opening_net: number;
    period_debit: number;
    period_credit: number;
    invoices_total: number;
    invoice_count: number;
    gross_paid: number;
    refunds_total: number;
    net_paid: number;
    closing_net: number;
    status: "owing" | "credit" | "settled";
  };
  other_ledger_summary: {
    ledger_type: "ar_131" | "ap_331";
    closing_net: number;
    invoices_total: number;
  };
  ledger_rows: PartnerDebtLedgerRow[];
  invoices: PartnerDebtInvoiceReconItem[];
  alerts: PartnerDebtAlert[];
  allocations: DebtAllocationItem[];
  aliases: PartnerBankAliasItem[];
  seen_bank_accounts: string[];
  opening_balances: PartnerOpeningBalanceItem[];
  manual_entries: DebtManualEntryItem[];
  internal_sheet?: PartnerInternalSheetReport | null;
}

export interface PurchasePaymentAgreementItem {
  purchase_id: number;
  partner_mst_norm?: string;
  agreement_status: "needed" | "has_contract" | "weekend_cutoff_ok" | "exempt";
  contract_number: string;
  contract_date: string;
  agreed_term_days: number;
  agreed_due_date: string;
  doc_id: string;
  note: string;
  updated_by: string;
}

export interface PaymentTimingSettlement {
  source: "bank_tx" | "manual_entry";
  id: number;
  txn_date: string;
  requesting_at: string;
  requesting_date: string;
  effective_date: string;
  amount: number;
  ref_code: string;
  kind: string;
  description: string;
  match_mode: string;
}

export interface PaymentTimingInvoiceItem {
  purchase_id: number;
  invoice_date: string;
  invoice_date_vn: string;
  invoice_number: string;
  invoice_series: string;
  ref_code: string;
  partner_mst_norm: string;
  partner_mst_display: string;
  partner_name: string;
  amount: number;
  same_day_total: number;
  same_day_count: number;
  requires_noncash: boolean;
  paid_amount: number;
  unpaid_amount: number;
  bank_amount: number;
  cash_amount: number;
  latest_txn_date: string;
  latest_txn_date_vn: string;
  latest_requesting_at: string;
  days_late_txn: number;
  days_late_effective: number;
  compliance_status:
    | "ok_same_day_or_prepaid"
    | "weekend_cutoff_ok"
    | "late_compliant"
    | "late_needs_contract"
    | "late_over_contract_term"
    | "unpaid_ge5m"
    | "unpaid_ge5m_with_contract"
    | "cash_violation_ge5m"
    | "cash_ok_under5m"
    | "unpaid_under5m"
    | "exempt";
  severity: "success" | "info" | "warning" | "danger";
  action_hint: string;
  agreed_deadline: string;
  agreement: PurchasePaymentAgreementItem | null;
  settlements: PaymentTimingSettlement[];
}

export interface AccountingPaymentTimingResp {
  from_date: string;
  to_date: string;
  threshold_vnd: number;
  legal_basis: string[];
  kpi: {
    total_invoices: number;
    ge5m_total_count: number;
    ge5m_total_amount: number;
    late_needs_contract_count: number;
    late_needs_contract_amount: number;
    late_compliant_count: number;
    weekend_cutoff_count: number;
    unpaid_ge5m_count: number;
    unpaid_ge5m_amount: number;
    cash_violation_count: number;
    ok_ge5m_count: number;
    cash_under5m_count: number;
    cash_under5m_amount: number;
    unpaid_under5m_count: number;
  };
  items: PaymentTimingInvoiceItem[];
}

export interface MisaReconcileFinding {
  ledger_type: "ap_331" | "ar_131";
  misa_code: string;
  partner_name: string;
  partner_mst: string;
  open_debit: number;
  open_credit: number;
  period_debit: number;
  period_credit: number;
  end_debit: number;
  end_credit: number;
  category:
    | "misa_misposted_partner"
    | "misa_missed_bank_tx"
    | "cash_settled"
    | "settled_after_period"
    | "foreign_fx_or_transit"
    | "confirmed_open_debt"
    | "needs_confirmation"
    | "rounding"
    | "matched_zero";
  category_label: string;
  severity: "success" | "info" | "warning" | "danger";
  note_for_accountant: string;
  evidence_refs: string[];
  cash_entries_count: number;
  cash_entries_amount: number;
  missed_bank_txs: { date: string; date_vn: string; amount: number; ref: string; desc: string }[];
  after_period_txs: { date: string; date_vn: string; amount: number; ref: string; desc: string }[];
}

export interface MisaReconcileResp {
  period_from: string;
  period_to: string;
  uploaded_files: {
    filename: string;
    ledger_type: "ap_331" | "ar_131";
    report_kind: "tong_hop" | "chi_tiet";
    period_from: string;
    period_to: string;
    partner_count: number;
  }[];
  kpi: {
    total_partners: number;
    cash_settled_count: number;
    cash_settled_amount: number;
    misa_error_count: number;
    misa_missed_bank_count: number;
    misa_misposted_count: number;
    settled_after_period_count: number;
    foreign_fx_count: number;
    needs_confirmation_count: number;
    matched_zero_count: number;
    late_ge5m_period_count: number;
    late_ge5m_full_year_count: number;
  };
  findings: MisaReconcileFinding[];
  payment_timing_period: AccountingPaymentTimingResp;
  payment_timing_full_year: AccountingPaymentTimingResp;
  reply_message: string;
}

export interface BankStatementItem {
  id: number;
  bank_code: string;
  account_number: string;
  account_name: string;
  currency: string;
  period_from: string;
  period_to: string;
  opening_balance: number;
  closing_balance: number;
  total_debit: number;
  total_credit: number;
  tx_count: number;
  unmapped_count: number;
  filename: string;
  source: string;
  drive_path: string;
  balance_verified: boolean;
  verify_note: string;
  imported_by: string;
  imported_at: string | null;
}

export interface BankTransactionItem {
  id: number;
  statement_id?: number;
  bank_code?: string;
  account_number?: string;
  txn_date?: string;
  reference_number?: string;
  counterparty_bank?: string;
  counterparty_account?: string;
  counterparty_name?: string;
  description?: string;
  debit_amount?: number;
  credit_amount?: number;
  running_balance?: number | null;
  category: string;
  partner_mst_norm: string;
  partner_name?: string;
  partner_mst_display?: string;
  mapping_source: string;
  mapping_confidence: number;
  mapping_reason: string;
  note: string;
}

export interface PieceworkMatchedTxItem {
  id: number;
  txn_date: string;
  date_vn: string;
  reference_number: string;
  amount: number;
  description: string;
}

export interface PieceworkContractReconItem {
  contract_id: number;
  contract_code: string;
  contract_type: string;
  contract_date: string;
  date_vn: string;
  project_name?: string;
  title: string;
  payment_method: string;
  doc_status: string;
  gross_amount: number;
  tax_amount: number;
  net_amount: number;
  paid_bank: number;
  paid_cash: number;
  paid_total: number;
  remaining_amount: number;
  status: "paid" | "partial" | "overpaid" | "unpaid";
  matched_txs: PieceworkMatchedTxItem[];
}

export interface PieceworkWorkerItem {
  worker_key: string;
  name: string;
  id_card: string;
  tax_code: string;
  bank_account: string;
  bank_name: string;
  contract_count: number;
  total_gross: number;
  total_tax: number;
  total_net: number;
  paid_bank: number;
  paid_cash: number;
  paid_total: number;
  closing_net: number;
  pending_docs_count: number;
  status: "owing" | "overpaid" | "settled";
  contracts: PieceworkContractReconItem[];
}

export interface UnmatchedPieceworkTxItem {
  id: number;
  txn_date: string;
  date_vn: string;
  reference_number: string;
  counterparty_account: string;
  counterparty_name: string;
  description: string;
  amount: number;
}

export interface PayrollMonthReconItem {
  month: string;
  statement_net: number;
  paid_net: number;
  diff: number;
  tx_refs: string[];
}

export interface PayrollIndividualTxItem {
  id: number;
  txn_date: string;
  date_vn: string;
  target_month: string;
  bucket: "in_period" | "prior_period";
  category: string;
  reference_number: string;
  description: string;
  debit_amount: number;
  credit_amount: number;
}

export interface PayrollEmployeeReconItem {
  employee_id: number;
  code: string;
  name: string;
  position: string;
  bank_account: string;
  statement_months: number;
  basis: "statements_matched" | "bank_only_no_statements";
  total_gross: number;
  total_pit: number;
  total_net_payable: number;
  paid_for_period: number;
  prior_period_paid: number;
  refund_total: number;
  closing_net: number;
  status: "owing" | "overpaid" | "settled" | "bank_only";
  monthly_rows: PayrollMonthReconItem[];
  transactions: PayrollIndividualTxItem[];
}

export interface PersonalSaleBuyerItem {
  buyer_key: string;
  name: string;
  project_name: string;
  id_card: string;
  tax_code: string;
  bank_account: string;
  bank_name: string;
  contract_count: number;
  total_value: number;
  collected_bank: number;
  collected_cash: number;
  collected_total: number;
  closing_net: number;
  pending_docs_count: number;
  status: "owing" | "overpaid" | "settled";
  contracts: PieceworkContractReconItem[];
}

export interface PartnerDebtIndividualsResp {
  from_date: string;
  to_date: string;
  kpi: {
    piecework_total_net: number;
    piecework_paid_total: number;
    piecework_owing_total: number;
    piecework_worker_count: number;
    piecework_contract_count: number;
    personal_sales_total: number;
    personal_sales_collected: number;
    personal_sales_receivable: number;
    personal_sales_buyer_count: number;
    personal_sales_contract_count: number;
    payroll_total_net_payable: number;
    payroll_paid_for_period: number;
    payroll_prior_period_paid: number;
    payroll_owing_total: number;
    payroll_employee_count: number;
    total_individual_owing: number;
  };
  piecework_workers: PieceworkWorkerItem[];
  unmatched_piecework_txs: UnmatchedPieceworkTxItem[];
  personal_sales_buyers: PersonalSaleBuyerItem[];
  payroll_employees: PayrollEmployeeReconItem[];
}

export interface CardReconTxRef {
  id: number;
  txn_date: string;
  actual_date: string;
  amount: number;
  reference_number: string;
  account_number: string;
  counterparty_account: string;
  description: string;
  card_mask: string;
  channel: string;
  merchant_key: string;
  merchant_name: string;
  app_code: string;
  arn: string;
  tid: string;
}

export interface CardReconPairItem {
  pair_id: string;
  merchant_key: string;
  merchant_name: string;
  card_mask: string;
  channel: string;
  amount: number;
  days_to_refund: number;
  debit_tx: CardReconTxRef;
  refund_tx: CardReconTxRef;
}

export interface CardReconMerchantItem {
  merchant_key: string;
  merchant_name: string;
  card_mask: string;
  channels: string[];
  debit_count: number;
  debit_total: number;
  refund_count: number;
  refund_total: number;
  paired_count: number;
  paired_total: number;
  net_spend: number;
  status: "refunded_all" | "net_spend" | "credit_excess" | string;
}

export interface PartnerDebtCardReconResp {
  from_date: string;
  to_date: string;
  kpi: {
    debit_count: number;
    debit_total: number;
    refund_count: number;
    refund_total: number;
    paired_count: number;
    paired_total: number;
    net_spend_total: number;
    unmatched_refund_count: number;
  };
  merchants: CardReconMerchantItem[];
  pairs: CardReconPairItem[];
  open_debits: CardReconTxRef[];
  unmatched_refunds: CardReconTxRef[];
}

export interface CustomsReconPaymentTxItem {
  id: number;
  txn_date: string;
  date_vn: string;
  reference_number: string;
  channel: "tt_usd" | "card_alibaba" | string;
  amount_vnd: number;
  fx_amount: number;
  fx_rate: number;
  currency: string;
  description: string;
}

export interface CustomsReconTaxTxItem {
  id: number;
  txn_date: string;
  date_vn: string;
  reference_number: string;
  amount: number;
  is_fee: boolean;
}

export interface CustomsReconDeclItem {
  decl_id: number;
  so_to_khai: string;
  ngay_dang_ky: string;
  date_vn: string;
  so_hoa_don: string;
  ngay_hoa_don: string;
  nguoi_xk: string;
  nuoc_xk: string;
  folder_name: string;
  nguyen_te: string;
  tri_gia_nt: number;
  phi_ship_nt: number;
  decl_fx_total: number;
  ti_gia: number;
  decl_customs_vnd: number;
  paid_fx_amount: number;
  paid_bank_vnd: number;
  wire_fee_vnd: number;
  fx_diff_vnd: number;
  customs_tax_expected: number;
  customs_tax_paid: number;
  customs_fee_paid: number;
  payment_channel: "tt_usd" | "card_alibaba" | "unmatched" | string;
  payment_status: "matched_fx" | "matched_card" | "unpaid" | string;
  tax_status: "paid" | "partial" | "unpaid" | string;
  match_reason: string;
  payment_txs: CustomsReconPaymentTxItem[];
  tax_txs: CustomsReconTaxTxItem[];
}

export interface CustomsReconInTransitItem {
  id: number;
  txn_date: string;
  date_vn: string;
  reference_number: string;
  channel: "tt_usd" | "card_alibaba" | string;
  amount_vnd: number;
  fx_amount: number;
  fx_rate: number;
  currency: string;
  invoice_ref: string;
  wire_fee_vnd: number;
  folder_name: string;
  folder_status: string;
  description: string;
}

export interface PartnerDebtCustomsReconResp {
  from_date: string;
  to_date: string;
  kpi: {
    decl_count: number;
    matched_decl_count: number;
    tt_matched_count: number;
    card_matched_count: number;
    unpaid_decl_count: number;
    tax_paid_decl_count: number;
    total_decl_fx_usd: number;
    total_decl_customs_vnd: number;
    matched_bank_paid_vnd: number;
    total_wire_fee_vnd: number;
    total_customs_tax_paid_vnd: number;
    total_customs_fee_paid_vnd: number;
    in_transit_count: number;
    in_transit_paid_vnd: number;
  };
  declarations: CustomsReconDeclItem[];
  in_transit_payments: CustomsReconInTransitItem[];
}

export type FinancialRevenueNoteKind =
  | "demand_interest"
  | "term_deposit_interest"
  | "fx_gain"
  | "other_financial"
  | "tx_note";

export interface FinancialRevenueNoteItem {
  id: number;
  entry_date: string;
  kind: FinancialRevenueNoteKind;
  bank_code: string;
  account_number: string;
  deposit_account: string;
  bank_tx_id: number | null;
  amount: number;
  include_in_total: boolean;
  title: string;
  note: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface FinancialRevenueNoteCreateIn {
  entry_date: string;
  kind: FinancialRevenueNoteKind;
  bank_code?: string;
  account_number?: string;
  deposit_account?: string;
  bank_tx_id?: number | null;
  amount?: number;
  include_in_total?: boolean;
  title?: string;
  note?: string;
}

export interface FinancialRevenueNoteUpdateIn {
  entry_date?: string;
  kind?: FinancialRevenueNoteKind;
  bank_code?: string;
  account_number?: string;
  deposit_account?: string;
  bank_tx_id?: number | null;
  amount?: number;
  include_in_total?: boolean;
  title?: string;
  note?: string;
}

export interface FinancialRevenueDemandItem {
  tx_id: number;
  txn_date: string;
  bank_code: string;
  account_number: string;
  reference_number: string;
  description: string;
  amount: number;
  tx_note: string;
  notes: FinancialRevenueNoteItem[];
}

export interface FinancialRevenueSettledDeposit {
  deposit_account: string;
  bank_code: string;
  account_number: string;
  open_tx_id: number;
  open_date: string;
  open_description: string;
  settle_tx_id: number;
  settle_date: string;
  settle_ref: string;
  settle_description: string;
  principal: number;
  settled_amount: number;
  interest_amount: number;
  days_held: number;
  annual_rate_pct: number;
  notes: FinancialRevenueNoteItem[];
}

export interface FinancialRevenueActiveDeposit {
  deposit_account: string;
  bank_code: string;
  account_number: string;
  open_tx_id: number;
  open_date: string;
  open_ref: string;
  description: string;
  principal: number;
  days_elapsed: number;
  notes: FinancialRevenueNoteItem[];
}

export interface FinancialRevenueUnmatchedSettlement {
  deposit_account: string;
  tx_id: number;
  txn_date: string;
  bank_code: string;
  account_number: string;
  reference_number: string;
  description: string;
  settled_amount: number;
}

export interface FinancialRevenueMonthRow {
  month: string;
  demand_interest: number;
  term_deposit_interest: number;
  manual_adjustment: number;
  total: number;
}

export interface FinancialRevenueQuarterRow {
  quarter: string;
  demand_interest: number;
  term_deposit_interest: number;
  manual_adjustment: number;
  total: number;
}

export interface FinancialRevenueResp {
  from_date: string;
  to_date: string;
  bank_code: string;
  summary: {
    demand_interest_count: number;
    demand_interest_total: number;
    term_deposit_settled_count: number;
    term_deposit_settled_principal: number;
    term_deposit_interest_total: number;
    bank_financial_revenue_total: number;
    manual_notes_count: number;
    manual_included_total: number;
    manual_memo_total: number;
    total_financial_revenue: number;
    active_term_deposit_count: number;
    active_term_deposit_principal: number;
    unmatched_settlement_count: number;
    bank_fee_total: number;
    bank_fee_vat_total: number;
    sales_invoice_count: number;
    sales_revenue_pre_vat: number;
    sales_revenue_vat: number;
    sales_revenue_total: number;
    grand_total_revenue_pre_vat: number;
    grand_total_revenue_with_vat: number;
  };
  by_month: FinancialRevenueMonthRow[];
  by_quarter: FinancialRevenueQuarterRow[];
  demand_interest_items: FinancialRevenueDemandItem[];
  settled_term_deposits: FinancialRevenueSettledDeposit[];
  active_term_deposits: FinancialRevenueActiveDeposit[];
  unmatched_settlements: FinancialRevenueUnmatchedSettlement[];
  notes: FinancialRevenueNoteItem[];
}

// --- Remote Scanner (AArch64 Fujitsu fi-6230) ---
export type ScannerSource = "adf_duplex" | "adf_simplex" | "flatbed";
export type ScannerColorMode = "color" | "gray" | "lineart";
export type ScannerPageSize = "a4" | "letter" | "legal" | "auto";
export type ScannerRotation = 0 | 90 | 180 | 270;
export type ScannerJobStatus =
  | "running"
  | "processing"
  | "ready"
  | "saved"
  | "empty"
  | "partial"
  | "cancelled"
  | "error";
export type ScannerOcrStatus =
  | "pending"
  | "running"
  | "done"
  | "fallback"
  | "error"
  | "skipped";

export interface ScannerDevice {
  id: string;
  vendor: string;
  model: string;
  type: string;
}

export interface ScannerStatusResponse {
  enabled: boolean;
  configured: boolean;
  gateway_ok: boolean;
  gateway_url: string;
  gateway_error?: string | null;
  devices: ScannerDevice[];
  default_device?: string | null;
  busy: boolean;
  active_job_id?: string | null;
  active_job_owner?: string | null;
  vision_model: string;
  agy_account?: string;
  agy_available?: boolean;
  tesseract_vie_available: boolean;
}

export type ScannerStatus = ScannerStatusResponse;

export interface ScannerConfig {
  scanner_enabled: boolean;
  scanner_base_url: string;
  scanner_allowed_hosts: string;
  scanner_api_token_set: boolean;
  scanner_default_dpi: number;
  scanner_default_source: ScannerSource;
  scanner_default_color_mode: ScannerColorMode;
  scanner_blank_threshold: number;
  scanner_vision_model: string;
  scanner_agy_bin?: string;
  scanner_agy_account?: string;
  scanner_ocr_use_ai: boolean;
  scanner_auto_deskew: boolean;
}

export type ScannerConfigUpdate = Partial<
  Omit<ScannerConfig, "scanner_api_token_set">
> & {
  scanner_api_token?: string;
};

export interface ScannerJobStartPayload {
  source: ScannerSource;
  dpi: number;
  color_mode: ScannerColorMode;
  page_size: ScannerPageSize;
  double_feed_detect: boolean;
  auto_drop_blank: boolean;
  auto_deskew: boolean;
  auto_ocr_title: boolean;
  auto_save: boolean;
  session_id?: string | null;
  customer_id?: number | null;
  order_id?: number | null;
  folder_id?: number | null;
  doc_type?: string | null;
  note?: string | null;
  title_override?: string | null;
  notify_telegram?: boolean;
}

export interface ScannerJobStartResponse {
  job_id: string;
  session_id: string;
  status: string;
}

export interface ScannerCancelResponse {
  ok: boolean;
  status: string;
}

export interface ScannerPageItem {
  page_id: string;
  index: number;
  width: number;
  height: number;
  size_bytes: number;
  rotation: ScannerRotation;
  is_blank: boolean;
  blank_reason?: string | null;
  excluded: boolean;
  thumb_url: string;
  preview_url: string;
}

export interface ScannerSavedDocument {
  id: number;
  doc_id: string;
  filename: string;
  doc_type?: string | null;
  customer_id?: number | null;
  signed: boolean;
  size_bytes?: number;
  page_count?: number;
}

export interface ScannerSessionState {
  job_id: string;
  session_id: string;
  status: ScannerJobStatus;
  gateway_status?: string | null;
  pages_scanned: number;
  pages_received: number;
  blank_count: number;
  error_code?: string | null;
  error_message?: string | null;
  ocr_status: ScannerOcrStatus;
  ocr_engine?: string | null;
  suggested_title?: string | null;
  suggested_doc_type?: string | null;
  suggested_rotation?: number | null;
  ocr_excerpt?: string | null;
  pages: ScannerPageItem[];
  estimated_pdf_mb: number;
  saved_document?: ScannerSavedDocument | null;
  warnings?: string[];
}

export interface ScannerPatchPagesPayload {
  pages?: Array<{
    page_id: string;
    rotation: ScannerRotation;
    excluded: boolean;
  }>;
  rotate_all_delta?: 90 | 180 | 270;
}

export interface ScannerSavePayload {
  title: string;
  doc_type?: string | null;
  customer_id?: number | null;
  order_id?: number | null;
  folder_id?: number | null;
  note?: string | null;
  notify_telegram?: boolean;
}

export interface ScannerSaveResponse {
  document: {
    id: number;
    doc_id: string;
    filename: string;
    doc_type?: string | null;
    customer_id?: number | null;
    signed: boolean;
  };
  drive_item?: unknown;
  size_bytes: number;
  page_count: number;
  warnings: string[];
}

export interface HkdBusinessLine {
  code: string;
  name: string;
  detail?: string;
  is_primary?: boolean;
}

export interface HkdPartnerPayload {
  code?: string;
  name: string;
  tax_code: string;
  reg_number?: string;
  reg_date?: string;
  address?: string;
  owner_name: string;
  owner_id_card?: string;
  owner_id_card_date?: string;
  owner_id_card_place?: string;
  owner_phone?: string;
  owner_email?: string;
  bank_account?: string;
  bank_name?: string;
  bank_account_holder?: string;
  business_lines: HkdBusinessLine[];
  notes?: string;
}

export interface HkdPartnerItem extends HkdPartnerPayload {
  id: number;
  code: string;
  dkkd_doc_id: string;
  dkkd_extra_doc_id: string;
  id_card_front_doc_id: string;
  id_card_back_doc_id: string;
  has_cached_ekyc: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface HkdWorkPackage {
  code: string;
  name: string;
  scope?: string;
  kpi: string;
  vsic: string;
  unit?: string;
  qty?: number;
  unit_price?: number;
  amount: number;
}

export interface HkdChecklistItem {
  key: string;
  label: string;
  ok: boolean;
}

export interface HkdContractChecklist {
  status: string;
  stage1: HkdChecklistItem[];
  stage2: HkdChecklistItem[];
  stage1_ok: boolean;
  stage2_ok: boolean;
  stage1_done: number;
  stage1_total: number;
  stage2_done: number;
  stage2_total: number;
}

export interface HkdContractPayload {
  partner_id?: number | null;
  contract_code: string;
  decision_code?: string;
  contract_category?: string;
  accounting_mode?: string;
  signing_mode?: string;
  title: string;
  project_name?: string;
  location?: string;
  decision_date?: string;
  work_start_date?: string;
  contract_date: string;
  expected_acceptance_date?: string;
  acceptance_date?: string;
  hkd_name?: string;
  hkd_tax_code?: string;
  hkd_reg_number?: string;
  hkd_address?: string;
  owner_name?: string;
  owner_id_card?: string;
  owner_id_card_date?: string;
  owner_id_card_place?: string;
  owner_phone?: string;
  owner_email?: string;
  bank_account?: string;
  bank_name?: string;
  bank_account_holder?: string;
  business_lines?: HkdBusinessLine[];
  total_amount?: number;
  deposit_amount?: number;
  warranty_months?: number;
  pay_on_acceptance_only?: boolean;
  full_ip_transfer?: boolean;
  include_rd_decision?: boolean;
  items: HkdWorkPackage[];
  custom_terms?: string;
  note?: string;
  acceptance_enabled?: boolean;
  deliverable_package_name?: string;
  deliverable_sha256?: string;
  test_summary?: string;
  acceptance_notes?: string;
  invoice_number?: string;
  invoice_date?: string;
  owner_signed_at?: string;
  acceptance_owner_signed_at?: string;
}

export interface HkdContractItem {
  id: number;
  partner_id: number | null;
  contract_code: string;
  decision_code: string;
  contract_category: string;
  accounting_mode: string;
  signing_mode: string;
  title: string;
  project_name: string;
  location: string;
  decision_date: string;
  work_start_date: string;
  contract_date: string;
  expected_acceptance_date: string;
  acceptance_date: string;
  hkd_name: string;
  hkd_tax_code: string;
  hkd_reg_number: string;
  hkd_address: string;
  owner_name: string;
  owner_id_card: string;
  owner_id_card_date: string;
  owner_id_card_place: string;
  owner_phone: string;
  owner_email: string;
  bank_account: string;
  bank_name: string;
  bank_account_holder: string;
  business_lines: HkdBusinessLine[];
  total_amount: number;
  deposit_amount: number;
  warranty_months: number;
  pay_on_acceptance_only: boolean;
  full_ip_transfer: boolean;
  include_rd_decision: boolean;
  is_signed_by_owner: boolean;
  owner_signed_at: string | null;
  owner_signed_actual_at: string | null;
  is_signed_by_inut: boolean;
  inut_signed_at: string | null;
  acceptance_enabled: boolean;
  is_acceptance_signed_by_owner: boolean;
  acceptance_owner_signed_at: string | null;
  is_acceptance_signed_by_inut: boolean;
  acceptance_inut_signed_at: string | null;
  status: string;
  checklist: HkdContractChecklist;
  portal_token: string;
  portal_url: string;
  drive_synced_at: string | null;
  drive_folder: string;
  drive_link: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface HkdContractDetail extends HkdContractItem {
  items: HkdWorkPackage[];
  custom_terms: string;
  note: string;
  owner_signed_ip: string;
  has_owner_face: boolean;
  owner_signature_data: string;
  owner_face_photo_data: string;
  owner_face_doc_id: string;
  contract_pdf_doc_id: string;
  decision_pdf_doc_id: string;
  deliverable_package_name: string;
  deliverable_sha256: string;
  test_summary: string;
  acceptance_notes: string;
  result_photos: Array<{ doc_id: string; caption: string; filename?: string }>;
  acceptance_pdf_doc_id: string;
  liquidation_pdf_doc_id: string;
  dkkd_doc_id: string;
  dkkd_extra_doc_id: string;
  id_card_front_doc_id: string;
  id_card_back_doc_id: string;
  bank_proof_doc_id: string;
  invoice_doc_id: string;
  invoice_number: string;
  invoice_date: string;
}

export interface HkdVerifyDocEntry {
  present: boolean;
  valid: boolean;
  error?: string;
  signatures: Array<{
    signer_cn?: string;
    issuer_cn?: string;
    intact?: boolean;
    valid?: boolean;
    trusted?: boolean;
    signed_at?: string;
  }>;
}

export interface HkdVerifyResult {
  contract_code: string;
  decision: HkdVerifyDocEntry;
  contract: HkdVerifyDocEntry;
  acceptance: HkdVerifyDocEntry;
  liquidation: HkdVerifyDocEntry;
}

