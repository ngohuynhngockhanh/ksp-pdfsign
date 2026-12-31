import test from 'node:test'
import assert from 'node:assert/strict'

import { BackendClient } from '../src/backend-client.js'

function response(status, body, headers = {}) {
  return new Response(body === undefined ? '' : JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json', ...headers },
  })
}

test('backend client logs in, preserves the cookie, and retries once after 401', async () => {
  const calls = []
  const fetchImpl = async (url, options) => {
    calls.push({ url: String(url), options })
    if (String(url).endsWith('/api/login')) return response(200, { ok: true }, { 'set-cookie': 'ksp_session=fixture; Path=/; HttpOnly' })
    if (calls.length === 2) return response(401, { detail: 'expired' })
    return response(200, { items: [] })
  }
  const client = new BackendClient({ baseUrl: 'http://127.0.0.1:2032', username: 'admin', password: 'fixture', fetchImpl })
  const result = await client.dispatch('crm_customers_search', { query: 'inut', page: 1, page_size: 10 })
  assert.deepEqual(result, { items: [] })
  assert.equal(calls.filter((call) => call.url.endsWith('/api/login')).length, 2)
  assert.match(calls.at(-1).options.headers.cookie, /ksp_session=fixture/)
})

test('backend client rejects path traversal identifiers before any request', async () => {
  const client = new BackendClient({ fetchImpl: async () => response(200, {}) })
  await assert.rejects(() => client.dispatch('crm_customer_get', { id: '../users/1' }), /invalid path identifier/)
})

test('backend client maps mutation operations to explicit allowlisted routes', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })
  await client.dispatch('bidding_bookmarks', { operation: 'update', payload: { id: 9, note: 'hello' } })
  assert.equal(calls.at(-1).options.method, 'PUT')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/bidding/bookmarks/9')
  await assert.rejects(() => client.dispatch('bidding_bookmarks', { operation: 'drop_database', payload: {} }), /unsupported_operation/)
})

test('customer search applies accent-neutral filtering over the admin customer list', async () => {
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url) => {
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, [
        { name: 'Công ty INUT', tax_code: '4401053694', contact: '' },
        { name: 'Nhà cung cấp khác', tax_code: '0100000000', contact: '' },
      ])
    },
  })
  const result = await client.dispatch('crm_customers_search', { query: 'inut' })
  assert.equal(result.length, 1)
  assert.equal(result[0].tax_code, '4401053694')
})

test('special POST-backed read tools use the correct backend methods', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })
  await client.dispatch('bidding_tender_analyze', { query: 'IB2600001001-00', filters: { custom_context: 'test' } })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.match(calls.at(-1).url, /analyze-ai$/)
  await client.dispatch('commercial_preview', { filters: { resource: 'quote', payload: { items: [] } } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/quote/preview')
})

test('tax sync maps user-friendly date fields to the backend period schema', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('tax_sync', {
    operation: 'sync',
    payload: { from_date: '2026-08-01', to_date: '2026-08-24', do_import: true },
  })

  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/tax/sync')
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), {
    tu: '2026-08-01',
    den: '2026-08-24',
    do_import: true,
  })
})

test('tax auto-sync sends explicit date ranges as query parameters', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('tax_sync', {
    operation: 'auto_sync',
    payload: { from_date: '2026-08-01', to_date: '2026-08-24', do_import: true, send_telegram: false },
  })

  const request = calls.at(-1)
  assert.equal(request.url, 'http://127.0.0.1:2032/api/tax/auto-sync?from_date=2026-08-01&to_date=2026-08-24&do_import=true&send_telegram=false')
  assert.equal(request.options.body, undefined)
})

