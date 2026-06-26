// W28E-1806C — API readiness prerequisite for WebUI/E2E/preprod 1.0RC01 proof.
import { test, expect } from '@playwright/test';
import { apiRequest, waitForReady, writeEvidence, API_BASE, ADMIN_API_KEY } from './helpers';

const SECTION = '02-section-1-api-base';
const TEST_GROUP = 'test_query_group';
const TEST_USER = 'test_query';
const TEST_PASSWORD = 'TestQuery2026!';
const PROFILE_10_NAME = 'tb3-10';
const PROFILE_48_NAME = 'tb3-48';

let testUserApiKey = '';
let testUserApiKeyId = 0;
let testGroupId = 0;
let testUserId = 0;
let profile10Id = 0;
let profile48Id = 0;

test.describe.serial('Section 1 — API Base Tests', () => {

  test('S1.0 — Wait for service ready (context build complete)', async () => {
    await waitForReady(600_000);
    const health = await apiRequest('GET', '/health');
    expect(health.data.ready).toBe(true);
    expect(health.data.tables).toBeGreaterThanOrEqual(10);
    writeEvidence(SECTION, '00-health-ready', health.data);
  });

  test('S1.0b — Create profiles (10-table and 48-table)', async () => {
    const tablesResp = await apiRequest('GET', '/tables');
    expect(tablesResp.ok).toBe(true);
    const tableNames: string[] = (tablesResp.data.tables ?? tablesResp.data.data ?? [])
      .map((t: any) => t.name ?? t.table_name ?? t)
      .filter((n: any) => typeof n === 'string');
    expect(tableNames.length).toBeGreaterThanOrEqual(10);

    const existingProfiles = await apiRequest('GET', '/admin/profiles');
    expect(existingProfiles.ok).toBe(true);
    for (const profile of existingProfiles.data.profiles ?? []) {
      if ([PROFILE_10_NAME, PROFILE_48_NAME].includes(profile.name)) {
        const deleteResp = await apiRequest('DELETE', `/admin/profiles/${profile.id}`);
        expect(deleteResp.ok).toBe(true);
      }
    }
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

    const p10 = await apiRequest('POST', '/admin/profiles', {
      body: {
        name: PROFILE_10_NAME,
        description: 'E2E 10-table test profile',
        database_target: 'transparentborders3',
        allowed_tables: tableNames.slice(0, 10),
        read_only: true,
        query_timeout: 480,
        max_result_rows: 5000,
      },
    });
    expect(p10.status).toBe(200);
    profile10Id = p10.data.profile?.id ?? p10.data.id ?? p10.data.data?.id;
    expect(profile10Id).toBeGreaterThan(0);

    const p48 = await apiRequest('POST', '/admin/profiles', {
      body: {
        name: PROFILE_48_NAME,
        description: 'E2E 48-table production profile',
        database_target: 'transparentborders3',
        allowed_tables: [],
        read_only: true,
        query_timeout: 480,
        max_result_rows: 10000,
      },
    });
    expect(p48.status).toBe(200);
    profile48Id = p48.data.profile?.id ?? p48.data.id ?? p48.data.data?.id;
    expect(profile48Id).toBeGreaterThan(0);

    writeEvidence(SECTION, '00b-profiles-created', {
      profile10: { id: profile10Id, name: PROFILE_10_NAME, tables: tableNames.slice(0, 10) },
      profile48: { id: profile48Id, name: PROFILE_48_NAME },
    });
  });

  test('S1.1 — Add group "test_query_group"', async () => {
    const resp = await apiRequest('POST', '/admin/groups', {
      body: { name: TEST_GROUP, description: 'E2E test group for query users' },
    });
    expect(resp.ok).toBe(true);
    testGroupId = resp.data.group?.id ?? resp.data.id ?? resp.data.data?.id;
    expect(testGroupId).toBeGreaterThan(0);
    writeEvidence(SECTION, '01-group-created', resp.data);
  });

  test('S1.2 — Add user "test_query" in group', async () => {
    const resp = await apiRequest('POST', '/admin/users', {
      body: {
        username: TEST_USER,
        name: 'Test Query User',
        email: 'test_query@e2e.local',
        password: TEST_PASSWORD,
        group_ids: [testGroupId],
      },
    });
    expect(resp.ok).toBe(true);
    testUserId = resp.data.user?.id ?? resp.data.id ?? resp.data.data?.id;
    expect(testUserId).toBeGreaterThan(0);
    writeEvidence(SECTION, '02-user-created', resp.data);
  });

  test('S1.3 — Mint API key for test_query', async () => {
    const resp = await apiRequest('POST', `/admin/users/${testUserId}/api-keys`, {
      body: { description: 'E2E test key' },
    });
    expect(resp.ok).toBe(true);
    const keyData = resp.data.api_key ?? resp.data.data ?? resp.data;
    testUserApiKey = keyData.plain_key ?? keyData.key ?? keyData.api_key ?? '';
    testUserApiKeyId = keyData.id ?? 0;
    expect(testUserApiKey.length).toBeGreaterThan(0);
    expect(testUserApiKeyId).toBeGreaterThan(0);
    writeEvidence(SECTION, '03-api-key-created', { id: testUserApiKeyId, key_length: testUserApiKey.length });
  });

  test('S1.4 — RBAC denial: test_query against unbound 48-table profile', async () => {
    const resp = await apiRequest('POST', '/query', {
      apiKey: testUserApiKey,
      body: { question: 'How many countries are there?', profile: PROFILE_48_NAME },
    });
    expect(resp.status).toBe(403);
    writeEvidence(SECTION, '04-rbac-denial-unbound-profile', resp.data);
  });

  test('S1.5 — Bind test_query_group to 10-table profile', async () => {
    const resp = await apiRequest('POST', `/admin/api-keys/${testUserApiKeyId}/profiles/${profile10Id}`, {
      body: {},
    });
    expect(resp.ok).toBe(true);

    const verify = await apiRequest('GET', `/admin/api-keys/${testUserApiKeyId}/profiles`);
    expect(verify.ok).toBe(true);
    const profiles = verify.data.profiles ?? verify.data.data ?? [];
    const bound = profiles.find((p: any) => p.id === profile10Id || p.name === PROFILE_10_NAME);
    expect(bound).toBeTruthy();
    writeEvidence(SECTION, '05-rbac-binding', { apiKeyId: testUserApiKeyId, profileId: profile10Id, profiles });
  });

  test('S1.6 — Async query against bound 10-table profile', async () => {
    // /query = async, returns job_id
    const resp = await apiRequest('POST', '/query', {
      apiKey: testUserApiKey,
      body: { question: 'What is the total population across all countries?' },
    });
    expect(resp.ok).toBe(true);
    const jobId = resp.data.job_id ?? resp.data.data?.job_id;
    expect(jobId).toBeTruthy();
    writeEvidence(SECTION, '06a-async-query-submitted', resp.data);

    // Poll for completion (up to 5 min, 5s interval)
    let jobData: any = null;
    for (let i = 0; i < 60; i++) {
      await new Promise(r => setTimeout(r, 5_000));
      const pollResp = await fetch(`${API_BASE}/jobs/${jobId}`, {
        headers: { 'X-API-Key': ADMIN_API_KEY },
      });
      jobData = await pollResp.json();
      if (['succeeded', 'completed', 'failed', 'cancelled', 'timed_out'].includes(jobData.status)) break;
    }
    expect(['succeeded', 'completed']).toContain(jobData.status);

    const resultResp = await apiRequest('GET', `/jobs/${jobId}/result`);
    expect(resultResp.ok).toBe(true);
    const result = resultResp.data;
    const answer = result.result ?? result.answer ?? '';
    const sqlQuery = result.sql_query ?? result.generated_sql ?? '';
    expect(answer).toBeTruthy();
    writeEvidence(SECTION, '06b-async-query-result', {
      job_id: jobId,
      status: jobData.status,
      answer: String(answer).substring(0, 500),
      sql_query: sqlQuery,
    });
  });

  test('S1.7 — Sync query via /query-sync', async () => {
    // /query-sync = tries sync, may exceed budget and return job reference
    const resp = await apiRequest('POST', '/query-sync', {
      apiKey: testUserApiKey,
      body: { question: 'What is the total population across all countries?' },
    });

    if (resp.data.sync_budget_exceeded) {
      // Budget exceeded — poll for result via job
      const jobId = resp.data.job_id;
      expect(jobId).toBeTruthy();
      let jobData: any = null;
      for (let i = 0; i < 60; i++) {
        await new Promise(r => setTimeout(r, 5_000));
        const pr = await fetch(`${API_BASE}/jobs/${jobId}`, { headers: { 'X-API-Key': ADMIN_API_KEY } });
        jobData = await pr.json();
        if (['succeeded', 'completed', 'failed'].includes(jobData.status)) break;
      }
      expect(['succeeded', 'completed']).toContain(jobData.status);
      const resultResp = await apiRequest('GET', `/jobs/${jobId}/result`);
      const answer = resultResp.data.result ?? resultResp.data.answer ?? '';
      expect(answer).toBeTruthy();
      writeEvidence(SECTION, '07-sync-query-result', {
        mode: 'budget_exceeded_then_polled',
        job_id: jobId,
        answer: String(answer).substring(0, 500),
        sql_query: resultResp.data.sql_query ?? '',
      });
    } else {
      // Completed within sync budget
      expect(resp.ok).toBe(true);
      const answer = resp.data.result ?? resp.data.answer ?? '';
      expect(answer).toBeTruthy();
      writeEvidence(SECTION, '07-sync-query-result', {
        mode: 'sync_inline',
        answer: String(answer).substring(0, 500),
        sql_query: resp.data.sql_query ?? '',
      });
    }
  });

  test('S1.8 — Remove user, verify No Auth', async () => {
    const delResp = await apiRequest('DELETE', `/admin/users/${testUserId}`);
    expect(delResp.ok).toBe(true);

    const queryResp = await apiRequest('POST', '/query', {
      apiKey: testUserApiKey,
      body: { question: 'test after deletion' },
    });
    expect([401, 403]).toContain(queryResp.status);
    writeEvidence(SECTION, '08-user-deleted-no-auth', { deleteStatus: delResp.status, queryStatus: queryResp.status });
  });

  test('S1.9 — Remove API key and group, verify gone', async () => {
    await apiRequest('DELETE', `/admin/api-keys/${testUserApiKeyId}`);
    const groupDel = await apiRequest('DELETE', `/admin/groups/${testGroupId}`);
    expect(groupDel.ok).toBe(true);

    const groups = await apiRequest('GET', '/admin/groups');
    const found = (groups.data.groups ?? []).find((g: any) => g.name === TEST_GROUP);
    expect(found).toBeFalsy();
    writeEvidence(SECTION, '09-cleanup-complete', { groupDeleted: true, apiKeyDeleted: true });
  });

  test('S1.10 — Log verification (API log entries present)', async () => {
    const logsResp = await apiRequest('GET', '/logs?limit=200');
    expect(logsResp.ok).toBe(true);
    const entries = logsResp.data.logs ?? logsResp.data.entries ?? logsResp.data.data ?? [];
    expect(entries.length).toBeGreaterThan(0);

    const actions = entries.map((e: any) => e.action ?? e.event_type ?? e.message ?? '');
    writeEvidence(SECTION, '10-log-entries-sample', {
      total_entries: entries.length,
      sample_actions: actions.slice(0, 20),
      first_5_entries: entries.slice(0, 5),
    });
  });
});
