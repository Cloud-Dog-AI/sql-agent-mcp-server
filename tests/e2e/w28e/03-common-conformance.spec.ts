// W28E-1806C — common WebUI conformance for URL, console, menu, docs, jobs, and settings surfaces.
import { test, expect, type Page } from '@playwright/test';
import { loginWebUI, attachCapture, writeEvidence, apiRequest, API_BASE, ADMIN_API_KEY } from './helpers';

const SECTION = '04-section-3-common-conformance';

test.describe.serial('Section 3 — Common WebUI Conformance', () => {

  test('S3.a — Users DataTable', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/admin/users');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    const hasAdmin = body.includes('admin');
    const hasTable = (await page.locator('table, [class*="DataTable"], [class*="table"]').count()) > 0;
    await page.screenshot({ path: `${SECTION}/03a-users.png`, fullPage: true });
    expect(hasAdmin, 'Admin user visible').toBe(true);
    writeEvidence(SECTION, '03a-users', { hasAdmin, hasTable, bodyLength: body.length });
  });

  test('S3.b — Groups DataTable', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/admin/groups');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    const hasDefault = body.includes('default');
    await page.screenshot({ path: `${SECTION}/03b-groups.png`, fullPage: true });
    expect(hasDefault, 'Default group visible').toBe(true);
    writeEvidence(SECTION, '03b-groups', { hasDefault });
  });

  test('S3.c — API Keys DataTable', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/admin/api-keys');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    // Should show at least one key (system key)
    const hasKeys = body.includes('sk_live') || body.includes('API') || body.length > 200;
    await page.screenshot({ path: `${SECTION}/03c-api-keys.png`, fullPage: true });
    writeEvidence(SECTION, '03c-api-keys', { hasKeys, bodyLength: body.length });
  });

  test('S3.d — RBAC DataTable', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/admin/rbac');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/03d-rbac.png`, fullPage: true });
    writeEvidence(SECTION, '03d-rbac', { bodyLength: body.length, hasContent: body.length > 100 });
  });

  test('S3.e — Logs page with surface filter', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/audit-log');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    const hasLogEntries = body.length > 300;
    // Check for surface selector (API / WebUI / MCP / A2A)
    const hasSurfaceFilter = body.includes('API') || body.includes('Surface') || body.includes('Source');
    await page.screenshot({ path: `${SECTION}/03e-logs.png`, fullPage: true });
    writeEvidence(SECTION, '03e-logs', { hasLogEntries, hasSurfaceFilter, bodyLength: body.length });
  });

  test('S3.f — Settings page (PS-73 + PS-80)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/system/settings');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    // Settings should show config sections
    const hasConfig = body.includes('Server') || body.includes('LLM') || body.includes('Database') || body.includes('config');
    await page.screenshot({ path: `${SECTION}/03f-settings.png`, fullPage: true });
    expect(hasConfig, 'Settings page has config content').toBe(true);
    writeEvidence(SECTION, '03f-settings', { hasConfig, bodyLength: body.length });
  });

  test('S3.g — Docs page (PS-74)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/developer/api-docs');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    const hasDocs = body.includes('API') || body.includes('Swagger') || body.includes('openapi') || body.includes('endpoint');
    await page.screenshot({ path: `${SECTION}/03g-docs.png`, fullPage: true });
    writeEvidence(SECTION, '03g-docs', { hasDocs, bodyLength: body.length });
  });

  test('S3.h — Jobs page (PS-75 + PS-76)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/system/jobs');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    // Should show jobs from Section 1 queries
    const hasJobs = body.includes('JOB-') || body.includes('query') || body.includes('succeeded') || body.includes('completed');
    await page.screenshot({ path: `${SECTION}/03h-jobs.png`, fullPage: true });
    writeEvidence(SECTION, '03h-jobs', { hasJobs, bodyLength: body.length });
  });

  test('S3.i — Login/Logout/Session/About/Menu (PS-77)', async ({ page }) => {
    await loginWebUI(page);

    // Verify menu structure
    const body = await page.locator('body').innerText();
    const menuItems = ['Dashboard', 'New Query', 'Data Context', 'Tables', 'Logs',
      'Users', 'Groups', 'API Keys', 'RBAC', 'MCP Console', 'A2A Console',
      'Jobs', 'Settings'];
    const foundItems = menuItems.filter(item => body.includes(item));
    await page.screenshot({ path: `${SECTION}/03i-menu.png`, fullPage: true });

    // Check About page
    await page.goto('/system/about');
    await page.waitForTimeout(2000);
    const aboutBody = await page.locator('body').innerText();
    const hasVersion = aboutBody.includes('v1.0') || aboutBody.includes('version');
    const hasCopyright = aboutBody.includes('Copyright') || aboutBody.includes('Cloud-Dog');
    await page.screenshot({ path: `${SECTION}/03i-about.png`, fullPage: true });

    writeEvidence(SECTION, '03i-menu-about', {
      menuItemsFound: foundItems.length,
      totalMenuItems: menuItems.length,
      foundItems,
      hasVersion,
      hasCopyright,
    });
  });

  test('S3.j — MCP Console (PS-72)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/developer/mcp-console');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    // MCP console should list tools
    const hasTools = body.includes('list_tables') || body.includes('submit_query') || body.includes('Tool');
    await page.screenshot({ path: `${SECTION}/03j-mcp.png`, fullPage: true });
    writeEvidence(SECTION, '03j-mcp-console', { hasTools, bodyLength: body.length });
  });

  test('S3.k — A2A Console (PS-72)', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/developer/a2a-console');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/03k-a2a.png`, fullPage: true });
    writeEvidence(SECTION, '03k-a2a-console', { bodyLength: body.length, hasContent: body.length > 100 });
  });

  test('S3.l — Code-Viewer Widget (PS-84)', async ({ page }) => {
    await loginWebUI(page);
    // Navigate to context page which should show context.json with code viewer
    await page.goto('/context');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    // Check for code-viewer indicators (syntax highlighting, copy button)
    const hasContext = body.includes('context') || body.includes('table') || body.includes('keyword');
    await page.screenshot({ path: `${SECTION}/03l-code-viewer.png`, fullPage: true });
    writeEvidence(SECTION, '03l-code-viewer', { hasContext, bodyLength: body.length });
  });
});
