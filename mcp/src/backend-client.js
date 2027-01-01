import { Blob } from 'node:buffer'

const STOCK_REPORT_ROUTES = Object.freeze({
  stock: '/api/inv/stock',
  availability: '/api/inv/availability',
  'hanging-value': '/api/inv/hanging-value',
  hanging_value: '/api/inv/hanging-value',
  traceability: '/api/inv/traceability',
})

const PAYROLL_READ_ROUTES = Object.freeze({
  employees: '/api/payroll/employees',
  periods: '/api/payroll/periods',
  imports: '/api/payroll/imports',
  'hr-summary': '/api/payroll/hr-summary',
  forecast: '/api/payroll/forecast',
  'sync-drive/status': '/api/payroll/sync-drive/status',
})

const CUSTOMS_DRIVE_READ_ROUTES = Object.freeze({
  sources: '/api/inv/customs-drive/sources',
  folders: '/api/inv/customs-drive/folders',
  'check-tasks': '/api/inv/customs-drive/check-tasks',
})

const NAS_READ_ROUTES = Object.freeze({
  status: '/api/nas/status',
  disk: '/api/nas/disk',
  browse: '/api/nas/browse',
})

const SPX_READ_ROUTES = Object.freeze({
  stats: '/api/spx/stats',
  orders: '/api/spx/orders',
  settings: '/api/spx/settings',
  printers: '/api/spx/printers',
  'session/validate': '/api/spx/session/validate',
})

const CLABEL_READ_ROUTES = Object.freeze({
  status: '/api/clabel/status',
  scan: '/api/clabel/scan',
  'sanxuat-devices': '/api/clabel/sanxuat-devices',
  'sanxuat-batches': '/api/clabel/sanxuat-batches',
})

const SCANNER_READ_ROUTES = Object.freeze({
  status: '/api/scanner/status',
  config: '/api/scanner/config',
})

const ZALO_READ_ROUTES = Object.freeze({
  status: '/api/zalo/status',
  threads: '/api/zalo/threads',
  logs: '/api/zalo/logs',
})

const PYMID_READ_ROUTES = Object.freeze({
  catalog: '/api/pymid/catalog',
  staff: '/api/pymid/staff',
  orders: '/api/pymid/orders',
})

const TRAINING_READ_ROUTES = Object.freeze({
  search: '/api/training/search',
  history: '/api/training/history',
  knowledge: '/api/training/knowledge',
  stats: '/api/training/stats',
  'public-leads': '/api/training/public-leads',
})

const STANDARDS_READ_ROUTES = Object.freeze({
  statistics: '/api/standards/statistics',
  search: '/api/standards/search',
  rules: '/api/standards/rules',
  playbooks: '/api/standards/playbooks',
  'hs-mappings': '/api/standards/hs-mappings',
  'testing-labs': '/api/standards/testing-labs',
  'game/state': '/api/standards/game/state',
  'lookup/model': '/api/standards/lookup/model',
  'lookup/tax-code': '/api/standards/lookup/tax-code',
  suggest: '/api/standards/suggest',
  'risk-classification/statistics': '/api/standards/risk-classification/statistics',
  'risk-classification/classify': '/api/standards/risk-classification/classify',
  'risk-classification/catalog': '/api/standards/risk-classification/catalog',
})

function resolveAllowlisted(map, value, fallbackKey, toolName) {
  const key = value === undefined || value === null || value === '' ? fallbackKey : String(value).trim()
  if (!Object.prototype.hasOwnProperty.call(map, key)) {
    throw new Error(`unsupported_resource:${toolName}:${key}`)
  }
  return map[key]
}

function stockRoute(args) {
  const filters = args?.filters || {}
  const report = filters.report === undefined || filters.report === null || filters.report === '' ? 'stock' : String(filters.report).trim()
  if (report === 'card' || report === 'flow') {
    const itemId = args.id ?? filters.item_id
    return [`/api/inv/items/${segment(itemId)}/${report}`, filters]
  }
  return [resolveAllowlisted(STOCK_REPORT_ROUTES, report, 'stock', 'inventory_stock'), filters]
}

