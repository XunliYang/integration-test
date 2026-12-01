// Sub-app mount FIT cases.
// Source CSV: integration-test/docs/plans/26-winter/testcases-openan-portal.csv
// Covers: FIT-openan-portal-subapp-mount-001 .. 009

import { test, expect } from '@playwright/test';
import {
  login, logout, shot, browserAuthCheck, lang, themePref,
  createAgentCard, deleteAgentCard, listAgentCard, ADMIN_USER, ADMIN_PASS,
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

test('FIT-openan-portal-subapp-mount-001: mount registry sub-app at /registry',
  C('FIT-openan-portal-subapp-mount-001', 'P0', 'smoke', 'registry-center'),
  async ({ page }) => {
    test.setTimeout(120_000);
    // fixture AgentCard
    expect(await createAgentCard('fit-portal-agent', 'FITPortal')).toBe(201);
    expect(await listAgentCard('FITPortal', 'fit-portal-agent')).toBe(200);

    await login(page);
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);

    const manage = page.waitForResponse((r) => r.url().includes('agent-cards/manage'));
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    expect((await manage).status()).toBe(200);

    await expect(page.locator('main')).not.toBeEmpty();
    await shot(page, 'FIT-openan-portal-subapp-mount-001');

    // fixture heading rendered inside the route container (data path assertion)
    await expect(page.getByRole('heading', { name: 'fit-portal-agent', exact: true })).toBeVisible({ timeout: 20_000 });

    // cleanup: delete fixture and re-query
    expect(await deleteAgentCard('fit-portal-agent', 'FITPortal')).toBe(200);
    expect(await listAgentCard('FITPortal', 'fit-portal-agent')).toBe(200);
    await logout(page);
  });

test('FIT-openan-portal-subapp-mount-002: mount orchestration sub-app at /orchestration',
  C('FIT-openan-portal-subapp-mount-002', 'P0', 'smoke', 'orchestration-center'),
  async ({ page }) => {
    await login(page);
    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');

    const wf = page.waitForResponse((r) => r.url().includes('/rest/v1/orchestrate/workflows'));
    const tpl = page.waitForResponse((r) => r.url().includes('/rest/v1/orchestrate/templates'));
    await page.reload();
    await expect(page.locator('nav')).toBeVisible();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    expect((await wf).status()).toBe(200);
    expect((await tpl).status()).toBe(200);

    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await expect(page.locator('main')).not.toBeEmpty();
    await expect(page.getByText('Plugin Error')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-subapp-mount-002');

    // cleanup: /registry → /orchestration, re-assert single mounted root
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    await expect(page.locator('main')).not.toBeEmpty();
  });

test('FIT-openan-portal-subapp-mount-003: share one session across mounted sub-apps',
  C('FIT-openan-portal-subapp-mount-003', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    await login(page);
    const cookie0 = (await page.context().cookies()).find((c) => c.name === 'session_token');
    expect(cookie0 && cookie0.httpOnly).toBe(true);
    expect((await browserAuthCheck(page)).authenticated).toBe(true);

    for (const [label, path] of [['Registry Center', '/registry'], ['Orchestration Center', '/orchestration'], ['Registry Center', '/registry']] as const) {
      await page.getByRole('button', { name: label, exact: true }).click();
      await expect.poll(() => page.evaluate(() => location.pathname)).toBe(path);
      await expect(page.locator('input[type="password"]')).toHaveCount(0);
    }
    const cookie1 = (await page.context().cookies()).find((c) => c.name === 'session_token');
    expect(cookie1 && cookie1.value === cookie0!.value).toBe(true);
    await shot(page, 'FIT-openan-portal-subapp-mount-003');

    // cleanup: logout, /registry → login card, no registry request
    await logout(page);
    let registryReq = false;
    page.on('request', (r) => { if (r.url().includes('/api/registry-center')) registryReq = true; });
    await page.goto('/registry');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    expect(registryReq).toBe(false);
  });

test('FIT-openan-portal-subapp-mount-004: open bookmarked sub-app URL with a live session',
  C('FIT-openan-portal-subapp-mount-004', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    await login(page);

    const page2 = await page.context().newPage();
    const wf = page2.waitForResponse((r) => r.url().includes('/rest/v1/orchestrate/workflows'));
    await page2.goto('/orchestration');
    await expect.poll(() => page2.evaluate(() => location.pathname)).toBe('/orchestration');
    expect((await wf).status()).toBe(200);
    await expect(page2.locator('input[type="password"]')).toHaveCount(0);
    await expect(page2.locator('main')).not.toBeEmpty();
    await shot(page2, 'FIT-openan-portal-subapp-mount-004', 'orchestration');

    const page3 = await page.context().newPage();
    await page3.goto('/registry');
    await expect.poll(() => page3.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page3.locator('input[type="password"]')).toHaveCount(0);
    await shot(page3, 'FIT-openan-portal-subapp-mount-004', 'registry');
    await page3.close();
    await page2.close();

    // cleanup: logout → bookmarked URL shows login card
    await logout(page);
    await page.goto('/orchestration');
    await expect(page.locator('input[type="password"]')).toBeVisible();
  });

test('FIT-openan-portal-subapp-mount-005: redirect unknown route to the first plugin route',
  C('FIT-openan-portal-subapp-mount-005', 'P1', 'full', 'registry-center'),
  async ({ page }) => {
    await login(page);
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');

    await page.goto('/fit-unknown-route');
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-subapp-mount-005');

    // the unknown path must not enter history
    await page.goBack();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');

    // requesting / mounts /registry
    await page.goto('/');
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');

    await logout(page);
  });

test('FIT-openan-portal-subapp-mount-006: keep host session when sub-app API returns 401',
  C('FIT-openan-portal-subapp-mount-006', 'P2', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    await page.route('**/api/registry-center/**', (route) =>
      route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ code: 401, status: 'error', message: 'Unauthorized' }) }));

    await login(page);
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Logout' })).toBeVisible();
    await shot(page, 'FIT-openan-portal-subapp-mount-006', 'fault');

    expect((await browserAuthCheck(page)).authenticated).toBe(true);

    // cleanup: remove interception, reload → data path restored
    await page.unroute('**/api/registry-center/**');
    await page.reload();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await logout(page);
  });

