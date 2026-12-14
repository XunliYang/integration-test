// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-net-error-001..004: network error translation tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/net-error.test.mjs
// Source: observability-center/src/lib/net-error.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'lib/net-error.js');
const ne = await import(pathToFileURL(SRC).href);
const { explainNetworkError, summarizeNetworkError } = ne;

await check('FIT-observability-center-net-error-001: explainNetworkError returns hints for fetch failure', async () => {
    const hints = explainNetworkError('Failed to fetch');
    assert.ok(Array.isArray(hints));
    assert.ok(hints.length > 0, 'should return hints for fetch failure');
});

await check('FIT-observability-center-net-error-002: explainNetworkError detects timeout', async () => {
    const hints = explainNetworkError('The operation was aborted due to timeout');
    assert.ok(hints.length > 0, 'should detect timeout');
});

await check('FIT-observability-center-net-error-003: explainNetworkError detects 404 and 500', async () => {
    const hints404 = explainNetworkError('HTTP 404: Not Found');
    assert.ok(hints404.length > 0, 'should detect 404');
    const hints500 = explainNetworkError('HTTP 500: Internal Server Error');
    assert.ok(hints500.length > 0, 'should detect 500');
});

await check('FIT-observability-center-net-error-004: summarizeNetworkError returns summary for fetch failure', async () => {
    const summary = summarizeNetworkError('Failed to fetch');
    assert.ok(typeof summary === 'string' && summary.length > 0);
    const passthrough = summarizeNetworkError('Some other error');
    assert.equal(passthrough, 'Some other error');
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
