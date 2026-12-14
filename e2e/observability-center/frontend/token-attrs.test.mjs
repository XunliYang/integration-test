// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-token-attrs-001..003: token usage attribute tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/token-attrs.test.mjs
// Source: observability-center/src/lib/token-attrs.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'lib/token-attrs.js');
const tk = await import(pathToFileURL(SRC).href);
const { hasTokenUsage, getTokenTotal, isTokenCardKey } = tk;

await check('FIT-observability-center-token-attrs-001: hasTokenUsage detects token attributes', async () => {
    assert.equal(hasTokenUsage({ 'gen_ai.usage.input_tokens': 100 }), true);
    assert.equal(hasTokenUsage({ 'gen_ai.usage.output_tokens': 50 }), true);
    assert.equal(hasTokenUsage({ 'other.key': 'val' }), false);
    assert.equal(hasTokenUsage(null), false);
});

await check('FIT-observability-center-token-attrs-002: getTokenTotal sums input and output', async () => {
    assert.equal(getTokenTotal({ 'gen_ai.usage.input_tokens': 100, 'gen_ai.usage.output_tokens': 50 }), 150);
    assert.equal(getTokenTotal({ 'gen_ai.usage.input_tokens': 200 }), 200);
    assert.equal(getTokenTotal(null), 0);
});

await check('FIT-observability-center-token-attrs-003: isTokenCardKey identifies card keys', async () => {
    assert.equal(isTokenCardKey('gen_ai.usage.input_tokens'), true);
    assert.equal(isTokenCardKey('gen_ai.usage.output_tokens'), true);
    assert.equal(isTokenCardKey('gen_ai.request.model'), true);
    assert.equal(isTokenCardKey('other.key'), false);
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