test('FIT-openan-portal-subapp-mount-007: keep the shell authenticated when a sub-app returns 500 or times out',
  C('FIT-openan-portal-subapp-mount-007', 'P0', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    test.setTimeout(120_000);
    await page.route('**/api/registry-center/**', (route) =>
      route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ code: 500, status: 'error', message: 'boom' }) }));

    await login(page);
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Logout' })).toBeVisible();
    await expect(page.getByText('Plugin Error')).toHaveCount(0);
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    const cookie0 = (await page.context().cookies()).find((c) => c.name === 'session_token')!.value;
    expect((await browserAuthCheck(page)).authenticated).toBe(true);
    await shot(page, 'FIT-openan-portal-subapp-mount-007', 'registry-500');

    // orchestration workflows aborted (timeout path)
    await page.unroute('**/api/registry-center/**');
    await page.route('**/rest/v1/orchestrate/workflows', (route) => route.abort('timedout'));
    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Logout' })).toBeVisible();
    await shot(page, 'FIT-openan-portal-subapp-mount-007', 'workflows-timeout');

    // registry still healthy while workflows timeout in place
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    expect((await browserAuthCheck(page)).authenticated).toBe(true);
    const cookie1 = (await page.context().cookies()).find((c) => c.name === 'session_token')!.value;
    expect(cookie1).toBe(cookie0);

    // cleanup: remove interceptions, reload /registry
    await page.unroute('**/rest/v1/orchestrate/workflows');
    await page.reload();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    await logout(page);
  });

test('FIT-openan-portal-subapp-mount-008: propagate theme and locale state into the mounted sub-apps',
  C('FIT-openan-portal-subapp-mount-008', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('i18nextLng', 'en'));
    const isDark = () => page.evaluate(() => document.documentElement.classList.contains('dark'));
    const colorScheme = () => page.evaluate(() => document.documentElement.style.colorScheme);
    const themeToggle = () => page.locator('nav button:has(svg.lucide-sun), nav button:has(svg.lucide-moon)');

    await login(page);
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    expect(await isDark()).toBe(true);
    await shot(page, 'FIT-openan-portal-subapp-mount-008', 'registry-dark');

    await themeToggle().click();
    await expect.poll(isDark).toBe(false);
    expect(await colorScheme()).toBe('light');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-subapp-mount-008', 'registry-light');

    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    await page.getByRole('button', { name: '中', exact: true }).click();
    expect(await lang(page)).toMatch(/^zh/);
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-subapp-mount-008', 'orchestration-zh');

    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.locator('input[type="password"]')).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-subapp-mount-008', 'registry-zh');

    // cleanup: restore en + dark
    await page.getByRole('button', { name: 'EN', exact: true }).click();
    expect(await lang(page)).toBe('en');
    await themeToggle().click();
    await expect.poll(isDark).toBe(true);
    expect(await themePref(page)).toBe('dark');
    await logout(page);
  });

test('FIT-openan-portal-subapp-mount-009: release the previous sub-app instance when the active route changes',
  C('FIT-openan-portal-subapp-mount-009', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    test.setTimeout(120_000);
    expect(await createAgentCard('fit-portal-lifecycle', 'FITPortal')).toBe(201);

    await login(page);
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.getByRole('heading', { name: 'fit-portal-lifecycle', exact: true })).toBeVisible({ timeout: 20_000 });

    await page.getByRole('button', { name: 'Orchestration Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');
    await expect(page.getByText('fit-portal-lifecycle')).toHaveCount(0);

    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await expect(page.getByRole('heading', { name: 'fit-portal-lifecycle', exact: true })).toBeVisible({ timeout: 20_000 });
    await shot(page, 'FIT-openan-portal-subapp-mount-009');

    // cleanup
    expect(await deleteAgentCard('fit-portal-lifecycle', 'FITPortal')).toBe(200);
    expect(await listAgentCard('FITPortal', 'fit-portal-lifecycle')).toBe(200);
    await logout(page);
  });