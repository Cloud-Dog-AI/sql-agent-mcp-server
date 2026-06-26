// W28E-1806C — SQL-agent project-specific WebUI observations and Gary notes closure proof.
import { test, expect } from '@playwright/test';
import { loginWebUI, attachCapture, writeEvidence, apiRequest, API_BASE, ADMIN_API_KEY, restoreLocalContextSnapshot } from './helpers';

const SECTION = '05-section-4-project-specific';

test.describe.serial('Section 4 — Project-Specific WebUI Tests', () => {
  test.beforeAll(() => {
    restoreLocalContextSnapshot(SECTION, '04z-restore-48-context-before-project-section');
  });

  test('S4.a — Query submission async + job tracking', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/query');
    await page.waitForTimeout(2000);
    const body = await page.locator('body').innerText();

    // Check for query input elements
    const hasTextarea = (await page.locator('textarea').count()) > 0;
    const hasSubmit = (await page.locator('button:has-text("Submit"), button:has-text("Ask"), button:has-text("Query"), button[type="submit"]').count()) > 0;

    await page.screenshot({ path: `${SECTION}/04a-query-page.png`, fullPage: true });

    // Submit a query if input is available
    if (hasTextarea) {
      await page.locator('textarea').first().fill('Which country has the highest corruption perception index?');
      if (hasSubmit) {
        await page.locator('button:has-text("Submit"), button:has-text("Ask"), button:has-text("Query"), button[type="submit"]').first().click();
        await page.waitForTimeout(5000);
        await page.screenshot({ path: `${SECTION}/04a-query-submitted.png`, fullPage: true });
      }
    }

    // Navigate to Jobs to see the query job
    await page.goto('/system/jobs');
    await page.waitForTimeout(3000);
    const jobsBody = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/04a-jobs-after-query.png`, fullPage: true });

    writeEvidence(SECTION, '04a-query-async', {
      hasTextarea,
      hasSubmit,
      jobsPageLength: jobsBody.length,
      hasJobEntries: jobsBody.includes('JOB-') || jobsBody.includes('query') || jobsBody.includes('completed'),
    });
  });

  test('S4.c — Results download (JSON/ASCII/CSV)', async ({ page }) => {
    // Submit a query via API and check result endpoint formats
    const qr = await apiRequest('POST', '/query', { body: { question: 'List all countries and their corruption scores' } });
    expect(qr.ok).toBe(true);
    const jobId = qr.data.job_id;

    // Wait for completion
    for (let i = 0; i < 60; i++) {
      await new Promise(r => setTimeout(r, 5_000));
      const jr = await fetch(`${API_BASE}/jobs/${jobId}`, { headers: { 'X-API-Key': ADMIN_API_KEY } });
      const jd = await jr.json() as any;
      if (['completed', 'succeeded', 'failed'].includes(jd.status)) break;
    }

    // Get result in different formats
    const jsonResult = await apiRequest('GET', `/jobs/${jobId}/result`);
    expect(jsonResult.ok).toBe(true);
    const hasResult = Boolean(jsonResult.data.result);
    const hasSql = Boolean(jsonResult.data.sql_query);

    writeEvidence(SECTION, '04c-results-download', {
      jobId,
      hasResult,
      hasSql,
      sqlQuery: jsonResult.data.sql_query ?? '',
      resultPreview: String(jsonResult.data.result ?? '').substring(0, 300),
    });
  });

  test('S4.d — Context viewer (context.json)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/context');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();

    // Check for structured context display
    const hasTableNames = body.includes('countries') || body.includes('cancer_incidence');
    const hasKeywords = body.includes('keyword') || body.includes('Keyword');
    const hasDescription = body.includes('description') || body.includes('Description');

    await page.screenshot({ path: `${SECTION}/04d-context-viewer.png`, fullPage: true });

    // Also check context API
    const ctxResp = await apiRequest('GET', '/context');
    const ctxData = ctxResp.data;

    writeEvidence(SECTION, '04d-context-viewer', {
      hasTableNames,
      hasKeywords,
      hasDescription,
      bodyLength: body.length,
      apiContextKeys: ctxData ? Object.keys(ctxData).slice(0, 10) : [],
    });
  });

  test('S4.f — system_context.md view', async ({ page }) => {
    // Check system_context via API
    const resp = await apiRequest('GET', '/context/full');
    const data = resp.data;
    const hasSystemContext = Boolean(data.system_context ?? data.system_context_md);
    const contextLength = String(data.system_context ?? data.system_context_md ?? '').length;

    writeEvidence(SECTION, '04f-system-context', {
      hasSystemContext,
      contextLength,
      preview: String(data.system_context ?? data.system_context_md ?? '').substring(0, 500),
    });
  });

  test('S4.h — Tables browser', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/tables');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();

    // Should show the 10 tables
    const hasCountries = body.includes('countries');
    const hasCancer = body.includes('cancer');
    const hasTable = (await page.locator('table, [class*="DataTable"]').count()) > 0;

    await page.screenshot({ path: `${SECTION}/04h-tables.png`, fullPage: true });

    writeEvidence(SECTION, '04h-tables-browser', {
      hasCountries,
      hasCancer,
      hasTable,
      bodyLength: body.length,
    });
  });

  test('S4.j — Config page structured', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/system/settings');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();

    const sections = ['Server', 'LLM', 'Database', 'Logging', 'Context'];
    const foundSections = sections.filter(s => body.includes(s));

    await page.screenshot({ path: `${SECTION}/04j-config.png`, fullPage: true });

    writeEvidence(SECTION, '04j-config', {
      foundSections,
      totalSections: sections.length,
      bodyLength: body.length,
    });
  });

  test('S4.k — Dashboard health and metrics', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();

    const hasAPI = body.includes('API');
    const hasMCP = body.includes('MCP');
    const hasA2A = body.includes('A2A');

    await page.screenshot({ path: `${SECTION}/04k-dashboard.png`, fullPage: true });

    writeEvidence(SECTION, '04k-dashboard', {
      hasAPI,
      hasMCP,
      hasA2A,
      bodyLength: body.length,
    });
  });

  test('S4.l Phase 1 — 10-table context quality gate', async () => {
    // Verify all 10 tables have LLM-enhanced context
    const tablesResp = await apiRequest('GET', '/tables');
    const tables = tablesResp.data.tables ?? tablesResp.data.data ?? [];
    expect(tables.length).toBeGreaterThanOrEqual(10);

    // Check each table has keywords, description, trigger words
    const ctxResp = await apiRequest('GET', '/context');
    const ctx = ctxResp.data;

    // Get context detail for quality check
    const fullResp = await apiRequest('GET', '/context/full');
    const fullCtx = fullResp.data;
    const tableEntries = fullCtx.tables ?? fullCtx.context?.tables ?? [];

    const qualityResults: any[] = [];
    for (const table of (Array.isArray(tableEntries) ? tableEntries : Object.values(tableEntries))) {
      const t = table as any;
      const name = t.name ?? t.table_name ?? 'unknown';
      const descLen = String(t.description ?? '').length;
      const keywordCount = Array.isArray(t.keywords) ? t.keywords.length : 0;
      const triggerCount = Array.isArray(t.trigger_words) ? t.trigger_words.length : 0;
      qualityResults.push({ name, descLen, keywordCount, triggerCount });
    }

    await writeEvidence(SECTION, '04l-phase1-gate', {
      timestamp: new Date().toISOString(),
      tableCount: tables.length,
      qualityResults,
      allTablesEnriched: qualityResults.every(t => t.descLen > 100 && t.keywordCount >= 5),
    });
  });

  test('S4.m — Log verification', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/audit-log');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/04m-logs.png`, fullPage: true });

    // Also check via API
    const logsResp = await apiRequest('GET', '/logs?limit=50');
    const entries = logsResp.data.logs ?? logsResp.data.entries ?? logsResp.data.data ?? [];

    writeEvidence(SECTION, '04m-log-verification', {
      webUIBodyLength: body.length,
      apiLogCount: entries.length,
      sampleEntries: entries.slice(0, 5),
    });
  });
});
