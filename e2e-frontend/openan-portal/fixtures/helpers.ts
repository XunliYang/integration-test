// OpenAN Portal E2E helpers.
//
// Source CSV: integration-test/docs/plans/26-winter/testcases-openan-portal.csv
// Covers: FIT-openan-portal-portal-shell-*, subapp-mount-*, plugin-registry-*
//
// Environment variables are read from the process environment (CI injects them;
// a local run sources integration-test/e2e/.env.local first):
//   PORTAL_BASE_URL / PORTAL_URL   portal entry (default http://127.0.0.1:18080)
//   OC_BASE_URL                    orchestration-center API (out-of-band calls)
//   REGISTRY_BASE_URL              registry-center API (fixture AgentCards)
//   OC_ADMIN_USER / OC_ADMIN_PASSWORD
//   REGISTRY_VENDOR_TOKEN          registry vendor token (AgentCard create/delete)
//   EVIDENCE_DIR                   screenshot output directory

import { test, expect, Page } from '@playwright/test';
import * as fs from 'node:fs';
import * as path from 'node:path';

export const PORTAL_URL = (process.env.PORTAL_BASE_URL || process.env.PORTAL_URL || 'http://127.0.0.1:18080').replace(/\/+$/, '');
export const OC_BASE = (process.env.OC_BASE_URL || 'http://127.0.0.1:15001').replace(/\/+$/, '');
export const REGISTRY_BASE = (process.env.REGISTRY_BASE_URL || 'http://127.0.0.1:15000').replace(/\/+$/, '');
export const ADMIN_USER = process.env.OC_ADMIN_USER || 'admin';
export const ADMIN_PASS = process.env.OC_ADMIN_PASSWORD || '';
export const VENDOR_TOKEN = process.env.REGISTRY_VENDOR_TOKEN || process.env.REGISTRY_ACCESS_TOKEN || '';
export const EVIDENCE_DIR = process.env.EVIDENCE_DIR || path.resolve(__dirname, '../../e2e/evidence');

// ── Plugin inventory (spec §5.4 / plan §2) ────────────────────────────────
export interface PluginInfo {
  id: string;
  label: string;
  route: string;
  order: number;
  bundle: boolean;
  group?: string;
}
export const SPEC_PLUGINS: PluginInfo[] = [
  { id: 'registry-center', label: 'Registry Center', route: '/registry', order: 1, bundle: true },
  { id: 'orchestration-center', label: 'Orchestration Center', route: '/orchestration', order: 2, bundle: true },
  { id: 'execution-center', label: 'Execution Center', route: '/execution', order: 3, bundle: false },
  { id: 'skill-center', label: 'Skill Center', route: '/skills', order: 6, bundle: false },
  { id: 'observation-center', label: 'Observation Center', route: '/observation', order: 7, bundle: true },
  { id: 'virtual-showroom', label: 'Demo Showcase', route: '/showroom', order: 8, bundle: true },
  { id: 'scenario-showcase', label: 'Scenario Showcase', route: '/scenario-showcase', order: 9, bundle: true },
  { id: 'an-ontology', label: 'AN Ontology', route: '/an-ontology', order: 9, bundle: true, group: 'Ontology' },
];

// ── Screenshot evidence ────────────────────────────────────────────────────
export async function shot(page: Page, caseId: string, suffix = ''): Promise<void> {
  if (!fs.existsSync(EVIDENCE_DIR)) fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
  const name = `${caseId}${suffix ? '-' + suffix : ''}.png`;
  await page.screenshot({ path: path.join(EVIDENCE_DIR, name), fullPage: true });
}

// ── UI login / logout ──────────────────────────────────────────────────────
// Login card inputs. NOTE: the deployed portal build predates the source
// `autoComplete` attributes, so selectors target type + placeholder instead.
export const USER_INPUT = 'input[type="text"]';
export const PASS_INPUT = 'input[type="password"]';

export async function login(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.locator(USER_INPUT)).toBeVisible();
  await page.fill(USER_INPUT, ADMIN_USER);
  await page.fill(PASS_INPUT, ADMIN_PASS);
  await page.getByRole('button', { name: 'Enter' }).click();
  await expect(page.locator('nav')).toBeVisible({ timeout: 30_000 });
}

export async function logout(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'Logout' }).click();
  await expect(page.locator(PASS_INPUT)).toBeVisible({ timeout: 30_000 });
}

