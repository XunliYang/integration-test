// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-obs-api-001..006: HTTP client tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/obs-api.test.mjs
// Source: observability-center/src/services/obs-api.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'services/obs-api.js');
const obsApi = await import(pathToFileURL(SRC).href);
const { joinUrl, createObsClient, ApiError, anyValue, attrsToObject } = obsApi;

await check('FIT-observability-center-obs-api-001: joinUrl concatenates baseUrl and path', async () => {
    assert.equal(joinUrl('https://host.example.com/', '/api/v1/observability/workflows'), 'https://host.example.com/api/v1/observability/workflows');
    assert.equal(joinUrl('', 'api/health'), '/api/health');
    assert.equal(joinUrl('https://host', 'path'), 'https://host/path');
});

await check('FIT-observability-center-obs-api-002: createObsClient calls health endpoint', async () => {
    let calledUrl = null;
    const mockFetch = async (url) => { calledUrl = url; return { ok: true, status: 200, text: async () => '{"status":"ready"}' }; };
    const client = createObsClient({ baseUrl: 'https://host.example.com', fetchImpl: mockFetch });
    const result = await client.health();
    assert.ok(calledUrl.includes('/api/observability/healthz'), `URL was: ${calledUrl}`);
    assert.equal(result.status, 'ready');
});

await check('FIT-observability-center-obs-api-003: listWorkflows sends POST with query body', async () => {
    let capturedMethod = null;
    let capturedBody = null;
    const mockFetch = async (url, init) => {
        capturedMethod = init.method;
        capturedBody = JSON.parse(init.body);
        return { ok: true, status: 200, text: async () => '{"items":[]}' };
    };
    const client = createObsClient({ baseUrl: 'https://host.example.com', fetchImpl: mockFetch });
    await client.listWorkflows({ limit: 10, status: 'completed' });
    assert.equal(capturedMethod, 'POST');
    assert.equal(capturedBody.status, 'completed');
    assert.equal(capturedBody.limit, 10);
});

await check('FIT-observability-center-obs-api-004: throws ApiError on non-2xx response', async () => {
    const mockFetch = async () => ({ ok: false, status: 500, text: async () => '{"message":"internal error"}' });
    const client = createObsClient({ baseUrl: 'https://host.example.com', fetchImpl: mockFetch });
    await assert.rejects(async () => { await client.health(); }, (e) => {
        return e instanceof ApiError && e.status === 500;
    });
});

await check('FIT-observability-center-obs-api-005: anyValue converts OTLP AnyValue to JS values', async () => {
    assert.equal(anyValue({ stringValue: 'hello' }), 'hello');
    assert.equal(anyValue({ intValue: '42' }), 42);
    assert.equal(anyValue({ doubleValue: '3.14' }), 3.14);
    assert.equal(anyValue({ boolValue: true }), true);
    assert.equal(anyValue(null), null);
});

await check('FIT-observability-center-obs-api-006: attrsToObject converts OTLP KeyValue array', async () => {
    const result = attrsToObject([
        { key: 'a', value: { stringValue: 'x' } },
        { key: 'b', value: { intValue: '1' } },
    ]);
    assert.deepEqual(result, { a: 'x', b: 1 });
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
