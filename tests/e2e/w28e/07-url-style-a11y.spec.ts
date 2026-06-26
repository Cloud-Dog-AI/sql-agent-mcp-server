// W28E-1806C — URL canonicalization, style-system links, and axe a11y proof for WebUI/E2E/preprod 1.0RC01.
import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {
  WEB_BASE,
  attachCapture,
  assertNoConsoleErrors,
  evidenceDir,
  loginWebUI,
  writeEvidence,
} from './helpers';

type CanonicalRoute = {
  name: string;
  path: string;
  requiresAuth?: boolean;
  expectedText: RegExp;
};

const SECTION = '07-url-style-a11y';

const CANONICAL_ROUTES: CanonicalRoute[] = [
  { name: 'login', path: '/login', requiresAuth: false, expectedText: /sign in|login/i },
  { name: 'status', path: '/', expectedText: /sql agent|system status|health|service/i },
  { name: 'query', path: '/query', expectedText: /query|sql/i },
  { name: 'context', path: '/context', expectedText: /context|metadata|table/i },
  { name: 'tables', path: '/tables', expectedText: /tables|schema/i },
  { name: 'files', path: '/files', expectedText: /files|upload/i },
  { name: 'audit-log', path: '/audit-log', expectedText: /audit|log/i },
  { name: 'admin-users', path: '/admin/users', expectedText: /users|admin/i },
  { name: 'admin-groups', path: '/admin/groups', expectedText: /groups|admin/i },
  { name: 'admin-api-keys', path: '/admin/api-keys', expectedText: /api keys|keys/i },
  { name: 'admin-roles', path: '/admin/roles', expectedText: /roles|admin/i },
  { name: 'admin-rbac', path: '/admin/rbac', expectedText: /rbac|roles|permissions/i },
  { name: 'developer-api-docs', path: '/developer/api-docs', expectedText: /api|openapi|endpoint/i },
  { name: 'developer-mcp-console', path: '/developer/mcp-console', expectedText: /mcp|tools|console/i },
  { name: 'developer-a2a-console', path: '/developer/a2a-console', expectedText: /a2a|agent|console/i },
  { name: 'system-jobs', path: '/system/jobs', expectedText: /jobs|status/i },
  { name: 'system-settings', path: '/system/settings', expectedText: /settings|configuration/i },
  { name: 'system-about', path: '/system/about', expectedText: /about|version|service/i },
];

const LEGACY_ALIASES = [
  { from: '/logs', to: '/audit-log' },
  { from: '/jobs', to: '/system/jobs' },
  { from: '/settings', to: '/system/settings' },
  { from: '/about', to: '/system/about' },
  { from: '/api-docs', to: '/developer/api-docs' },
  { from: '/docs', to: '/developer/api-docs' },
  { from: '/openapi', to: '/developer/api-docs' },
  { from: '/console/mcp', to: '/developer/mcp-console' },
  { from: '/mcp-console', to: '/developer/mcp-console' },
  { from: '/mcp', to: '/developer/mcp-console' },
  { from: '/console/a2a', to: '/developer/a2a-console' },
  { from: '/a2a-console', to: '/developer/a2a-console' },
  { from: '/a2a', to: '/developer/a2a-console' },
  { from: '/idam', to: '/admin/users' },
  { from: '/idam/users', to: '/admin/users' },
  { from: '/idam/groups', to: '/admin/groups' },
  { from: '/idam/api-keys', to: '/admin/api-keys' },
  { from: '/idam/roles', to: '/admin/roles' },
  { from: '/idam/rbac', to: '/admin/rbac' },
];

const LEGACY_NAV_HREFS = new Set(LEGACY_ALIASES.map((alias) => alias.from));

