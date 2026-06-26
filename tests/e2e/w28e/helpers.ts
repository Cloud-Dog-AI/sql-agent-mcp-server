import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { expect, type Page, type Error as PlaywrightError } from '@playwright/test';

export const API_BASE = process.env.E2E_API_BASE_URL ?? 'http://localhost:8040';
export const WEB_BASE = process.env.E2E_BASE_URL ?? 'http://localhost:8041';
export const MCP_BASE = process.env.E2E_MCP_BASE_URL ?? 'http://localhost:8042';
export const A2A_BASE = process.env.E2E_A2A_BASE_URL ?? 'ws://localhost:8043';
export const ADMIN_USER = process.env.E2E_USERNAME ?? 'admin';
export const ADMIN_PASS = process.env.E2E_PASSWORD ?? 'OrangeRiverTable';
export const ADMIN_API_KEY = process.env.E2E_API_KEY ?? '12345678';

export const EVIDENCE_ROOT = process.env.W28A_827_EVIDENCE_ROOT
  ?? './test-results/e2e-evidence';

export type CaptureRecord = {
  consoleMessages: Array<{ type: string; text: string; location?: unknown }>;
  networkFailures: Array<{ method: string; status: number; url: string }>;
  apiResponses: Array<{ method: string; status: number; url: string }>;
  pageErrors: string[];
};

export function evidenceDir(section: string): string {
  const out = path.join(EVIDENCE_ROOT, 'current', section);
  fs.mkdirSync(out, { recursive: true });
  return out;
}

export function writeEvidence(section: string, name: string, data: unknown): void {
  const dir = evidenceDir(section);
  fs.writeFileSync(path.join(dir, `${name}.json`), JSON.stringify(redact(data), null, 2));
}

export function restoreLocalContextSnapshot(section: string, name = 'context-snapshot-restore', runAfterRestore = false): void {
  const activeContext = process.env.W28E_1806C_ACTIVE_CONTEXT_JSON;
  const sourceContext = process.env.W28E_1806C_CONTEXT_48_JSON;
  const activeSystemContext = process.env.W28E_1806C_ACTIVE_SYSTEM_CONTEXT_MD;
  const sourceSystemContext = process.env.W28E_1806C_SYSTEM_CONTEXT_48_MD;

  if (!activeContext || !sourceContext) {
    writeEvidence(section, name, { restored: false, reason: 'snapshot paths not configured' });
    return;
  }

  fs.copyFileSync(sourceContext, activeContext);
  const restored: Record<string, unknown> = {
    restored: true,
    activeContext,
    sourceContext,
  };
  if (activeSystemContext && sourceSystemContext) {
    fs.copyFileSync(sourceSystemContext, activeSystemContext);
    restored.activeSystemContext = activeSystemContext;
    restored.sourceSystemContext = sourceSystemContext;
  }
  const afterRestoreCommand = process.env.W28E_1806C_AFTER_CONTEXT_RESTORE_CMD;
  if (runAfterRestore && afterRestoreCommand) {
    execSync(afterRestoreCommand, {
      stdio: 'pipe',
      shell: '/bin/bash',
      timeout: 180_000,
      env: process.env,
    });
    restored.afterRestoreCommand = afterRestoreCommand;
  }
  writeEvidence(section, name, restored);
}

export function redact(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(redact);
  if (!value || typeof value !== 'object') return value;
  const out: Record<string, unknown> = {};
  for (const [key, raw] of Object.entries(value as Record<string, unknown>)) {
    if (/^(key|plain_key|api_key|token|password|secret|connection_uri)$/i.test(key)) {
      out[key] = '[REDACTED]';
    } else {
      out[key] = redact(raw);
    }
  }
  return out;
}

export function attachCapture(page: Page): CaptureRecord {
  const capture: CaptureRecord = {
    consoleMessages: [],
    networkFailures: [],
    apiResponses: [],
    pageErrors: [],
  };
  page.on('console', (msg) => capture.consoleMessages.push({ type: msg.type(), text: msg.text(), location: msg.location() }));
  page.on('response', (resp) => {
    const record = { method: resp.request().method(), status: resp.status(), url: resp.url() };
    capture.apiResponses.push(record);
    if (resp.status() >= 400) capture.networkFailures.push(record);
  });
  // PS-77 §1.8 hard console-error gate: capture unhandled page errors (JS exceptions)
  page.on('pageerror', (err: PlaywrightError) => capture.pageErrors.push(err.message));
  return capture;
}