const READ_ROUTES = {
  crm_customers_search: () => ['/api/customers'],
  crm_customer_get: ({ args }) => [`/api/customers/${id(args)}`],
  crm_users: () => ['/api/users'],
  crm_orders: () => ['/api/orders'],
  crm_documents_search: ({ args }) => ['/api/documents', { page: args.page, per_page: args.page_size, search: args.query, ...(args.filters || {}) }],
  crm_document_get: ({ args }) => [`/api/documents/${id(args)}`],
  crm_document_verify: ({ args }) => [`/api/documents/${id(args)}/verify`],
  crm_document_download: ({ args }) => [`/api/documents/${id(args)}/download`],
  doc_index_search: ({ args }) => [
    '/api/doc-index/search',
    {
      q: args.query || '',
      limit: args.page_size,
      offset: args.page && args.page_size ? (args.page - 1) * args.page_size : undefined,
      ...(args.filters || {}),
    },
  ],
  doc_index_get: ({ args }) => docIndexReadRoute(args),
  commercial_templates: () => ['/api/quote/templates'],
  commercial_products: () => ['/api/products'],
  commercial_settings: () => ['/api/settings'],
  commercial_logo: () => ['/api/logo'],
  bidding_search: ({ args }) => ['/api/bidding/search', { ...(args.filters || {}), keyword: args.query, page: args.page, page_size: args.page_size }],
  bidding_tender_get: ({ args }) => [`/api/bidding/tenders/${segment(args.id || args.query)}`],
  bidding_tender_analyze: ({ args }) => [`/api/bidding/tenders/${segment(args.id || args.query)}/analyze-ai`],
  bidding_bookmarks: ({ args }) => ['/api/bidding/bookmarks', { status: args.filters?.status, field: args.filters?.field, search: args.query, limit: args.page_size, offset: args.filters?.offset }],
  bidding_watchlists: ({ args }) => ['/api/bidding/watchlist', { is_active: args.filters?.is_active }],
  bidding_contractors: ({ args }) => contractorRoute(args),
  bidding_won_packages: ({ args }) => ['/api/bidding/won-packages', { query: args.query, field: args.filters?.field }],
  bidding_attachments: ({ args }) => [`/api/bidding/tenders/${segment(args.id || args.query)}/attachments`],
  bidding_competitors: ({ args }) => [`/api/bidding/tenders/${segment(args.id || args.query)}/competitors`],
  inventory_warehouses: () => ['/api/inv/warehouses'],
  inventory_items: ({ args }) => {
    if (args.filters?.resource === 'suggest_code') {
      return ['/api/inv/items/suggest-code', { prefix: args.filters?.prefix || 'HH' }]
    }
    return ['/api/inv/items', { q: args.query, ...(args.filters || {}) }]
  },
  inventory_stock: ({ args }) => stockRoute(args),
  inventory_purchases: ({ args }) => ['/api/inv/purchase', args.filters || {}],
  inventory_sales: ({ args }) => ['/api/inv/sale', args.filters || {}],
  inventory_issues: ({ args }) => ['/api/inv/issues', args.filters || {}],
  inventory_production: ({ args }) => ['/api/inv/productions', args.filters || {}],
  inventory_recipes: () => ['/api/inv/recipes'],
  inventory_customs: ({ args }) => ['/api/inv/customs', args.filters || {}],
  tax_status: () => ['/api/tax/session'],
  tax_review: ({ args }) => ['/api/tax/review', args.filters || {}],
  tax_reports: ({ args }) => ['/api/tax/reports', args.filters || {}],
  ihoadon: ({ args }) => [args.filters?.resource === 'drafts' ? '/api/inv/ihoadon/drafts' : '/api/inv/ihoadon/dashboard', args.filters || {}],
  partner_debt_summary: ({ args }) => ['/api/partner-debt/summary', args.filters || {}],
  partner_debt_ledger: ({ args }) => [`/api/partner-debt/partners/${segment(args.id || args.query)}`, args.filters || {}],
  partner_debt_individuals: ({ args }) => ['/api/partner-debt/individuals', args.filters || {}],
  partner_debt_card_reconciliation: ({ args }) => ['/api/partner-debt/card-reconciliation', args.filters || {}],
  partner_debt_customs_reconciliation: ({ args }) => ['/api/partner-debt/customs-reconciliation', args.filters || {}],
  partner_debt_payment_timing: ({ args }) => ['/api/partner-debt/accounting-assist/payment-timing', args.filters || {}],
  partner_debt_financial_revenue: ({ args }) => ['/api/partner-debt/financial-revenue', args.filters || {}],
  partner_debt_financial_revenue_notes: ({ args }) => ['/api/partner-debt/financial-revenue', args.filters || {}],
  payroll: ({ args }) => [resolveAllowlisted(PAYROLL_READ_ROUTES, args.filters?.resource, 'employees', 'payroll'), args.filters || {}],
  email_sync: () => ['/api/inv/email-sync/runs'],
  telegram: () => ['/api/telegram/status'],
  facebook_conversations: ({ args }) => ['/api/facebook/conversations', args.filters || {}],
  customs_drive: ({ args }) => [resolveAllowlisted(CUSTOMS_DRIVE_READ_ROUTES, args.filters?.resource, 'sources', 'customs_drive'), args.filters || {}],
  nas: ({ args }) => [resolveAllowlisted(NAS_READ_ROUTES, args.filters?.resource, 'status', 'nas'), args.filters || {}],
  spx: ({ args }) => [resolveAllowlisted(SPX_READ_ROUTES, args.filters?.resource, 'stats', 'spx'), args.filters || {}],
  spx_print_by_label: ({ args }) => ['/api/spx/stats', args.filters || {}],
  clabel_ble_print: ({ args }) => [resolveAllowlisted(CLABEL_READ_ROUTES, args.filters?.resource, 'status', 'clabel_ble_print'), args.filters || {}],
  scanner_status: ({ args }) => scannerReadRoute(args),
  scanner: ({ args }) => scannerReadRoute(args),
  zalo_read: ({ args }) => zaloReadRoute(args),
  pymid: ({ args }) => [resolveAllowlisted(PYMID_READ_ROUTES, args.filters?.resource, 'catalog', 'pymid'), args.filters || {}],
  training: ({ args }) => [resolveAllowlisted(TRAINING_READ_ROUTES, args.filters?.resource, 'search', 'training'), { q: args.query, ...(args.filters || {}) }],
  ai: () => ['/api/ai/status'],
  standards: ({ args }) => [resolveAllowlisted(STANDARDS_READ_ROUTES, args.filters?.resource, 'statistics', 'standards'), args.filters || {}],
  standards_tqc_status: () => ['/api/standards/tqc/status'],
  standards_tqc_search: ({ args }) => ['/api/standards/tqc/search', {
    q: args.query,
    ...(args.filters || {}),
    page: args.page,
    page_size: args.page_size,
  }],
  standards_tqc_get: ({ args }) => [`/api/standards/tqc/certificates/${segment(args.id || args.query)}`, {
    refresh: args.filters?.refresh,
  }],
  standards_tqc_import_job: ({ args }) => [
    args.filters?.latest ? '/api/standards/tqc/import/jobs/latest' : `/api/standards/tqc/import/jobs/${segment(args.id || args.query)}`,
  ],
  operations_dashboard: () => ['/api/operations/dashboard'],
  inut_crm_job_status: ({ args }) => [`/api/training/jobs/${segment(args.id || args.query)}`],
  hkd_contracts_read: ({ args }) => {
    const resource = String(args?.filters?.resource || 'contracts').trim()
    if (resource === 'partners') return ['/api/hkd/partners', { q: args.query }]
    if (resource === 'detail') return [`/api/hkd/contracts/${id(args)}`]
    if (resource === 'verify') return [`/api/hkd/contracts/${id(args)}/verify-signature`]
    return ['/api/hkd/contracts', { q: args.query, status: args?.filters?.status }]
  },
}

