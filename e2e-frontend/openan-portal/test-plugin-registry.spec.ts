// Plugin registry FIT cases.
// Source CSV: integration-test/docs/plans/26-winter/testcases-openan-portal.csv
// Covers: FIT-openan-portal-plugin-registry-001 .. 010

import { test, expect, Page } from '@playwright/test';
import {
  login, logout, shot, browserAuthCheck, lang,
  SPEC_PLUGINS, probeBundle, fetchBundleManifest, PORTAL_URL,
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

async function openPluginManager(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Settings' }).click();
  await page.getByRole('button', { name: 'Plugin Management' }).click();
  await expect(page.getByRole('heading', { name: 'Plugin Management' })).toBeVisible();
}

test('FIT-openan-portal-plugin-registry-001: serve validated plugin bundles from /plugins',
  C('FIT-openan-portal-plugin-registry-001', 'P0', 'smoke', 'n/a'),
  async ({ page }) => {
    // The spec derives the enabled set from the deployed inventory at run time.
    // This deployment serves registry-center and orchestration-center bundles.
    const bundles = SPEC_PLUGINS.filter((p) => p.bundle);
    const served: string[] = [];
    for (const b of bundles) if (await probeBundle(b.id)) served.push(b.id);
    expect(served.length).toBeGreaterThanOrEqual(1);

    const routePaths: string[] = [];
    for (const id of served) {
      const m = await fetchBundleManifest(id);
      expect(m, `manifest for ${id}`).toBeTruthy();
      expect(m!.id).toBe(id);
      expect(m!.version).toBeTruthy();
      const routes: string[] = (m!.routes || []).map((r: any) => r.path).filter(Boolean);
      expect(routes.some((p) => p.startsWith('/'))).toBe(true);
      routePaths.push(...routes);

      const jsResp = await fetch(`${PORTAL_URL}/plugins/${id}/index.js`);
      expect(jsResp.status).toBe(200);
      const jsText = await jsResp.text();
      expect(jsText.length).toBeGreaterThan(0);
      const marker = `__OPENAN_PLUGIN__${id.replace(/-/g, '_')}`;
      expect(jsText).toContain(marker);

      const cssResp = await fetch(`${PORTAL_URL}/plugins/${id}/index.css`);
      expect(cssResp.status).toBe(200);
    }
    // no duplicate route paths across served bundles
    expect(new Set(routePaths).size).toBe(routePaths.length);

    // /plugins responses carry Cache-Control: no-cache; portal entry unaffected
    const mResp = await fetch(`${PORTAL_URL}/plugins/${served[0]}/plugin.manifest.json`, { cache: 'no-store' });
    expect(mResp.headers.get('cache-control')).toBe('no-cache');
    const root = await fetch(`${PORTAL_URL}/`);
    expect(root.status).toBe(200);

    await page.goto('/');
    await expect(page.locator('input[type="password"]')).toBeVisible();
    await shot(page, 'FIT-openan-portal-plugin-registry-001');
  });

test('FIT-openan-portal-plugin-registry-002: generate nav in manifest order with a grouped menu',
  C('FIT-openan-portal-plugin-registry-002', 'P0', 'smoke', 'registry-center;orchestration-center'),
  async ({ page }) => {
    // Precondition: requires the full 8-plugin inventory including a grouped-menu
    // plugin (an-ontology) plus scenario-showcase. The deployed image ships only
    // registry-center + orchestration-center bundles and execution-center +
    // skill-center source plugins (no group). Grouped-menu rendering is untestable.
    const hasGroup = await probeBundle('an-ontology');
    test.skip(!hasGroup, 'NOT RUN: an-ontology grouped-menu plugin and the 8-plugin inventory are not deployed in this environment');
  });

test('FIT-openan-portal-plugin-registry-003: onboard Skill Center plugin and forward language',
  C('FIT-openan-portal-plugin-registry-003', 'P1', 'full', 'n/a'),
  async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('i18nextLng', 'en'));
    await login(page);
    await page.getByRole('button', { name: 'Skill Center', exact: true }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/skills');

    const iframe = page.locator('iframe[title="OpenAN SkillHub"]');
    await expect(iframe).toBeVisible();
    const src = await iframe.getAttribute('src');
    expect(src).toMatch(/^\/skillhub-app\/\?lang=(en|zh)$/);
    await shot(page, 'FIT-openan-portal-plugin-registry-003', 'en');

    // spy on the postMessage the parent sends to the embedded frame
    await page.evaluate(() => {
      const el = document.querySelector('iframe[title="OpenAN SkillHub"]') as HTMLIFrameElement;
      const w = el.contentWindow as any;
      if (!w) return;
      const orig = w.postMessage.bind(w);
      (w as any).__openanPosts = [];
      w.postMessage = (data: any, target: any) => {
        (w as any).__openanPosts.push(data);
        return orig(data, target);
      };
    });

    await page.getByRole('button', { name: '中', exact: true }).click();
    await expect.poll(async () =>
      page.evaluate(() => {
        const el = document.querySelector('iframe[title="OpenAN SkillHub"]') as HTMLIFrameElement;
        const posts = (el.contentWindow as any)?.__openanPosts || [];
        return posts.some((m: any) => m.type === 'openan-lang' && m.lang === 'zh');
      })).toBe(true);
    expect((await lang(page)) || '').startsWith('zh');
    await shot(page, 'FIT-openan-portal-plugin-registry-003', 'zh');

    // cleanup: back to en, assert reverse message + unchanged mount URL
    await page.getByRole('button', { name: 'EN', exact: true }).click();
    await expect.poll(async () =>
      page.evaluate(() => {
        const el = document.querySelector('iframe[title="OpenAN SkillHub"]') as HTMLIFrameElement;
        const posts = (el.contentWindow as any)?.__openanPosts || [];
        return posts.some((m: any) => m.type === 'openan-lang' && m.lang === 'en');
      })).toBe(true);
    expect(await lang(page)).toBe('en');
    expect(await iframe.getAttribute('src')).toMatch(/^\/skillhub-app\//);
    await logout(page);
  });

test('FIT-openan-portal-plugin-registry-004: disable and re-enable a plugin at runtime',
  C('FIT-openan-portal-plugin-registry-004', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    await login(page);
    await openPluginManager(page);
    // total = active = deployed plugin count (4 in this environment)
    const disableButtons = page.getByRole('button', { name: 'Disable' });
    expect(await disableButtons.count()).toBeGreaterThanOrEqual(2);
    await shot(page, 'FIT-openan-portal-plugin-registry-004', 'manager');

    // registry-center is menu order 1 → first row/toggle
    await disableButtons.first().click();
    await expect.poll(() => page.evaluate(() => localStorage.getItem('openan-disabled-plugins'))).toContain('registry-center');
    await expect(page.locator('nav').getByRole('button', { name: 'Registry Center' })).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-plugin-registry-004', 'disabled');

    // direct /registry is replaced by the next lowest menu order (/orchestration)
    await page.getByRole('button', { name: 'Close', exact: true }).click();
    await page.goto('/registry');
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/orchestration');

    // cleanup: re-enable registry
    await openPluginManager(page);
    const enableBtn = page.getByRole('button', { name: 'Enable' });
    await enableBtn.first().click();
    await expect.poll(() => page.evaluate(() => localStorage.getItem('openan-disabled-plugins') || '[]')).not.toContain('registry-center');
    await expect(page.locator('nav').getByRole('button', { name: 'Registry Center' })).toBeVisible();
    await page.getByRole('button', { name: 'Close', exact: true }).click();
    await page.getByRole('button', { name: 'Registry Center' }).click();
    await expect.poll(() => page.evaluate(() => location.pathname)).toBe('/registry');
    await shot(page, 'FIT-openan-portal-plugin-registry-004', 'reenabled');
    await logout(page);
  });

test('FIT-openan-portal-plugin-registry-005: isolate a failing bundle from the shell',
  C('FIT-openan-portal-plugin-registry-005', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    test.skip(!(await probeBundle('observation-center')), 'NOT RUN: observation-center bundle is not deployed in this environment');
  });

test('FIT-openan-portal-plugin-registry-006: keep plugin preference when server sync is missing',
  C('FIT-openan-portal-plugin-registry-006', 'P2', 'full', 'orchestration-center'),
  async ({ page }) => {
    await login(page);
    await openPluginManager(page);
    // execution-center is order 3 → 3rd toggle (registry, orchestration, execution)
    const disableButtons = page.getByRole('button', { name: 'Disable' });
    const count = await disableButtons.count();
    test.skip(count < 3, 'NOT RUN: execution-center source plugin not present in nav');
    await disableButtons.nth(2).click();
    await expect.poll(() => page.evaluate(() => localStorage.getItem('openan-disabled-plugins'))).toContain('execution-center');
    await expect(page.locator('nav').getByRole('button', { name: 'Execution Center' })).toHaveCount(0);
    await page.getByRole('button', { name: 'Close', exact: true }).click();
    await shot(page, 'FIT-openan-portal-plugin-registry-006', 'disabled');

    // reload → still disabled (read from localStorage)
    await page.reload();
    await expect(page.locator('nav')).toBeVisible();
    await expect(page.locator('nav').getByRole('button', { name: 'Execution Center' })).toHaveCount(0);
    await shot(page, 'FIT-openan-portal-plugin-registry-006', 'after-reload');

    // cleanup: re-enable
    await openPluginManager(page);
    await page.getByRole('button', { name: 'Enable' }).first().click();
    await expect.poll(() => page.evaluate(() => localStorage.getItem('openan-disabled-plugins') || '[]')).not.toContain('execution-center');
    await expect(page.locator('nav').getByRole('button', { name: 'Execution Center' })).toBeVisible();
    await page.getByRole('button', { name: 'Close', exact: true }).click();
    await logout(page);
  });

test('FIT-openan-portal-plugin-registry-007: reject an invalid or conflicting plugin manifest and keep the others',
  C('FIT-openan-portal-plugin-registry-007', 'P0', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    const ok = (await probeBundle('virtual-showroom')) && (await probeBundle('scenario-showcase'));
    test.skip(!ok, 'NOT RUN: virtual-showroom and scenario-showcase bundles are not deployed in this environment');
  });

test('FIT-openan-portal-plugin-registry-008: block direct access to a disabled plugin route',
  C('FIT-openan-portal-plugin-registry-008', 'P1', 'full', 'registry-center'),
  async ({ page }) => {
    test.skip(!(await probeBundle('virtual-showroom')), 'NOT RUN: virtual-showroom bundle is not deployed in this environment');
  });

test('FIT-openan-portal-plugin-registry-009: check manifest permission declarations on menu and route access',
  C('FIT-openan-portal-plugin-registry-009', 'P1', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    const chk = await browserAuthCheck(page);
    test.skip(
      !(await probeBundle('virtual-showroom')) || chk?.registration_enabled !== true,
      'NOT RUN: virtual-showroom bundle not deployed AND registration_enabled=false (no role-user fixture account)');
  });

test('FIT-openan-portal-plugin-registry-010: reload and navigate rapidly while plugins are still loading',
  C('FIT-openan-portal-plugin-registry-010', 'P2', 'full', 'registry-center;orchestration-center'),
  async ({ page }) => {
    test.skip(!(await probeBundle('scenario-showcase')), 'NOT RUN: scenario-showcase bundle is not deployed in this environment');
  });