test('TQC MCP routes search, exact lookup, and bounded import', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('standards_tqc_status', {})
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/status')

  await client.dispatch('standards_tqc_search', { query: 'T27G16', filters: { manufacturer: 'TOMKO', page: 2 } })
  assert.match(calls.at(-1).url, /\/api\/standards\/tqc\/search\?/)
  assert.match(calls.at(-1).url, /q=T27G16/)
  assert.match(calls.at(-1).url, /manufacturer=TOMKO/)

  await client.dispatch('standards_tqc_get', { id: 'C0955191224AE15A3', filters: { refresh: true } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/certificates/C0955191224AE15A3?refresh=true')

  await client.dispatch('standards_tqc_import', {
    operation: 'import',
    payload: { entries: [{ certificate_no: 'C0955191224AE15A3' }] },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/import')
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), { entries: [{ certificate_no: 'C0955191224AE15A3' }] })

  await client.dispatch('standards_tqc_import_job', { id: 42 })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/import/jobs/42')

  await client.dispatch('standards_tqc_import_job', { filters: { latest: true } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/import/jobs/latest')

  await client.dispatch('standards_tqc_import_retry', {
    operation: 'retry',
    payload: { id: 42 },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/standards/tqc/import/jobs/42/retry')

  await client.dispatch('partner_debt_summary', {
    filters: { ledger_type: 'ar_131', from_date: '2026-01-01', to_date: '2026-12-31' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/summary?ledger_type=ar_131&from_date=2026-01-01&to_date=2026-12-31')

  await client.dispatch('partner_debt_ledger', {
    id: '2800817718',
    filters: { ledger_type: 'ar_131', from_date: '2026-01-01' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/partners/2800817718?ledger_type=ar_131&from_date=2026-01-01')

  await client.dispatch('partner_debt_individuals', {
    filters: { from_date: '2026-01-01', to_date: '2026-12-31', q: 'Loc' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/individuals?from_date=2026-01-01&to_date=2026-12-31&q=Loc')

  await client.dispatch('partner_debt_card_reconciliation', {
    filters: { from_date: '2026-01-01', to_date: '2026-12-31' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/card-reconciliation?from_date=2026-01-01&to_date=2026-12-31')

  await client.dispatch('partner_debt_customs_reconciliation', {
    filters: { from_date: '2026-01-01', to_date: '2026-12-31' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/customs-reconciliation?from_date=2026-01-01&to_date=2026-12-31')

  await client.dispatch('partner_debt_payment_timing', {
    filters: { from_date: '2026-01-01', to_date: '2026-12-31', include_under_threshold: false },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/accounting-assist/payment-timing?from_date=2026-01-01&to_date=2026-12-31&include_under_threshold=false')

  await client.dispatch('partner_debt_financial_revenue', {
    filters: { from_date: '2026-01-01', to_date: '2026-12-31', bank_code: 'TCB' },
  })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/financial-revenue?from_date=2026-01-01&to_date=2026-12-31&bank_code=TCB')

  await client.dispatch('partner_debt_financial_revenue_notes', {
    operation: 'create',
    payload: { entry_date: '2026-12-31', kind: 'demand_interest', amount: 4500, include_in_total: true, title: 'Lai T12' },
  })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/financial-revenue/notes')

  await client.dispatch('partner_debt_financial_revenue_notes', {
    operation: 'update',
    id: '7',
    payload: { amount: 5000 },
  })
  assert.equal(calls.at(-1).options.method, 'PATCH')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/financial-revenue/notes/7')

  await client.dispatch('partner_debt_financial_revenue_notes', {
    operation: 'delete',
    id: '7',
  })
  assert.equal(calls.at(-1).options.method, 'DELETE')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/partner-debt/financial-revenue/notes/7')

  await assert.rejects(() => client.dispatch('partner_debt_financial_revenue_notes', { operation: 'delete', id: '../7' }), /invalid path identifier/)

  await assert.rejects(() => client.dispatch('partner_debt_ledger', { id: '../secret' }), /invalid path identifier/)
})

test('scanner MCP routes status, job polling, scan, save, and cancel safely', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('scanner_status', {})
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/scanner/status')

  await client.dispatch('scanner_status', { id: 'abc123def4567890', filters: { resource: 'job_status' } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/scanner/jobs/abc123def4567890')

  await client.dispatch('scanner', { operation: 'scan', payload: { source: 'adf_duplex', dpi: 300, auto_save: true } })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/scanner/jobs')

  await client.dispatch('scanner', { operation: 'save', payload: { id: 'sess001122334455', title: 'Hop dong' } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/scanner/sessions/sess001122334455/save')

  await client.dispatch('scanner', { operation: 'cancel', payload: { id: 'job0011223344556' } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/scanner/jobs/job0011223344556/cancel')

  await client.dispatch('scanner', { operation: 'status', payload: {} })
  assert.equal(calls.at(-1).options.method, 'GET')
  assert.equal(calls.at(-1).options.body, undefined)

  await assert.rejects(() => client.dispatch('scanner', { operation: 'save', payload: { id: '../escape' } }), /invalid path identifier/)
})

test('clabel_ble_print MCP routes M3 VNMap factory label print_m3_vnmap safely', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('clabel_ble_print', {
    operation: 'print_m3_vnmap',
    payload: { device_id: 'M3_122026_002', ble_pin: '482910', node_type: 'M3', print_remote: false },
  })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/clabel/print-m3-vnmap')
})

test('clabel_ble_print MCP routes post-production suite labels safely', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  for (const [op, path] of [
    ['print_usb_hub', '/api/clabel/print-usb-hub'],
    ['print_hub7', '/api/clabel/print-hub7'],
    ['print_relay4ch', '/api/clabel/print-relay4ch'],
    ['print_router_wifi', '/api/clabel/print-router-wifi'],
    ['print_rs485_stick', '/api/clabel/print-rs485-stick'],
  ]) {
    await client.dispatch('clabel_ble_print', {
      operation: op,
      payload: { device_id: 'inut_206_44', print_remote: false },
    })
    assert.equal(calls.at(-1).options.method, 'POST')
    assert.equal(calls.at(-1).url, `http://127.0.0.1:2032${path}`)
  }
})

test('inventory_items MCP routes suggest_code prefix, rename update, and merge query params', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('inventory_items', { filters: { resource: 'suggest_code', prefix: 'TP' } })
  assert.equal(calls.at(-1).options.method, 'GET')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/inv/items/suggest-code?prefix=TP')

  await client.dispatch('inventory_items', { operation: 'update', payload: { id: 12, ma_hang: 'HH601' } })
  assert.equal(calls.at(-1).options.method, 'PATCH')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/inv/items/12')
  assert.deepEqual(JSON.parse(calls.at(-1).options.body), { id: 12, ma_hang: 'HH601' })

  await client.dispatch('inventory_items', { operation: 'merge', payload: { source_id: 66, target_id: 52 } })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/inv/items/merge?source_id=66&target_id=52')
})

test('zalo_read and zalo_send MCP routes enforce allowlist and map exact endpoints', async () => {
  const calls = []
  const client = new BackendClient({
    username: 'admin',
    password: 'fixture',
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options })
      if (String(url).endsWith('/api/login')) return response(200, {}, { 'set-cookie': 'ksp_session=fixture' })
      return response(200, { ok: true })
    },
  })

  await client.dispatch('zalo_read', { filters: { resource: 'status' } })
  assert.equal(calls.at(-1).options.method, 'GET')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/status')

  await client.dispatch('zalo_read', { filters: { resource: 'search' }, query: 'pymid' })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/search?q=pymid')

  await client.dispatch('zalo_read', { filters: { resource: 'messages', limit: 10 }, id: 'g4964393890029411107' })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/threads/g4964393890029411107/messages?limit=10')

  await client.dispatch('zalo_read', { filters: { resource: 'threads', unread_only: true } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/threads?unread_only=true')

  await client.dispatch('zalo_read', { filters: { resource: 'threads', tag: 'iNut PC', due_only: true }, query: 'duy' })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/threads?q=duy&tag=iNut+PC&due_only=true')

  await client.dispatch('zalo_thread_update', { operation: 'update', payload: { id: '3292352860996020086', add_tags: ['iNut PC'], customer_id: 27 } })
  assert.equal(calls.at(-1).options.method, 'PATCH')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/threads/3292352860996020086')

  await client.dispatch('zalo_read', { filters: { resource: 'logs', limit: 5 } })
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/logs?limit=5')

  await assert.rejects(
    () => client.dispatch('zalo_read', { filters: { resource: '../settings' } }),
    /unsupported_resource/,
  )
  await assert.rejects(
    () => client.dispatch('zalo_read', { filters: { resource: 'messages' }, id: '../secret' }),
    /invalid path identifier/,
  )

  await client.dispatch('zalo_send', { operation: 'send_text', payload: { thread_id: 'self', text: 'hi', dry_run: true } })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/send-text')

  await client.dispatch('zalo_send', { operation: 'send_document', payload: { id: 492, thread_id: 'self', dry_run: true } })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/send-document/492')

  await client.dispatch('zalo_send', { operation: 'clear_composer', payload: {} })
  assert.equal(calls.at(-1).options.method, 'POST')
  assert.equal(calls.at(-1).url, 'http://127.0.0.1:2032/api/zalo/composer/clear')
})