const MUTATION_ROUTES = {
  crm_customer_write: {
    create: ['POST', '/api/customers'], update: ['PATCH', '/api/customers/{id}'], merge: ['POST', '/api/customers/merge'], delete: ['DELETE', '/api/customers/{id}'],
  },
  crm_customer_account: {
    create: ['POST', '/api/customers/{id}/account'], auto: ['POST', '/api/customers/{id}/account-auto'], login_link: ['POST', '/api/customers/{id}/login-link'], reset: ['POST', '/api/users/{id}/password'],
  },
  crm_document_write: {
    assign: ['POST', '/api/documents/{id}/assign'], rename: ['POST', '/api/documents/{id}/rename'], type: ['POST', '/api/documents/{id}/type'], order: ['POST', '/api/documents/{id}/order'], delete: ['DELETE', '/api/documents/{id}'],
  },
  crm_document_sign: { sign: ['POST', '/api/sign'] },
  crm_document_share: { create: ['POST', '/api/documents/{id}/share'] },
  doc_index_write: {
    link: ['POST', '/api/doc-index/documents/{id}/links'],
    unlink: ['DELETE', '/api/doc-index/links/{id}'],
    add_flag: ['POST', '/api/doc-index/documents/{id}/flags'],
    update_flag: ['PATCH', '/api/doc-index/flags/{id}'],
    reindex: ['POST', '/api/doc-index/documents/{id}/reindex'],
    reindex_all: ['POST', '/api/doc-index/reindex-all'],
  },
  crm_orders: { create: ['POST', '/api/orders'], delete: ['DELETE', '/api/orders/{id}'], assign: ['POST', '/api/documents/{id}/order'] },
  crm_users: { training_access: ['PATCH', '/api/users/{id}/training-access'], password: ['POST', '/api/users/{id}/password'] },
  commercial_generate: { quote: ['POST', '/api/quote/generate'], contract: ['POST', '/api/contract/generate'], bbbg: ['POST', '/api/bbbg/generate'], certificate: ['POST', '/api/factory-certificate/generate'] },
  commercial_settings: { update: ['POST', '/api/settings'] },
  commercial_logo: { update: ['POST', '/api/logo'], delete: ['DELETE', '/api/logo'] },
  bidding_bookmarks: { create: ['POST', '/api/bidding/bookmarks'], update: ['PUT', '/api/bidding/bookmarks/{id}'], delete: ['DELETE', '/api/bidding/bookmarks/{id}'] },
  bidding_watchlists: { create: ['POST', '/api/bidding/watchlist'], update: ['PUT', '/api/bidding/watchlist/{id}'], delete: ['DELETE', '/api/bidding/watchlist/{id}'] },
  bidding_watch_scan: { scan: ['POST', '/api/bidding/watchlist/{id}/scan'], scan_all: ['POST', '/api/bidding/scan-all'] },
  inventory_items: { create: ['POST', '/api/inv/items'], update: ['PATCH', '/api/inv/items/{id}'], merge: ['POST', '/api/inv/items/merge'] },
  inventory_purchases: { create: ['POST', '/api/inv/purchase'], update: ['PATCH', '/api/inv/purchase/{id}'], post: ['POST', '/api/inv/purchase/{id}/post'], void: ['POST', '/api/inv/purchase/{id}/void'], delete: ['DELETE', '/api/inv/purchase/{id}'], recalc: ['POST', '/api/inv/purchase/{id}/recalc-totals'] },
  inventory_sales: { create: ['POST', '/api/inv/sale'], update: ['PATCH', '/api/inv/sale/{id}'], generate: ['POST', '/api/inv/sale/{id}/generate'], delete: ['DELETE', '/api/inv/sale/{id}'] },
  inventory_issues: { create: ['POST', '/api/inv/issues'], update: ['PATCH', '/api/inv/issues/{id}'], post: ['POST', '/api/inv/issues/{id}/post'], void: ['POST', '/api/inv/issues/{id}/void'], delete: ['DELETE', '/api/inv/issues/{id}'] },
  inventory_production: { create: ['POST', '/api/inv/productions'], update: ['PATCH', '/api/inv/productions/{id}'], post: ['POST', '/api/inv/productions/{id}/post'], void: ['POST', '/api/inv/productions/{id}/void'], delete: ['DELETE', '/api/inv/productions/{id}'] },
  inventory_recipes: { create: ['POST', '/api/inv/recipes'], update: ['PATCH', '/api/inv/recipes/{id}'], delete: ['DELETE', '/api/inv/recipes/{id}'], describe: ['POST', '/api/inv/recipes/{id}/describe'] },
  inventory_customs: { create: ['POST', '/api/inv/customs'], update: ['PATCH', '/api/inv/customs/{id}'], post: ['POST', '/api/inv/customs/{id}/post'], void: ['POST', '/api/inv/customs/{id}/void'], delete: ['DELETE', '/api/inv/customs/{id}'] },
  inventory_import_export: { opening_import: ['POST', '/api/inv/opening/import'], purchase_import_url: ['POST', '/api/inv/purchase/import-url'], purchase_sync_nas: ['POST', '/api/inv/purchase/sync-nas'], sale_import_url: ['POST', '/api/inv/sale/import-url'] },
  tax_sync: { sync: ['POST', '/api/tax/sync'], auto_sync: ['POST', '/api/tax/auto-sync'], job: ['POST', '/api/jobs/tax-sync/run'] },
  tax_review: { upload: ['POST', '/api/tax/review/upload'], delete: ['DELETE', '/api/tax/review/{id}'] },
  tax_reports: { generate: ['POST', '/api/tax/reports/{id}/generate'], lock: ['POST', '/api/tax/reports/{id}/lock'] },
  ihoadon: { sync: ['POST', '/api/ihoadon/customer-sync'], draft_sync: ['POST', '/api/inv/ihoadon/drafts/{id}/sync-to-crm'], deliver: ['POST', '/api/inv/ihoadon/drafts/deliver'] },
  partner_debt_financial_revenue_notes: {
    create: ['POST', '/api/partner-debt/financial-revenue/notes'],
    update: ['PATCH', '/api/partner-debt/financial-revenue/notes/{id}'],
    delete: ['DELETE', '/api/partner-debt/financial-revenue/notes/{id}'],
  },
  payroll: { create_employee: ['POST', '/api/payroll/employees'], create_period: ['POST', '/api/payroll/periods'], review: ['POST', '/api/payroll/periods/{id}/review'], lock: ['POST', '/api/payroll/periods/{id}/lock'], payment: ['POST', '/api/payroll/payments'], sync_drive: ['POST', '/api/payroll/sync-drive'] },
  hkd_contracts: {
    create_partner: ['POST', '/api/hkd/partners'],
    update_partner: ['PUT', '/api/hkd/partners/{id}'],
    create_contract: ['POST', '/api/hkd/contracts'],
    update_contract: ['PUT', '/api/hkd/contracts/{id}'],
    reuse_ekyc: ['POST', '/api/hkd/contracts/{id}/reuse-owner-ekyc'],
    unlock_owner: ['POST', '/api/hkd/contracts/{id}/unlock-owner'],
    sign_inut: ['POST', '/api/hkd/contracts/{id}/sign-inut'],
    sync_drive: ['POST', '/api/hkd/contracts/{id}/sync-drive'],
  },
  email_sync: { update_settings: ['POST', '/api/inv/email-sync/settings'], test: ['POST', '/api/inv/email-sync/test'], run: ['POST', '/api/inv/email-sync/run'] },
  telegram: { connect: ['POST', '/api/telegram/connect'], disconnect: ['DELETE', '/api/telegram/connection'], send: ['POST', '/api/telegram/send'], notify: ['POST', '/api/telegram/send'] },
  zalo_thread_update: {
    update: ['PATCH', '/api/zalo/threads/{id}'],
  },
  zalo_send: {
    send_text: ['POST', '/api/zalo/send-text'],
    send_document: ['POST', '/api/zalo/send-document/{id}'],
    clear_composer: ['POST', '/api/zalo/composer/clear'],
  },
  customs_drive: { sync: ['POST', '/api/inv/customs-drive/sync/{id}'], assign: ['POST', '/api/inv/customs-drive/folders/{id}/assign'], review: ['POST', '/api/inv/customs-drive/folders/{id}/review'] },
  nas: { test: ['POST', '/api/nas/test'], sync_all: ['POST', '/api/nas/sync-all'] },
  spx: { settings: ['POST', '/api/spx/settings'], test: ['POST', '/api/spx/test-connection'], sync: ['POST', '/api/spx/sync-orders'], quick_print: ['POST', '/api/spx/quick-print'], print_by_label: ['POST', '/api/spx/quick-print'], print: ['POST', '/api/spx/orders/{id}/print-remote'], cancel: ['POST', '/api/spx/orders/{id}/cancel'] },
  spx_print_by_label: { print: ['POST', '/api/spx/quick-print'], quick_print: ['POST', '/api/spx/quick-print'], print_by_label: ['POST', '/api/spx/quick-print'], execute: ['POST', '/api/spx/quick-print'] },
  clabel_ble_print: {
    print: ['POST', '/api/clabel/print'],
    execute: ['POST', '/api/clabel/print'],
    print_m3_vnmap: ['POST', '/api/clabel/print-m3-vnmap'],
    print_usb_hub: ['POST', '/api/clabel/print-usb-hub'],
    print_hub7: ['POST', '/api/clabel/print-hub7'],
    print_relay4ch: ['POST', '/api/clabel/print-relay4ch'],
    print_router_wifi: ['POST', '/api/clabel/print-router-wifi'],
    print_rs485_stick: ['POST', '/api/clabel/print-rs485-stick'],
    scan: ['POST', '/api/clabel/scan'],
    print_tspl: ['POST', '/api/clabel/print-tspl'],
  },
  scanner: {
    status: ['GET', '/api/scanner/status'],
    job_status: ['GET', '/api/scanner/jobs/{id}'],
    session: ['GET', '/api/scanner/sessions/{id}'],
    scan: ['POST', '/api/scanner/jobs'],
    save: ['POST', '/api/scanner/sessions/{id}/save'],
    cancel: ['POST', '/api/scanner/jobs/{id}/cancel'],
    ocr_title: ['POST', '/api/scanner/sessions/{id}/ocr-title'],
    discard: ['DELETE', '/api/scanner/sessions/{id}'],
  },
  pymid: { create_staff: ['POST', '/api/pymid/staff'], create_order: ['POST', '/api/pymid/orders'], submit: ['POST', '/api/pymid/orders/{id}/submit'], approve: ['POST', '/api/pymid/orders/{id}/approve'] },
  training: { ask: ['POST', '/api/training/ask'], knowledge_create: ['POST', '/api/training/knowledge'], knowledge_update: ['PATCH', '/api/training/knowledge/{id}'], knowledge_delete: ['DELETE', '/api/training/knowledge/{id}'] },
  ai: { test: ['POST', '/api/ai/test'], narrative: ['POST', '/api/ai/quote-narrative'] },
  standards: { generate_pdf: ['POST', '/api/standards/generate-cr-declaration/pdf'], generate_docx: ['POST', '/api/standards/generate-cr-declaration/docx'], game_complete: ['POST', '/api/standards/game/complete'], game_note: ['POST', '/api/standards/game/note'], game_reset: ['POST', '/api/standards/game/reset'] },
  standards_tqc_import: { import: ['POST', '/api/standards/tqc/import'] },
  standards_tqc_import_retry: { retry: ['POST', '/api/standards/tqc/import/jobs/{id}/retry'] },
}

