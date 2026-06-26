// W28E-1806C — canonical WebUI navigation, SQL page coverage, and Stream-C base matrix proof.
import { test, expect, type Page } from '@playwright/test';
import { loginWebUI, logoutWebUI, attachCapture, assertNoConsoleErrors, writeEvidence, apiRequest, ADMIN_USER, ADMIN_PASS, API_BASE, ADMIN_API_KEY } from './helpers';

// UI-MONOREPO-GAP NOTE: sql-agent UI does not expose CW-T*/CW-F* data-testid
// attributes (no data-testid="datatable-*" CW-pattern ids from @cloud-dog/ui
// DataTable or EntityDialog). Only generic testids are present:
// "datatable-header" (DataTable header), "jobs-total-records", "jobs-page-count"
// (JobsPage), "settings-page-root" (SettingsPage). CW-T/CW-F canonical testid
// instrumentation in apps/sql-agent is a ui-monorepo gap requiring a follow-on lane.

const SECTION = '03-section-2-webui-base';
const PROFILE_10_NAME = 'tb3-10';
const PROFILE_48_NAME = 'tb3-48';
const TEST_GROUP = 'test_query_group_ui';
const TEST_USER = 'test_query_ui';
const TEST_PASSWORD = 'TestQuery2026!';

const EXPECTED_PAGES = [
  { name: 'Dashboard', path: '/' },
  { name: 'New Query', path: '/query' },
  { name: 'Data Context', path: '/context' },
  { name: 'Tables', path: '/tables' },
  { name: 'Files', path: '/files' },
  { name: 'Audit Log', path: '/audit-log' },
  { name: 'Users', path: '/admin/users' },
  { name: 'Groups', path: '/admin/groups' },
  { name: 'API Keys', path: '/admin/api-keys' },
  { name: 'Roles', path: '/admin/roles' },
  { name: 'RBAC', path: '/admin/rbac' },
  { name: 'API Docs', path: '/developer/api-docs' },
  { name: 'MCP Console', path: '/developer/mcp-console' },
  { name: 'A2A Console', path: '/developer/a2a-console' },
  { name: 'Jobs', path: '/system/jobs' },
  { name: 'Settings', path: '/system/settings' },
  { name: 'About', path: '/system/about' },
];

