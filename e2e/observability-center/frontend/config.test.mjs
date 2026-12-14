// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-config-001..007: config resolution tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/config.test.mjs
// Source: observability-center/src/lib/config.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

const g = globalThis;
let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

function freshWindow(search = '') {
    g.window = { location: { search }, __OPENAN_OBS_API__: undefined, __OPENAN_OBS_DATA_URL__: undefined };
    g.__OPENAN_OBS_RUNTIME__ = undefined;
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'lib/config.js');
const cfg = await import(pathToFileURL(SRC).href);

await check('FIT-observability-center-config-001: nothing configured -> disabled', async () => {
    freshWindow();
    assert.equal(cfg.isObsApiConfigured(), false);
    assert.equal(cfg.getObsConfig().enabled, false);
});

await check('FIT-observability-center-config-002: empty baseUrl -> enabled, same-origin', async () => {
    freshWindow();
    g.__OPENAN_OBS_RUNTIME__ = { baseUrl: '', timeoutMs: 5000, limit: 20 };
    const c = cfg.getObsConfig();
    assert.equal(c.enabled, true, 'must be enabled');
    assert.equal(c.baseUrl, '', 'empty baseUrl means same-origin');
    assert.equal(c.timeoutMs, 5000);
    assert.equal(c.listLimit, 20);
});

await check('FIT-observability-center-config-003: trailing slash trimmed from baseUrl', async () => {
    freshWindow();
    g.__OPENAN_OBS_RUNTIME__ = { baseUrl: 'https://host.example.com/' };
    const c = cfg.getObsConfig();
    assert.equal(c.enabled, true);
    assert.equal(c.baseUrl, 'https://host.example.com');
});

await check('FIT-observability-center-config-004: query param overrides global and runtime file', async () => {
    freshWindow('?obsApi=https://from-query.example');
    g.__OPENAN_OBS_RUNTIME__ = { baseUrl: 'https://from-file.example' };
    g.window.__OPENAN_OBS_API__ = { baseUrl: 'https://from-global.example' };
    assert.equal(cfg.getObsConfig().baseUrl, 'https://from-query.example');
});

await check('FIT-observability-center-config-005: limit clamped to 1..100', async () => {
    freshWindow();
    g.__OPENAN_OBS_RUNTIME__ = { baseUrl: '', limit: 9999 };
    assert.equal(cfg.getObsConfig().listLimit, 100);
    freshWindow();
    g.__OPENAN_OBS_RUNTIME__ = { baseUrl: '', limit: 0 };
    assert.equal(cfg.getObsConfig().listLimit, 50, 'invalid limit keeps default');
});

await check('FIT-observability-center-config-006: legacy DATA_URL non-JSON enables direct mode', async () => {
    freshWindow();
    g.window.__OPENAN_OBS_DATA_URL__ = 'https://legacy.example/api';
    const c = cfg.getObsConfig();
    assert.equal(c.enabled, true);
    assert.equal(c.baseUrl, 'https://legacy.example/api');
});

await check('FIT-observability-center-config-007: legacy DATA_URL .json stays disabled', async () => {
    freshWindow();
    g.window.__OPENAN_OBS_DATA_URL__ = '/plugins/observation-center/mock-collab-tasks.json';
    assert.equal(cfg.isObsApiConfigured(), false);
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