function id(args) {
  const value = args.id ?? args.payload?.id
  if (value === undefined || value === null || value === '') throw new Error('id is required for this operation')
  return segment(value)
}

function segment(value) {
  const text = String(value ?? '').trim()
  if (
    !text ||
    text === '.' ||
    text === '..' ||
    text.includes('..') ||
    text.includes('/') ||
    text.includes('\\') ||
    /%2e|%2f|%5c/i.test(text) ||
    !/^[A-Za-z0-9._-]+$/.test(text)
  ) {
    throw new Error('invalid path identifier')
  }
  return encodeURIComponent(text)
}

function contractorRoute(args) {
  if (args.filters?.resource === 'profile' || args.id) return [`/api/bidding/contractors/${segment(args.id || args.query)}`]
  return ['/api/bidding/contractors/search', { query: args.query || '' }]
}

function docIndexReadRoute(args) {
  const filters = args?.filters || {}
  const resource = String(filters.resource || '').trim()
  if (resource === 'coverage') return ['/api/doc-index/coverage', { year: filters.year }]
  if (resource === 'flags') return ['/api/doc-index/flags', { status: filters.status, severity: filters.severity, rule_code: filters.rule_code, limit: args.page_size }]
  if (resource === 'taxonomy') return ['/api/doc-index/taxonomy']
  return [`/api/doc-index/documents/${id(args)}`]
}

