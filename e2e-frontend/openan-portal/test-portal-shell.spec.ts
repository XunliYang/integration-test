// Portal shell FIT cases.
// Source CSV: integration-test/docs/plans/26-winter/testcases-openan-portal.csv
// Covers: FIT-openan-portal-portal-shell-001 .. 009
//
// Environment deviations observed against the deployed portal (documented in
// the report): the deployed image ships only 2 bundle plugins (registry-center,
// orchestration-center) + 2 source plugins (execution-center, skill-center),
// and self-registration is disabled (registration_enabled=false). Assertions on
// the plugin inventory are therefore derived from the served set at runtime.

import { test, expect, Page } from '@playwright/test';
import {
  login, logout, shot, browserAuthCheck, lang, themePref,
  ocLoginViaApi, ocLogoutViaApi, ADMIN_USER, ADMIN_PASS,
  SPEC_PLUGINS, probeBundle, fetchBundleManifest,
} from './fixtures/helpers';

const C = (caseId: string, prio: string, exec: string, comps: string) => ({
  annotation: [
    { type: 'feature', description: 'openan-portal' },
    { type: 'environment', description: 'with-workload-cluster' },
    { type: 'components', description: comps },
    { type: 'priority', description: prio },
    { type: 'execution', description: exec },
    { type: 'case_id', description: caseId },
    { type: 'milestone', description: '26-winter' },
  ],
});