/**
 * PS-77 §1.8 — Hard console-error gate.
 * Call after page interactions are complete to assert no unhandled JS exceptions
 * occurred. Also asserts no console 'error'-level messages.
 *
 * NOTE: CW-T wildcard and CW-F wildcard data-testid attributes (DataTable/EntityDialog PS-77 patterns)
 * are NOT present in sql-agent UI (ui-monorepo gap — no data-testid="datatable-*"
 * or CW-F* on the shared @cloud-dog/ui components used by sql-agent).
 * Actual available testids: "datatable-header" on DataTable, "jobs-total-records",
 * "jobs-page-count" on JobsPage, and "settings-page-root" on SettingsPage.
 */
export function assertNoConsoleErrors(capture: CaptureRecord, context = ''): void {
  const consoleErrors = capture.consoleMessages.filter((m) => {
    if (m.type !== 'error') return false;
    const location = (m.location ?? {}) as { url?: string };
    const url = location.url ?? '';
    const text = m.text ?? '';
    const expectedPreLoginSessionProbe =
      url.includes('/auth/me') &&
      text.includes('Failed to load resource') &&
      text.includes('401');
    return !expectedPreLoginSessionProbe;
  });
  const label = context ? ` [${context}]` : '';
  expect(
    capture.pageErrors,
    `PS-77 §1.8${label}: unhandled page (JS) errors detected: ${JSON.stringify(capture.pageErrors)}`,
  ).toEqual([]);
  expect(
    consoleErrors,
    `PS-77 §1.8${label}: console error messages detected: ${JSON.stringify(consoleErrors)}`,
  ).toEqual([]);
}

export async function apiRequest(
  method: 'GET' | 'POST' | 'PUT' | 'DELETE',
  endpoint: string,
  opts?: { body?: unknown; apiKey?: string; headers?: Record<string, string> },
): Promise<{ status: number; ok: boolean; data: any }> {
  const url = `${API_BASE}${endpoint}`;
  const headers: Record<string, string> = {
    'X-API-Key': opts?.apiKey ?? ADMIN_API_KEY,
    ...(opts?.headers ?? {}),
  };
  if (opts?.body !== undefined) headers['Content-Type'] = 'application/json';

  const resp = await fetch(url, {
    method,
    headers,
    body: opts?.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  let data: any = null;
  const text = await resp.text();
  try { data = JSON.parse(text); } catch { data = text; }
  return { status: resp.status, ok: resp.ok, data };
}

export async function waitForReady(timeoutMs = 600_000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const resp = await fetch(`${API_BASE}/health`);
      const data = await resp.json() as any;
      if (data.ready === true || data.status === 'ready') return;
    } catch { /* retry */ }
    await new Promise(r => setTimeout(r, 10_000));
  }
  throw new Error(`Service not ready after ${timeoutMs}ms`);
}

export async function loginWebUI(page: Page, username?: string, password?: string): Promise<void> {
  await page.goto('/');
  await page.waitForTimeout(2000);

  // Check if already logged in (no login form visible)
  const hasLoginForm = await page.getByText('Sign in').isVisible({ timeout: 3000 }).catch(() => false)
    || await page.locator('input[type="password"]').isVisible({ timeout: 1000 }).catch(() => false);

  if (hasLoginForm) {
    // Fill username — try multiple selectors
    const usernameInput = page.locator('input').first();
    await usernameInput.fill(username ?? ADMIN_USER);

    // Fill password
    const passwordInput = page.locator('input[type="password"]').first();
    await passwordInput.fill(password ?? ADMIN_PASS);

    // Submit
    const signInBtn = page.getByRole('button', { name: /sign in|login|submit/i });
    await signInBtn.click();

    // Wait for navigation away from login
    await page.waitForTimeout(3000);
    await page.waitForURL(url => !url.toString().includes('login'), { timeout: 10_000 }).catch(() => {});
  }
}

export async function logoutWebUI(page: Page): Promise<void> {
  const logoutBtn = page.locator('button:has-text("Logout"), a:has-text("Logout"), [data-testid="logout"]').first();
  if (await logoutBtn.isVisible({ timeout: 3000 }).catch(() => false)) {
    await logoutBtn.click();
    await page.waitForURL(url => url.toString().includes('login') || url.pathname === '/', { timeout: 10_000 });
  }
}