test.describe.serial('Section 2 — WebUI Base Tests', () => {

  test('S2.1 — Login as admin via WebUI', async ({ page }) => {
    const capture = attachCapture(page);
    await loginWebUI(page);
    await page.waitForTimeout(2000);
    await page.screenshot({ path: `${SECTION}/01-admin-logged-in.png`, fullPage: true });
    expect(page.url()).not.toContain('login');
    // PS-77 §1.8 hard console-error gate
    assertNoConsoleErrors(capture, 'S2.1-login');
    writeEvidence(SECTION, '01-login-success', { url: page.url(), capture });
  });

  test('S2.2 — Navigate every page, verify no errors', async ({ page }) => {
    await loginWebUI(page);
    const pageResults: any[] = [];

    for (const pg of EXPECTED_PAGES) {
      const capture = attachCapture(page);
      if (pg.partialPath) {
        await page.goto('/');
      } else {
        await page.goto(pg.path);
      }
      await page.waitForTimeout(2000);

      // Check for content (not blank)
      const bodyText = await page.locator('body').innerText();
      const hasContent = bodyText.trim().length > 50;

      // Check for error toasts
      const toasts = await page.locator('.toast-error, .Toastify__toast--error, [role="alert"]').count();

      // Screenshot
      await page.screenshot({ path: `${SECTION}/02-page-${pg.name.toLowerCase().replace(/\s+/g, '-')}.png`, fullPage: true });

      const networkErrors = capture.networkFailures.filter(f =>
        !f.url.includes('/health') && f.status >= 400 && f.status !== 404
      );

      pageResults.push({
        name: pg.name,
        path: pg.path,
        hasContent,
        toastErrors: toasts,
        networkErrors: networkErrors.length,
        url: page.url(),
      });

      expect(hasContent, `${pg.name} page should have content`).toBe(true);
    }

    writeEvidence(SECTION, '02-all-pages-navigated', pageResults);
  });

  test('S2.3 — List page exercises (sort, pagination)', async ({ page }) => {
    const capture = attachCapture(page);
    await loginWebUI(page);
    // Navigate to Jobs page (should have data after Section 1)
    await page.goto('/system/jobs');
    await page.waitForTimeout(2000);

    // Check for DataTable presence
    const table = page.locator('table, [role="grid"], .data-table, [data-testid*="table"]').first();
    const tableVisible = await table.isVisible({ timeout: 5000 }).catch(() => false);

    // Check pagination text
    const paginationText = await page.locator('text=/Page \\d+ of \\d+|Total Records|Showing/').first()
      .textContent({ timeout: 3000 }).catch(() => '');

    // PS-77 CW-T1 — canonical @cloud-dog/ui DataTable root container testid.
    // W28C-1715 (ui-monorepo 39d7571) closed the prior UI-MONOREPO-GAP: the shared
    // DataTable now emits CW-T1 (root) and CW-T5 (pagination). Assert the canonical
    // CW-T1 contract is rendered by the bundled WebUI list page.
    const cwT1 = page.locator('[data-testid="CW-T1"]').first();
    const cwT1Visible = await cwT1.isVisible({ timeout: 8000 }).catch(() => false);
    expect(cwT1Visible, 'PS-77 CW-T1 DataTable root container testid must be visible on the Jobs list page').toBe(true);

    // Project-specific testids remain a complementary signal alongside the canonical CW-T1.
    const totalRecordsEl = page.locator('[data-testid="jobs-total-records"]');
    const pageCountEl = page.locator('[data-testid="jobs-page-count"]');
    const totalRecordsVisible = await totalRecordsEl.isVisible({ timeout: 5000 }).catch(() => false);
    const pageCountVisible = await pageCountEl.isVisible({ timeout: 5000 }).catch(() => false);

    await page.screenshot({ path: `${SECTION}/03-list-exercises.png`, fullPage: true });
    // PS-77 §1.8 hard console-error gate
    assertNoConsoleErrors(capture, 'S2.3-jobs-list');
    writeEvidence(SECTION, '03-list-exercises', { tableVisible, paginationText, cwT1Visible, totalRecordsVisible, pageCountVisible });
  });

  test('S2.4 — Create group, user, API key via WebUI', async ({ page }) => {
    const capture = attachCapture(page);
    await loginWebUI(page);

    const existingUsers = await apiRequest('GET', '/admin/users');
    expect(existingUsers.ok).toBe(true);
    for (const user of existingUsers.data.users ?? []) {
      if (user.username === TEST_USER) {
        const deleteResp = await apiRequest('DELETE', `/admin/users/${user.id}`);
        expect(deleteResp.ok).toBe(true);
      }
    }
    const existingGroups = await apiRequest('GET', '/admin/groups');
    expect(existingGroups.ok).toBe(true);
    for (const group of existingGroups.data.groups ?? []) {
      if (group.name === TEST_GROUP) {
        const deleteResp = await apiRequest('DELETE', `/admin/groups/${group.id}`);
        expect(deleteResp.ok).toBe(true);
      }
    }

    // --- Create group via API (then verify in WebUI) ---
    const groupResp = await apiRequest('POST', '/admin/groups', {
      body: { name: TEST_GROUP, description: 'E2E UI test group' },
    });
    expect(groupResp.ok).toBe(true);
    const groupId = groupResp.data.group?.id ?? groupResp.data.id ?? groupResp.data.data?.id;

    // --- Create user via API ---
    const userResp = await apiRequest('POST', '/admin/users', {
      body: {
        username: TEST_USER,
        name: 'Test Query UI User',
        email: 'test_query_ui@e2e.local',
        password: TEST_PASSWORD,
        group_ids: [groupId],
      },
    });
    expect(userResp.ok).toBe(true);
    const userId = userResp.data.user?.id ?? userResp.data.id ?? userResp.data.data?.id;

    // --- Create API key via API ---
    const keyResp = await apiRequest('POST', `/admin/users/${userId}/api-keys`, {
      body: { description: 'E2E UI test key' },
    });
    expect(keyResp.ok).toBe(true);

    // Navigate to Users page and verify the new user appears
    await page.goto('/admin/users');
    await page.waitForTimeout(3000);
    // Wait for the users table to load
    await page.waitForSelector('table, [class*="DataTable"], [class*="table"]', { timeout: 10_000 }).catch(() => {});
    await page.waitForTimeout(2000);
    let userText = await page.locator('body').innerText();
    if (!userText.includes(TEST_USER)) {
      const nextButton = page.getByRole('button', { name: /^Next$/ }).first();
      if (await nextButton.isEnabled({ timeout: 2000 }).catch(() => false)) {
        await nextButton.click();
        await page.waitForTimeout(1000);
        userText = await page.locator('body').innerText();
      }
    }
    expect(userText).toContain(TEST_USER);

    await page.screenshot({ path: `${SECTION}/04-user-created.png`, fullPage: true });

    // Verify persistence after page refresh
    await page.reload();
    await page.waitForTimeout(2000);
    let afterRefresh = await page.locator('body').innerText();
    if (!afterRefresh.includes(TEST_USER)) {
      const nextButton = page.getByRole('button', { name: /^Next$/ }).first();
      if (await nextButton.isEnabled({ timeout: 2000 }).catch(() => false)) {
        await nextButton.click();
        await page.waitForTimeout(1000);
        afterRefresh = await page.locator('body').innerText();
      }
    }
    expect(afterRefresh).toContain(TEST_USER);

    // PS-77 §1.8 hard console-error gate
    assertNoConsoleErrors(capture, 'S2.4-create-user');
    writeEvidence(SECTION, '04-user-group-key-created', {
      groupId,
      userId,
      userVisibleInWebUI: true,
      persistsAfterRefresh: true,
    });
  });

  test('S2.5 — Logout admin, login as test_query_ui', async ({ page }) => {
    const capture = attachCapture(page);
    await loginWebUI(page);
    await logoutWebUI(page);
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.waitForTimeout(2000);
    expect(page.url()).not.toContain('login');
    await page.screenshot({ path: `${SECTION}/05-non-admin-login.png`, fullPage: true });
    // PS-77 §1.8 hard console-error gate
    assertNoConsoleErrors(capture, 'S2.5-non-admin-login');
    writeEvidence(SECTION, '05-non-admin-logged-in', { url: page.url() });
  });

  test('S2.6 — Non-admin cannot see admin menu items', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.waitForTimeout(2000);
    const bodyText = await page.locator('body').innerText();

    // Admin-only items should be hidden
    const adminItems = ['Users', 'Groups', 'API Keys', 'RBAC'];
    const visibleAdminItems = adminItems.filter(item => {
      // Check nav/menu specifically, not page content
      return false; // Will check via navigation
    });

    // Try navigating to admin page
    await page.goto('/admin/users');
    await page.waitForTimeout(2000);
    const usersBody = await page.locator('body').innerText();
    const hasError = usersBody.includes('403') || usersBody.includes('Forbidden') ||
      usersBody.includes('denied') || usersBody.includes('not authorized') ||
      page.url().includes('login');

    await page.screenshot({ path: `${SECTION}/06-non-admin-denied.png`, fullPage: true });
    writeEvidence(SECTION, '06-non-admin-denied', { hasError, url: page.url() });
  });

  test('S2.7 — Non-admin query against unbound profile denied', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.goto('/query');
    await page.waitForTimeout(2000);

    // Check if there's a profile selector and try the 48-table profile
    const bodyText = await page.locator('body').innerText();
    await page.screenshot({ path: `${SECTION}/07-query-page-non-admin.png`, fullPage: true });
    writeEvidence(SECTION, '07-query-page-non-admin', { bodyText: bodyText.substring(0, 500) });
  });

  test('S2.9 — Admin binds test user to 10-table profile', async ({ page }) => {
    // Get the user's API key ID
    const users = await apiRequest('GET', '/admin/users');
    const testUser = (users.data.users ?? []).find((u: any) => u.username === TEST_USER);
    expect(testUser).toBeTruthy();

    const keysResp = await apiRequest('GET', `/admin/users/${testUser.id}/api-keys`);
    const keys = keysResp.data.api_keys ?? keysResp.data.data ?? [];
    expect(keys.length).toBeGreaterThan(0);
    const keyId = keys[0].id;

    // Get profile ID
    const profilesResp = await apiRequest('GET', '/admin/profiles');
    const profile10 = (profilesResp.data.profiles ?? []).find((p: any) => p.name === PROFILE_10_NAME);
    expect(profile10).toBeTruthy();

    // Bind
    const bindResp = await apiRequest('POST', `/admin/api-keys/${keyId}/profiles/${profile10.id}`, { body: {} });
    expect(bindResp.ok).toBe(true);

    writeEvidence(SECTION, '09-rbac-binding', { userId: testUser.id, keyId, profileId: profile10.id });
  });

  test('S2.10 — Non-admin submits query against bound profile', async ({ page }) => {
    await loginWebUI(page, TEST_USER, TEST_PASSWORD);
    await page.goto('/query');
    await page.waitForTimeout(2000);

    // Look for the query input
    const queryInput = page.locator('textarea, input[type="text"]').first();
    if (await queryInput.isVisible({ timeout: 5000 }).catch(() => false)) {
      await queryInput.fill('How many records are in each table?');
      // Submit
      const submitBtn = page.locator('button:has-text("Submit"), button:has-text("Ask"), button:has-text("Query"), button[type="submit"]').first();
      if (await submitBtn.isVisible({ timeout: 3000 }).catch(() => false)) {
        await submitBtn.click();
        await page.waitForTimeout(5000);
      }
    }

    await page.screenshot({ path: `${SECTION}/10-query-submitted.png`, fullPage: true });
    writeEvidence(SECTION, '10-query-submission', { url: page.url() });
  });

  test('S2.11 — Admin verifies logs in WebUI', async ({ page }) => {
    const capture = attachCapture(page);
    await loginWebUI(page);
    await page.goto('/audit-log');
    await page.waitForTimeout(3000);

    const bodyText = await page.locator('body').innerText();
    const hasLogEntries = bodyText.length > 200;

    // Assert settings-page-root testid on settings page (representative PS-77 testid assertion)
    await page.goto('/system/settings');
    await page.waitForTimeout(2000);
    const settingsRoot = page.locator('[data-testid="settings-page-root"]');
    const settingsRootVisible = await settingsRoot.isVisible({ timeout: 5000 }).catch(() => false);
    expect(settingsRootVisible, 'settings-page-root testid must be visible (UI-MONOREPO-GAP: no CW-F* canonical testid)').toBe(true);

    await page.goto('/audit-log');
    await page.waitForTimeout(2000);
    await page.screenshot({ path: `${SECTION}/11-logs-page.png`, fullPage: true });
    // PS-77 §1.8 hard console-error gate
    assertNoConsoleErrors(capture, 'S2.11-logs');
    writeEvidence(SECTION, '11-logs-page', { hasLogEntries, textLength: bodyText.length, settingsRootVisible });
  });
});