test('FIT-openan-portal-portal-shell-001: load shell and show login card without a session',
  C('FIT-openan-portal-portal-shell-001', 'P0', 'smoke', 'orchestration-center'),
  async ({ page }) => {
    const check = page.waitForResponse((r) => r.url().includes('/auth/check'));
    await page.goto('/');
    const resp = await check;
    expect(resp.status()).toBe(200);
    const body = await resp.json();
    expect(body.data.auth_required).toBe(true);
    expect(body.data.authenticated).toBe(false);

    expect(await page.title()).toBe('OpenAN Portal');
    await expect(page.locator('#root')).not.toBeEmpty();

    await expect(page.locator('input[type="text"]')).toBeVisible();
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Enter' })).toBeVisible();
    await expect(page.locator('nav')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-portal-shell-001');

    // cleanup: clear cookies/localStorage, reload, re-check no session left
    await page.context().clearCookies();
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect(page.locator('nav')).toHaveCount(0);
  });

test('FIT-openan-portal-portal-shell-002: sign in and render nav from plugin manifests',
  C('FIT-openan-portal-portal-shell-002', 'P0', 'smoke', 'orchestration-center'),
  async ({ page }) => {
    const loginResp = page.waitForResponse((r) => r.url().includes('/auth/login') && r.request().method() === 'POST');
    await login(page);
    const lr = await loginResp;
    expect(lr.status()).toBe(200);
    const lb = await lr.json();
    expect(lb.data.username).toBe('admin');
    expect(lb.data.role).toBe('admin');

    // login card gone; nav rendered
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    const buttons = (await page.locator('nav button').allTextContents()).map((s) => s.trim());
    expect(buttons).toContain('Registry Center');
    expect(buttons).toContain('Orchestration Center');

    // every served bundle manifest responds 200 with matching id + non-empty version
    const served: string[] = [];
    for (const p of SPEC_PLUGINS.filter((x) => x.bundle)) {
      if (await probeBundle(p.id)) served.push(p.id);
    }
    expect(served.length).toBeGreaterThanOrEqual(1);
    for (const id of served) {
      const m = await fetchBundleManifest(id);
      expect(m, `manifest for ${id} should be served`).toBeTruthy();
      expect(m!.id).toBe(id);
      expect(m!.version).toBeTruthy();
      expect((m!.routes || []).some((r: any) => typeof r.path === 'string' && r.path.startsWith('/'))).toBe(true);
    }
    await shot(page, 'FIT-openan-portal-portal-shell-002');

    // cleanup: logout and verify server session gone
    const logoutResp = page.waitForResponse((r) => r.url().includes('/auth/logout') && r.request().method() === 'POST');
    await logout(page);
    expect((await logoutResp).status()).toBe(200);
    expect((await browserAuthCheck(page)).authenticated).toBe(false);
  });

test('FIT-openan-portal-portal-shell-003: guard deep link until sign-in and resume the route',
  C('FIT-openan-portal-portal-shell-003', 'P1', 'full', 'orchestration-center'),
  async ({ page }) => {
    await page.goto('/orchestration');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');

    await page.fill('input[type="text"]', ADMIN_USER);
    await page.fill('input[type="password"]', ADMIN_PASS);
    const wf = page.waitForResponse((r) => r.url().includes('/rest/v1/orchestrate/workflows'));
    await page.getByRole('button', { name: 'Enter' }).click();
    await expect(page.locator('nav')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    expect((await wf).status()).toBe(200);
    await shot(page, 'FIT-openan-portal-portal-shell-003');

    // cleanup: logout and request /orchestration again
    await logout(page);
    let wfAgain = false;
    page.on('request', (r) => { if (r.url().includes('/rest/v1/orchestrate/workflows')) wfAgain = true; });
    await page.goto('/orchestration');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    expect(wfAgain).toBe(false);
  });

test('FIT-openan-portal-portal-shell-004: log out and confirm the session is revoked',
  C('FIT-openan-portal-portal-shell-004', 'P1', 'full', 'orchestration-center'),
  async ({ page }) => {
    await login(page);
    let cookies = await page.context().cookies();
    expect(cookies.some((c) => c.name === 'session_token')).toBe(true);
    expect((await browserAuthCheck(page)).authenticated).toBe(true);

    const logoutResp = page.waitForResponse((r) => r.url().includes('/auth/logout') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Logout' }).click();
    expect((await logoutResp).status()).toBe(200);
    cookies = await page.context().cookies();
    expect(cookies.some((c) => c.name === 'session_token')).toBe(false);
    await expect(page.locator('input[type="password"]')).toBeVisible();

    // direct /registry after logout → login card, no registry request
    let registryReq = false;
    page.on('request', (r) => { if (r.url().includes('/api/registry-center')) registryReq = true; });
    await page.goto('/registry');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    expect(registryReq).toBe(false);
    await shot(page, 'FIT-openan-portal-portal-shell-004');
  });

test('FIT-openan-portal-portal-shell-005: switch language and keep it after reload',
  C('FIT-openan-portal-portal-shell-005', 'P1', 'full', 'orchestration-center'),
  async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('i18nextLng', 'en'));
    await login(page);

    await expect(page.getByRole('button', { name: 'Settings' })).toBeVisible();
    await expect(page.locator('nav').getByText('Open Autonomous Networks')).toBeVisible();

    await page.getByRole('button', { name: '中', exact: true }).click();
    await expect(page.getByRole('button', { name: '设置' })).toBeVisible();
    await expect(page.locator('nav').getByText('开放自治网络')).toBeVisible();
    expect((await lang(page)) || '').startsWith('zh');
    await shot(page, 'FIT-openan-portal-portal-shell-005', 'zh');

    await page.reload();
    await expect(page.locator('nav')).toBeVisible();
    await expect(page.getByRole('button', { name: '设置' })).toBeVisible();
    expect((await lang(page)) || '').startsWith('zh');

    // cleanup: back to en
    await page.getByRole('button', { name: 'EN', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Settings' })).toBeVisible();
    expect(await lang(page)).toBe('en');
    await shot(page, 'FIT-openan-portal-portal-shell-005', 'en');
  });

test('FIT-openan-portal-portal-shell-006: toggle theme and keep it after reload',
  C('FIT-openan-portal-portal-shell-006', 'P1', 'full', 'orchestration-center'),
  async ({ page }) => {
    await login(page);

    const isDark = () => page.evaluate(() => document.documentElement.classList.contains('dark'));
    const colorScheme = () => page.evaluate(() => document.documentElement.style.colorScheme);
    const themeToggle = () => page.locator('nav button:has(svg.lucide-sun), nav button:has(svg.lucide-moon)');

    expect(await isDark()).toBe(true);
    expect(await colorScheme()).toBe('dark');
    expect(await themePref(page)).toBe('dark');

    await themeToggle().click();
    await expect.poll(isDark).toBe(false);
    expect(await colorScheme()).toBe('light');
    expect(await themePref(page)).toBe('light');
    await shot(page, 'FIT-openan-portal-portal-shell-006', 'light');

    await page.reload();
    await expect(page.locator('nav')).toBeVisible();
    await expect.poll(isDark).toBe(false);
    expect(await themePref(page)).toBe('light');

    // cleanup: restore dark
    await themeToggle().click();
    await expect.poll(isDark).toBe(true);
    expect(await themePref(page)).toBe('dark');
    await shot(page, 'FIT-openan-portal-portal-shell-006', 'restored');
  });

test('FIT-openan-portal-portal-shell-007: open admin user management route',
  C('FIT-openan-portal-portal-shell-007', 'P2', 'full', 'orchestration-center'),
  async ({ page }) => {
    await login(page);
    await page.getByRole('button', { name: 'Settings' }).click();
    const usersResp = page.waitForResponse((r) => r.url().includes('/auth/users') && r.request().method() === 'GET');
    await page.getByRole('button', { name: 'User Management' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/users');
    await expect(page.getByRole('heading', { name: 'User Management' })).toBeVisible();
    expect((await usersResp).status()).toBe(200);
    await expect(page.locator('tbody').getByText('admin', { exact: false })).toBeVisible();
    await shot(page, 'FIT-openan-portal-portal-shell-007');

    // cleanup: logout and request /users directly → login card, no /auth/users
    await logout(page);
    let usersAgain = false;
    page.on('request', (r) => { if (r.url().includes('/auth/users')) usersAgain = true; });
    await page.goto('/users');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/users');
    expect(usersAgain).toBe(false);
  });

test('FIT-openan-portal-portal-shell-008: hide the user-management menu and redirect /users for a non-admin session',
  C('FIT-openan-portal-portal-shell-008', 'P1', 'full', 'orchestration-center'),
  async ({ page }) => {
    // Precondition: needs self-registration (auth.register.enabled=true) to create a
    // role=user fixture account, or an environment-provisioned non-admin account.
    // The deployed orchestration-center reports registration_enabled=false and
    // exposes no admin user-provisioning API, so the non-admin fixture cannot be
    // created. Blocked by missing service capability — reported as NOT RUN.
    const chk = await browserAuthCheck(page);
    const regEnabled = chk?.registration_enabled === true;
    test.skip(!regEnabled, 'NOT RUN: registration_enabled=false and no non-admin account is provisioned in this environment');
    // (unreachable in this environment)
  });

test('FIT-openan-portal-portal-shell-009: refuse to restore protected routes after the session is revoked',
  C('FIT-openan-portal-portal-shell-009', 'P2', 'full', 'orchestration-center;registry-center'),
  async ({ page }) => {
    await login(page);
    const cookies = await page.context().cookies();
    const token = (cookies.find((c) => c.name === 'session_token') || {}).value || '';
    expect(token.length).toBeGreaterThan(0);
    expect((await browserAuthCheck(page)).role).toBe('admin');

    // revoke out-of-band (separate cookie jar; browser still holds the stale cookie)
    expect(await ocLogoutViaApi(token)).toBe(200);
    expect((await browserAuthCheck(page)).authenticated).toBe(false);

    // open /users → host-scope API 401 → login card, pathname stays /users
    await page.goto('/users');
    await expect(page.locator('input[type="password"]')).toBeVisible({ timeout: 20_000 });
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/users');
    await shot(page, 'FIT-openan-portal-portal-shell-009');

    // reload /registry → login card, no registry request
    let registryReq = false;
    page.on('request', (r) => { if (r.url().includes('/api/registry-center')) registryReq = true; });
    await page.goto('/registry');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    expect(registryReq).toBe(false);

    // cleanup: clear stale cookie, reload → login card
    await page.context().clearCookies();
    await page.reload();
    await expect(page.locator('input[type="password"]')).toBeVisible();
  });