// ── Out-of-band OC API (separate cookie jar; used for revocation fixtures) ──
export async function ocLoginViaApi(): Promise<string> {
  const resp = await fetch(`${OC_BASE}/rest/v1/orchestrate/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: ADMIN_USER, password: ADMIN_PASS }),
  });
  const setCookie = resp.headers.get('set-cookie') || '';
  const m = setCookie.match(/session_token=([^;]+)/);
  return m ? m[1] : '';
}

export async function ocLogoutViaApi(token: string): Promise<number> {
  const resp = await fetch(`${OC_BASE}/rest/v1/orchestrate/auth/logout`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
  return resp.status;
}

// ── Registry AgentCard fixtures (direct registry API, vendor token) ────────
function agentCard(name: string, org: string): Record<string, unknown> {
  return {
    name,
    description: `FIT fixture agent ${name}`,
    version: '1.0.0',
    defaultInputModes: ['application/json', 'text/plain'],
    defaultOutputModes: ['application/json', 'text/plain'],
    provider: { organization: org, url: 'https://github.com/project-openan' },
    skills: [{ id: `${name}-skill`, name: `${name}-skill`, description: `${name}-skill` }],
    capabilities: { streaming: true, pushNotifications: false, extensions: [] },
    supportedInterfaces: [
      { protocolBinding: 'HTTP+JSON', protocolVersion: '1.0.0', url: `http://127.0.0.1:9999/${name}` },
    ],
  };
}

export async function createAgentCard(name: string, org: string): Promise<number> {
  const resp = await fetch(`${REGISTRY_BASE}/rest/v1/registry-center/agent-cards`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${VENDOR_TOKEN}` },
    body: JSON.stringify({ agentCards: [agentCard(name, org)] }),
  });
  return resp.status;
}

export async function deleteAgentCard(name: string, org: string): Promise<number> {
  const resp = await fetch(`${REGISTRY_BASE}/rest/v1/registry-center/agent-cards/${org}/${name}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${VENDOR_TOKEN}` },
  });
  return resp.status;
}

export async function listAgentCard(org: string, name: string): Promise<number> {
  const resp = await fetch(`${REGISTRY_BASE}/rest/v1/registry-center/agent-cards/${org}/${name}`, {
    headers: { Authorization: `Bearer ${VENDOR_TOKEN}` },
  });
  return resp.status;
}

// ── Runtime plugin probe (is a bundle artifact actually served?) ───────────
export async function probeBundle(id: string): Promise<boolean> {
  try {
    const resp = await fetch(`${PORTAL_URL}/plugins/${id}/plugin.manifest.json`);
    return resp.status === 200;
  } catch {
    return false;
  }
}

export async function fetchBundleManifest(id: string): Promise<Record<string, any> | null> {
  try {
    const resp = await fetch(`${PORTAL_URL}/plugins/${id}/plugin.manifest.json`);
    if (resp.status !== 200) return null;
    return (await resp.json()) as Record<string, any>;
  } catch {
    return null;
  }
}

// ── Assertion helpers ──────────────────────────────────────────────────────
export async function navButtons(page: Page): Promise<string[]> {
  const nav = page.locator('nav').first();
  const buttons = await nav.locator('button').allTextContents();
  return buttons.map((s) => s.trim()).filter((s) => s.length > 0);
}

export async function authCheckJson(): Promise<any> {
  const resp = await fetch(`${PORTAL_URL}/api/orchestrate/rest/v1/orchestrate/auth/check`);
  if (resp.status !== 200) return null;
  const body = await resp.json();
  return body?.data ?? null;
}

// Auth state as seen through the BROWSER's cookie jar (same origin + session cookie).
export async function browserAuthCheck(page: Page): Promise<any> {
  return page.evaluate(async () => {
    try {
      const r = await fetch('/api/orchestrate/rest/v1/orchestrate/auth/check');
      if (r.status !== 200) return null;
      const body = await r.json();
      return body?.data ?? null;
    } catch {
      return null;
    }
  });
}

// local i18next language cache key used by i18next-browser-languagedetector.
export async function lang(page: Page): Promise<string | null> {
  return page.evaluate(() => localStorage.getItem('i18nextLng'));
}

export async function themePref(page: Page): Promise<string | null> {
  return page.evaluate(() => localStorage.getItem('theme'));
}
