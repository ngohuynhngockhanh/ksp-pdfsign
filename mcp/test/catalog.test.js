import test from 'node:test'
import assert from 'node:assert/strict'

import { getToolDefinition, toolDefinitions, toolNames } from '../src/catalog.js'

test('catalog exposes the complete typed KSP surface without duplicate names', () => {
  assert.ok(toolDefinitions.length >= 50)
  assert.equal(new Set(toolNames).size, toolNames.length)
  assert.ok(toolNames.includes('inut_crm_health'))
  assert.ok(toolNames.includes('crm_customers_search'))
  assert.ok(toolNames.includes('bidding_search'))
  assert.ok(toolNames.includes('inventory_stock'))
  assert.ok(toolNames.includes('tax_sync'))
  assert.ok(toolNames.includes('partner_debt_summary'))
  assert.ok(toolNames.includes('partner_debt_ledger'))
  assert.ok(toolNames.includes('partner_debt_individuals'))
  assert.ok(toolNames.includes('partner_debt_card_reconciliation'))
  assert.ok(toolNames.includes('partner_debt_customs_reconciliation'))
  assert.ok(toolNames.includes('partner_debt_payment_timing'))
  assert.ok(toolNames.includes('partner_debt_financial_revenue'))
  assert.ok(toolNames.includes('partner_debt_financial_revenue_notes'))
  assert.equal(getToolDefinition('partner_debt_financial_revenue').execution, 'read')
  assert.equal(getToolDefinition('partner_debt_financial_revenue_notes').execution, 'prepare_execute')
  assert.equal(getToolDefinition('partner_debt_financial_revenue_notes').access, 'write')
  assert.ok(toolNames.includes('hkd_contracts_read'))
  assert.ok(toolNames.includes('hkd_contracts'))
  assert.ok(toolNames.includes('spx'))
  assert.ok(toolNames.includes('scanner_status'))
  assert.ok(toolNames.includes('scanner'))
  assert.ok(toolNames.includes('zalo_read'))
  assert.ok(toolNames.includes('zalo_thread_update'))
  assert.ok(toolNames.includes('zalo_send'))
  assert.equal(getToolDefinition('zalo_read').execution, 'read')
  assert.equal(getToolDefinition('zalo_thread_update').execution, 'prepare_execute')
  assert.equal(getToolDefinition('zalo_thread_update').access, 'write')
  assert.equal(getToolDefinition('zalo_send').execution, 'prepare_execute')
  assert.equal(getToolDefinition('zalo_send').access, 'high_risk')
  assert.ok(toolNames.includes('standards_tqc_status'))
  assert.ok(toolNames.includes('standards_tqc_search'))
  assert.ok(toolNames.includes('standards_tqc_get'))
  assert.ok(toolNames.includes('standards_tqc_import'))
  assert.ok(toolNames.includes('standards_tqc_import_job'))
  assert.ok(toolNames.includes('standards_tqc_import_retry'))

  for (const definition of toolDefinitions) {
    assert.match(definition.name, /^[a-z][a-z0-9_]+$/)
    assert.ok(definition.description.length >= 20)
    assert.ok(definition.inputSchema)
    assert.ok(['read', 'write', 'high_risk'].includes(definition.access))
    assert.ok(['read', 'prepare_execute'].includes(definition.execution))
  }

  assert.equal(getToolDefinition('missing_tool'), undefined)
  assert.equal(getToolDefinition('standards_tqc_import').execution, 'prepare_execute')
  assert.equal(getToolDefinition('standards_tqc_import_job').execution, 'read')
  assert.equal(getToolDefinition('standards_tqc_import_retry').execution, 'prepare_execute')
  assert.equal(getToolDefinition('standards_tqc_get').inputSchema.safeParse({}).success, false)
  assert.equal(getToolDefinition('standards_tqc_search').inputSchema.safeParse({ filters: { model: 'T27G16' } }).success, true)
  assert.equal(getToolDefinition('standards_tqc_import').inputSchema.safeParse({
    mode: 'prepare', operation: 'delete', payload: { entries: [] },
  }).success, false)
})
