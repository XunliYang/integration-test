// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-i18n-001..003: i18n tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/i18n.test.mjs
// Source: observability-center/src/i18n/index.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'i18n/index.js');

function setupLocale(lang) {
    globalThis.window = globalThis.window || {};
    globalThis.document = { documentElement: { lang } };
    Object.defineProperty(globalThis, 'navigator', { value: { language: lang }, configurable: true });
}

await check('FIT-observability-center-i18n-001: t returns Chinese text for zh locale', async () => {
    setupLocale('zh-CN');
    const i18n = await import(pathToFileURL(SRC).href + '?t=' + Date.now());
    const text = i18n.t('common.untitledWorkflow');
    assert.ok(typeof text === 'string' && text.length > 0, 'text should be non-empty');
    assert.ok(/[\u4e00-\u9fa5]/.test(text), `expected CJK characters, got: ${text}`);
});

await check('FIT-observability-center-i18n-002: t falls back to English then key for missing translations', async () => {
    setupLocale('en-US');
    const i18n = await import(pathToFileURL(SRC).href + '?t=' + Date.now() + 'b');
    const missing = i18n.t('nonexistent.key.12345');
    assert.equal(missing, 'nonexistent.key.12345', 'missing key should return key itself');
    const existing = i18n.t('common.untitledWorkflow');
    assert.ok(typeof existing === 'string' && existing.length > 0, 'existing key should return text');
});

await check('FIT-observability-center-i18n-003: hasText returns true for keys in either locale', async () => {
    setupLocale('en-US');
    const i18n = await import(pathToFileURL(SRC).href + '?t=' + Date.now() + 'c');
    assert.equal(i18n.hasText('common.untitledWorkflow'), true);
    assert.equal(i18n.hasText('nonexistent.key.99999'), false);
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
