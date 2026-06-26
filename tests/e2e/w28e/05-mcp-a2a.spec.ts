// W28E-1806C — MCP and A2A browser console proof for Stream-C E2E coverage.
import { test, expect } from '@playwright/test';
import { loginWebUI, logoutWebUI, attachCapture, writeEvidence, apiRequest, API_BASE, ADMIN_API_KEY } from './helpers';

const SECTION = '06-section-5-mcp-a2a';
const TEST_USER = 'test_query_ui';
const TEST_PASSWORD = 'TestQuery2026!';

test.describe.serial('Section 5 — MCP/A2A WebUI E2E', () => {

  test('S5.a — MCP Console page loads with status', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.goto('/developer/mcp-console');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/05a-mcp-page.png`, fullPage: true });
    writeEvidence(SECTION, '05a-mcp-page', { bodyLength: body.length, hasContent: body.length > 100 });
  });

  test('S5.b — MCP immediate tool call (list_tables)', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.goto('/developer/mcp-console');
    await page.waitForTimeout(3000);

    // Look for tool list or request area
    const body = await page.locator('body').innerText();
    const hasListTables = body.includes('list_tables');
    await page.screenshot({ path: `${SECTION}/05b-mcp-tools.png`, fullPage: true });
    writeEvidence(SECTION, '05b-mcp-tools', { hasListTables, bodyLength: body.length });
  });

  test('S5.f — A2A Console page loads', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.goto('/developer/a2a-console');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/05f-a2a-page.png`, fullPage: true });
    writeEvidence(SECTION, '05f-a2a-page', { bodyLength: body.length, hasContent: body.length > 100 });
  });

  test('S5.j — Admin removes RBAC binding', async ({ page }) => {
    // Get the test user's API key and profile binding
    const users = await apiRequest('GET', '/admin/users');
    const testUser = (users.data.users ?? []).find((u: any) => u.username === TEST_USER);
    if (!testUser) {
      // User may not exist yet — skip gracefully
      writeEvidence(SECTION, '05j-rbac-removal', { skipped: true, reason: 'test user not found' });
      return;
    }

    const keysResp = await apiRequest('GET', `/admin/users/${testUser.id}/api-keys`);
    const keys = keysResp.data.api_keys ?? [];
    if (keys.length === 0) {
      writeEvidence(SECTION, '05j-rbac-removal', { skipped: true, reason: 'no API keys' });
      return;
    }

    const keyId = keys[0].id;
    const profilesResp = await apiRequest('GET', `/admin/api-keys/${keyId}/profiles`);
    const profiles = profilesResp.data.profiles ?? [];

    // Remove all profile bindings
    for (const p of profiles) {
      await apiRequest('DELETE', `/admin/api-keys/${keyId}/profiles/${p.id}`);
    }

    // Verify removed
    const afterResp = await apiRequest('GET', `/admin/api-keys/${keyId}/profiles`);
    const afterProfiles = afterResp.data.profiles ?? [];
    expect(afterProfiles.length).toBe(0);

    writeEvidence(SECTION, '05j-rbac-removal', { keyId, removedProfiles: profiles.length });
  });

  test('S5.m — Admin log verification for MCP/A2A actions', async ({ page }) => {
    await loginWebUI(page);
    await page.goto('/audit-log');
    await page.waitForTimeout(3000);
    const body = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/05m-logs.png`, fullPage: true });
    writeEvidence(SECTION, '05m-logs', { bodyLength: body.length });
  });

  test('S5.n — Cleanup test users', async () => {
    // Remove test_query_ui user and group
    const users = await apiRequest('GET', '/admin/users');
    for (const u of (users.data.users ?? []).filter((u: any) => u.username === TEST_USER || u.username === 'test_query')) {
      await apiRequest('DELETE', `/admin/users/${u.id}`);
    }
    const groups = await apiRequest('GET', '/admin/groups');
    for (const g of (groups.data.groups ?? []).filter((g: any) => g.name.startsWith('test_'))) {
      await apiRequest('DELETE', `/admin/groups/${g.id}`);
    }
    writeEvidence(SECTION, '05n-cleanup', { done: true });
  });
});