function scannerReadRoute(args) {
  const resource = String(args?.filters?.resource || '').trim()
  if (resource === 'job_status' || resource === 'job') {
    return [`/api/scanner/jobs/${segment(args.id || args.query || args.filters?.job_id)}`]
  }
  if (resource === 'session') {
    return [`/api/scanner/sessions/${segment(args.id || args.query || args.filters?.session_id)}`]
  }
  return [resolveAllowlisted(SCANNER_READ_ROUTES, resource, 'status', 'scanner_status')]
}

function zaloReadRoute(args) {
  const filters = args?.filters || {}
  const resource = String(filters.resource || 'status').trim()
  if (resource === 'search') {
    return ['/api/zalo/search', { q: args.query || filters.q || '' }]
  }
  if (resource === 'messages') {
    const tid = args.id ?? filters.thread_id ?? args.query
    return [`/api/zalo/threads/${segment(tid)}/messages`, {
      limit: filters.limit,
      scroll_up_steps: filters.scroll_up_steps,
      expected_name: filters.expected_name,
    }]
  }
  if (resource === 'threads') {
    return ['/api/zalo/threads', {
      limit: filters.limit,
      unread_only: filters.unread_only,
      cached: filters.cached,
      q: args.query ?? filters.q,
      tag: filters.tag,
      customer_id: filters.customer_id,
      due_only: filters.due_only,
    }]
  }
  if (resource === 'logs') {
    return ['/api/zalo/logs', { thread_id: filters.thread_id || args.id, limit: filters.limit }]
  }
  return [resolveAllowlisted(ZALO_READ_ROUTES, resource, 'status', 'zalo_read')]
}