function slug(pathname: string): string {
  return pathname === '/' ? 'root' : pathname.replace(/^\//, '').replace(/[^a-z0-9]+/gi, '-');
}

test.describe.serial('Section 7 — URL, style, and accessibility', () => {
  test('S7.a — legacy browser aliases redirect to canonical URLs', async () => {
    const rows = [];
    for (const alias of LEGACY_ALIASES) {
      const resp = await fetch(`${WEB_BASE}${alias.from}?probe=w28e-1806c`, { redirect: 'manual' });
      const location = resp.headers.get('location') ?? '';
      const target = new URL(location, WEB_BASE);
      expect(resp.status, `${alias.from} must be a permanent canonical browser redirect`).toBe(308);
      expect(target.pathname, `${alias.from} redirect target`).toBe(alias.to);
      expect(target.searchParams.get('probe'), `${alias.from} redirect must preserve query`).toBe('w28e-1806c');
      rows.push({ from: alias.from, to: alias.to, status: resp.status, location });
    }
    writeEvidence(SECTION, 'legacy-alias-redirects', rows);
  });

  test('S7.b — canonical WebUI routes render with no legacy nav hrefs and zero serious axe findings', async ({ page }) => {
    const screenshots = evidenceDir(SECTION);
    const routeRows = [];
    const seriousOrCriticalByRoute = [];

    const [loginRoute, ...authenticatedRoutes] = CANONICAL_ROUTES;
    await page.goto(loginRoute.path);
    await page.waitForLoadState('networkidle').catch(() => {});
    await expect(page.locator('body')).toContainText(loginRoute.expectedText, { timeout: 15_000 });
    await page.screenshot({ path: `${screenshots}/${slug(loginRoute.path)}.png`, fullPage: true });
    const loginAxe = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    const loginSeriousOrCritical = loginAxe.violations.filter((violation) =>
      violation.impact === 'serious' || violation.impact === 'critical',
    );
    if (loginSeriousOrCritical.length > 0) {
      seriousOrCriticalByRoute.push({
        name: loginRoute.name,
        path: loginRoute.path,
        violations: loginSeriousOrCritical.map((violation) => ({
          id: violation.id,
          impact: violation.impact,
          help: violation.help,
          nodes: violation.nodes.map((node) => ({
            target: node.target,
            html: node.html,
            summary: node.failureSummary,
          })),
        })),
      });
    }
    routeRows.push({
      name: loginRoute.name,
      path: loginRoute.path,
      screenshot: `${screenshots}/${slug(loginRoute.path)}.png`,
      axeViolationCount: loginAxe.violations.length,
      seriousOrCriticalCount: loginSeriousOrCritical.length,
    });

    await loginWebUI(page);
    const capture = attachCapture(page);

    for (const route of authenticatedRoutes) {
      await page.goto(route.path);
      await page.waitForLoadState('networkidle').catch(() => {});

      const url = new URL(page.url());
      expect(url.pathname, `${route.name} route pathname`).toBe(route.path);
      await expect(page.locator('body')).toContainText(route.expectedText, { timeout: 15_000 });

      const screenshot = `${screenshots}/${slug(route.path)}.png`;
      await page.screenshot({ path: screenshot, fullPage: true });

      const legacyLinks = await page.locator('a[href]').evaluateAll((anchors) =>
        anchors
          .map((anchor) => anchor.getAttribute('href') ?? '')
          .filter((href) => href.startsWith('/') && !href.startsWith('//')),
      );
      const unexpected = legacyLinks.filter((href) => LEGACY_NAV_HREFS.has(href.split('?')[0]));
      expect(unexpected, `${route.name} must not render legacy navigation hrefs`).toEqual([]);

      const axe = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      const seriousOrCritical = axe.violations.filter((violation) =>
        violation.impact === 'serious' || violation.impact === 'critical',
      );
      if (seriousOrCritical.length > 0) {
        seriousOrCriticalByRoute.push({
          name: route.name,
          path: route.path,
          violations: seriousOrCritical.map((violation) => ({
            id: violation.id,
            impact: violation.impact,
            help: violation.help,
            nodes: violation.nodes.map((node) => ({
              target: node.target,
              html: node.html,
              summary: node.failureSummary,
            })),
          })),
        });
      }
      routeRows.push({
        name: route.name,
        path: route.path,
        screenshot,
        axeViolationCount: axe.violations.length,
        seriousOrCriticalCount: seriousOrCritical.length,
      });
    }

    writeEvidence(SECTION, 'canonical-route-style-a11y', routeRows);
    writeEvidence(SECTION, 'serious-critical-a11y-findings', seriousOrCriticalByRoute);
    writeEvidence(SECTION, 'console-capture', capture);
    assertNoConsoleErrors(capture, 'S7 authenticated canonical route sweep');
    expect(seriousOrCriticalByRoute, 'serious/critical axe violations across canonical routes').toEqual([]);
  });
});
