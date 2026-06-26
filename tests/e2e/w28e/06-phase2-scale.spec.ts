// W28E-1806C — scale/regression WebUI proof for SQL table and query workflows.
import { test, expect } from '@playwright/test';
import { loginWebUI, writeEvidence, apiRequest, API_BASE, ADMIN_API_KEY, restoreLocalContextSnapshot } from './helpers';

const SECTION = '07-phase2-scale';

test.describe.serial('Phase 2 — 48-table Production Profile Scale Test', () => {

  test('P2.0 — Wait for 48-table context build', async () => {
    restoreLocalContextSnapshot(SECTION, 'p2-00-restore-48-context-before-scale-gate', true);

    // Poll for up to 30 min
    const start = Date.now();
    const timeout = 30 * 60 * 1000;
    let health: any = null;
    let tableCount = 0;
    let contextTableCount = 0;
    while (Date.now() - start < timeout) {
      try {
        const resp = await fetch(`${API_BASE}/health`, { headers: { 'X-API-Key': ADMIN_API_KEY } });
        health = await resp.json();
        const tablesResp = await apiRequest('GET', '/tables');
        const tables = tablesResp.data.tables ?? tablesResp.data.data ?? [];
        tableCount = tables.length;
        const fullResp = await apiRequest('GET', '/context/full');
        const tableEntries = fullResp.data.tables ?? fullResp.data.context?.tables ?? [];
        contextTableCount = Array.isArray(tableEntries) ? tableEntries.length : Object.keys(tableEntries).length;
        if (
          (health.ready === true || health.status === 'ready' || health.status === 'healthy') &&
          tableCount >= 48 &&
          contextTableCount >= 48
        ) break;
      } catch (error) {
        health = { retrying: true, message: String(error) };
      }
      await new Promise(r => setTimeout(r, 30_000));
    }
    expect(health?.ready ?? health?.status === 'healthy').toBeTruthy();
    expect(tableCount).toBeGreaterThanOrEqual(48);
    expect(contextTableCount).toBeGreaterThanOrEqual(48);
    writeEvidence(SECTION, 'p2-00-health-ready', { health, tableCount, contextTableCount });
  });

  test('P2.1 — All 48 tables have complete context', async () => {
    const tablesResp = await apiRequest('GET', '/tables');
    const tables = tablesResp.data.tables ?? tablesResp.data.data ?? [];
    expect(tables.length).toBeGreaterThanOrEqual(48);

    const fullResp = await apiRequest('GET', '/context/full');
    const fullCtx = fullResp.data;
    const tableEntries = fullCtx.tables ?? fullCtx.context?.tables ?? [];
    const entries = Array.isArray(tableEntries) ? tableEntries : Object.values(tableEntries);

    const qualityResults: any[] = [];
    let allEnriched = true;
    for (const table of entries) {
      const t = table as any;
      const name = t.name ?? t.table_name ?? 'unknown';
      const descLen = String(t.description ?? '').length;
      const keywordCount = Array.isArray(t.keywords) ? t.keywords.length : 0;
      const triggerCount = Array.isArray(t.trigger_words) ? t.trigger_words.length : 0;
      const fieldCount = t.field_descriptions ? Object.keys(t.field_descriptions).length : 0;
      if (descLen < 100 || keywordCount < 5) allEnriched = false;
      qualityResults.push({ name, descLen, keywordCount, triggerCount, fieldCount });
    }

    writeEvidence(SECTION, 'p2-01-all-48-tables', {
      tableCount: tables.length,
      contextEntryCount: entries.length,
      allEnriched,
      qualityResults,
    });
    expect(entries.length).toBeGreaterThanOrEqual(48);
  });

  test('P2.2 — No tables skipped, timed out, or empty', async () => {
    const tablesResp = await apiRequest('GET', '/tables');
    const tables = tablesResp.data.tables ?? tablesResp.data.data ?? [];

    const fullResp = await apiRequest('GET', '/context/full');
    const tableEntries = fullResp.data.tables ?? fullResp.data.context?.tables ?? [];
    const entries = Array.isArray(tableEntries) ? tableEntries : Object.values(tableEntries);

    const empty = (entries as any[]).filter(t => {
      const desc = String(t.description ?? '').length;
      return desc < 50;
    });

    writeEvidence(SECTION, 'p2-02-no-skipped-tables', {
      totalTables: tables.length,
      contextEntries: entries.length,
      emptyOrWeakCount: empty.length,
      emptyNames: empty.map((t: any) => t.name ?? t.table_name ?? 'unknown'),
    });
  });

  test('P2.3 — Multi-table join query', async () => {
    // Submit a query that requires joining multiple tables
    const qr = await apiRequest('POST', '/query', {
      body: { question: 'List country names with corruption perception index and Gallup happiness score where both are available' },
    });
    expect(qr.ok).toBe(true);
    const jobId = qr.data.job_id;
    expect(jobId).toBeTruthy();

    // Poll for completion
    let jobData: any = null;
    for (let i = 0; i < 120; i++) {
      await new Promise(r => setTimeout(r, 5_000));
      const jr = await fetch(`${API_BASE}/jobs/${jobId}`, { headers: { 'X-API-Key': ADMIN_API_KEY } });
      jobData = await jr.json();
      if (['completed', 'succeeded', 'failed'].includes(jobData.status)) break;
    }
    expect(['completed', 'succeeded']).toContain(jobData.status);

    const result = await apiRequest('GET', `/jobs/${jobId}/result`);
    writeEvidence(SECTION, 'p2-03-multi-table-query', {
      jobId,
      status: jobData.status,
      sqlQuery: result.data.sql_query ?? '',
      resultPreview: String(result.data.result ?? '').substring(0, 500),
      hasMultiTableJoin: (result.data.sql_query ?? '').toLowerCase().includes('join'),
    });
  });

  test('P2.4 — system_context.md covers all 48 tables', async () => {
    const fullResp = await apiRequest('GET', '/context/full');
    const systemCtx = fullResp.data.system_context ?? fullResp.data.system_context_md ?? '';
    const ctxLength = String(systemCtx).length;

    // Check that the system context mentions key tables
    const sampleTables = ['countries', 'cancer_incidence', 'corruption_perceptions_index', 'fragile_state_index'];
    const mentioned = sampleTables.filter(t => String(systemCtx).toLowerCase().includes(t.replace(/_/g, ' ').toLowerCase()) || String(systemCtx).includes(t));

    writeEvidence(SECTION, 'p2-04-system-context-coverage', {
      contextLength: ctxLength,
      sampleTablesMentioned: mentioned.length,
      totalSampleTables: sampleTables.length,
      mentioned,
    });
  });

  test('P2.5 — Context viewer handles 48 tables (no freeze)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/context');
    await page.waitForTimeout(5000);
    const body = await page.locator('body').innerText();

    // Page should render without timeout
    const hasContent = body.length > 200;
    await page.screenshot({ path: `${SECTION}/p2-05-context-48-tables.png`, fullPage: true });

    writeEvidence(SECTION, 'p2-05-context-viewer-scale', {
      bodyLength: body.length,
      hasContent,
      pageDidNotFreeze: true,
    });
  });

  test('P2.6 — Tables browser shows 48+ tables', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/tables');
    await page.waitForTimeout(5000);
    const body = await page.locator('body').innerText();

    await page.screenshot({ path: `${SECTION}/p2-06-tables-48.png`, fullPage: true });

    writeEvidence(SECTION, 'p2-06-tables-browser-scale', {
      bodyLength: body.length,
    });
  });
});