function buildMutationRequest(toolName, args) {
  const routes = MUTATION_ROUTES[toolName]
  if (!routes) throw new Error(`unsupported_mutation_tool:${toolName}`)
  const operation = String(args.operation || '').trim()
  const mapping = routes[operation]
  if (!mapping) throw new Error(`unsupported_operation:${toolName}:${operation}`)
  const [method, template] = mapping
  const path = template.replace(/{id}/g, () => id(args))
  return { method, path, body: (method === 'DELETE' || method === 'GET') ? undefined : normalizePayload(toolName, args.payload || {}) }
}

function normalizePayload(toolName, source) {
  const payload = { ...source }
  if (toolName !== 'tax_sync') return payload

  // The MCP API uses readable date names while KSP's tax endpoints retain
  // their legacy Vietnamese request keys.
  const aliases = [
    ['tu', ['from_date', 'from', 'start_date']],
    ['den', ['to_date', 'to', 'end_date']],
  ]
  for (const [backendKey, keys] of aliases) {
    if (payload[backendKey] === undefined) {
      const alias = keys.find((key) => payload[key] !== undefined)
      if (alias) payload[backendKey] = payload[alias]
    }
    for (const key of keys) delete payload[key]
  }
  return payload
}

export class BackendClient {
  constructor({ baseUrl, username, password, bearerToken, timeoutMs = 30_000, fetchImpl = globalThis.fetch } = {}) {
    this.baseUrl = String(baseUrl || 'http://127.0.0.1:2032').replace(/\/$/, '')
    this.username = username || ''
    this.password = password || ''
    this.bearerToken = bearerToken || ''
    this.timeoutMs = Number(timeoutMs) > 0 ? Number(timeoutMs) : 30_000
    this.fetchImpl = fetchImpl
    this.cookie = ''
  }

  async login() {
    if (this.bearerToken) return { ok: true, auth: 'mcp-bearer' }
    if (!this.username || !this.password) throw new Error('backend credentials are not configured')
    const response = await this.fetchImpl(`${this.baseUrl}/api/login`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ username: this.username, password: this.password }),
      signal: AbortSignal.timeout(this.timeoutMs),
    })
    if (!response.ok) throw new Error(`backend_login_failed:${response.status}`)
    const cookies = typeof response.headers.getSetCookie === 'function' ? response.headers.getSetCookie() : []
    this.cookie = cookies.map((value) => value.split(';', 1)[0]).join('; ')
    return response.json()
  }

  async request(path, { method = 'GET', query = {}, body, raw = false, retry = true } = {}) {
    const rawPath = String(path || '')
    if (!rawPath.startsWith('/api/') || rawPath.includes('..') || rawPath.includes('\\') || /%2e|%2f|%5c/i.test(rawPath)) {
      throw new Error(`invalid_path:${rawPath}`)
    }
    const expectedOrigin = new URL(this.baseUrl).origin
    const url = new URL(rawPath, `${this.baseUrl}/`)
    if (url.origin !== expectedOrigin || !url.pathname.startsWith('/api/')) {
      throw new Error(`invalid_path:${rawPath}`)
    }
    if (!this.cookie) await this.login()
    for (const [key, value] of Object.entries(query || {})) {
      if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
    }
    const headers = { accept: raw ? '*/*' : 'application/json' }
    if (this.cookie) headers.cookie = this.cookie
    if (this.bearerToken) headers.authorization = `Bearer ${this.bearerToken}`
    let requestBody = body
    if (body !== undefined && body !== null && !(body instanceof FormData) && !(body instanceof Blob)) {
      headers['content-type'] = 'application/json'
      requestBody = JSON.stringify(body)
    }
    const response = await this.fetchImpl(url, {
      method,
      headers,
      body: requestBody,
      signal: AbortSignal.timeout(this.timeoutMs),
    })
    if (response.status === 401 && retry) {
      await this.login()
      return this.request(path, { method, query, body, raw, retry: false })
    }
    if (!response.ok) {
      const detail = await response.text()
      const error = new Error(`backend_request_failed:${response.status}`)
      error.status = response.status
      error.detail = detail.slice(0, 1000)
      throw error
    }
    if (raw) return { body: await response.arrayBuffer(), contentType: response.headers.get('content-type') || 'application/octet-stream' }
    const text = await response.text()
    return text ? JSON.parse(text) : { ok: true }
  }

  async dispatch(toolName, args) {
    const special = this.#specialRequest(toolName, args)
    if (special) return this.request(special.path, { method: special.method, query: special.query, body: special.body })
    const resolver = READ_ROUTES[toolName]
    if (resolver && !args?.operation) {
      const resolved = resolver({ args })
      const [path, query = {}] = resolved
      const result = await this.request(path, { query })
      if (toolName === 'crm_customers_search' && args?.query && Array.isArray(result)) {
        const needle = String(args.query).trim().toLocaleLowerCase()
        return result.filter((customer) => [customer.name, customer.tax_code, customer.contact, customer.address, customer.email]
          .filter(Boolean).some((value) => String(value).toLocaleLowerCase().includes(needle)))
      }
      return result
    }
    const mutation = buildMutationRequest(toolName, args)
    return this.request(mutation.path, { method: mutation.method, body: mutation.body })
  }

  #specialRequest(toolName, args) {
    const filters = args?.filters || {}
    if (toolName === 'bidding_tender_analyze') {
      return { method: 'POST', path: `/api/bidding/tenders/${segment(args.id || args.query)}/analyze-ai`, body: { custom_context: filters.custom_context || '' } }
    }
    if (toolName === 'commercial_preview') {
      const resource = filters.resource || 'quote'
      const paths = { quote: '/api/quote/preview', contract: '/api/contract/preview', bbbg: '/api/bbbg/preview', certificate: '/api/factory-certificate/preview' }
      if (!paths[resource]) throw new Error(`unsupported_preview:${resource}`)
      return { method: 'POST', path: paths[resource], body: filters.payload || {} }
    }
    if (toolName === 'commercial_invoice_parse') {
      return { method: 'POST', path: '/api/invoice/parse', body: filters.payload || {} }
    }
    if (toolName === 'tax_sync' && args?.operation === 'auto_sync') {
      const payload = args.payload || {}
      const query = {}
      const fromDate = payload.from_date ?? payload.from ?? payload.start_date ?? payload.tu
      const toDate = payload.to_date ?? payload.to ?? payload.end_date ?? payload.den
      if (fromDate !== undefined) query.from_date = fromDate
      if (toDate !== undefined) query.to_date = toDate
      if (payload.days_back !== undefined) query.days_back = payload.days_back
      if (payload.do_import !== undefined) query.do_import = payload.do_import
      if (payload.send_telegram !== undefined) query.send_telegram = payload.send_telegram
      return { method: 'POST', path: '/api/tax/auto-sync', query }
    }
    if (toolName === 'inventory_items' && args?.operation === 'merge') {
      const payload = args.payload || {}
      return {
        method: 'POST',
        path: '/api/inv/items/merge',
        query: { source_id: payload.source_id, target_id: payload.target_id },
      }
    }
    if (toolName === 'tax_status' && filters.resource) {
      const resources = { credentials: '/api/tax/credentials', session: '/api/tax/session', policy: '/api/tax/policy', auto_sync: '/api/tax/auto-sync/status' }
      if (!resources[filters.resource]) throw new Error(`unsupported_tax_status:${filters.resource}`)
      return { method: 'GET', path: resources[filters.resource] }
    }
    return null
  }
}
