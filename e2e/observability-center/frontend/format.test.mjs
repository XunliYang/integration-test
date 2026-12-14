// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-format-001..010: format utility tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/format.test.mjs
// Source: observability-center/src/lib/format.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'lib/format.js');
const fmt = await import(pathToFileURL(SRC).href);
const { pad2, fmtTime, fmtClockMs, fmtAgo, fmtMs, fmtValue, fmtChartNum, shortAttrKey, agentStats } = fmt;

await check('FIT-observability-center-format-001: pad2 zero-pads to 2 digits', async () => {
    assert.equal(pad2(0), '00');
    assert.equal(pad2(5), '05');
    assert.equal(pad2(12), '12');
});

await check('FIT-observability-center-format-002: fmtTime formats ISO to MM-DD HH:mm:ss', async () => {
    const result = fmtTime('2026-01-15T10:30:00Z');
    assert.ok(/^\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(result), `unexpected format: ${result}`);
});

await check('FIT-observability-center-format-003: fmtTime returns input for invalid date', async () => {
    assert.equal(fmtTime('not-a-date'), 'not-a-date');
});

await check('FIT-observability-center-format-004: fmtMs formats milliseconds to human readable', async () => {
    assert.equal(fmtMs(50), '50 ms');
    assert.equal(fmtMs(1500), '1.5 s');
    assert.equal(fmtMs(15000), '15.00 s');
    assert.equal(fmtMs(null), '—');
});

await check('FIT-observability-center-format-005: fmtValue dispatches by unit', async () => {
    assert.equal(fmtValue('ms', 1500), '1.5 s');
    assert.equal(fmtValue('s', 1.5), '1.500 s');
    assert.equal(fmtValue('token', 42), '42 token');
    assert.equal(fmtValue('', 42), '42');
    assert.equal(fmtValue(null, 42), '42');
    assert.equal(fmtValue('ms', null), '—');
});

await check('FIT-observability-center-format-006: fmtClockMs formats ms epoch to clock', async () => {
    const d = new Date('2026-01-15T10:30:45.123Z');
    const result = fmtClockMs(d.getTime());
    assert.ok(/\d{2}:\d{2}:\d{2}\.\d{3}/.test(result), `unexpected: ${result}`);
    const full = fmtClockMs(d.getTime(), true);
    assert.ok(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}$/.test(full), `unexpected full: ${full}`);
});

await check('FIT-observability-center-format-007: fmtChartNum formats large numbers as k', async () => {
    assert.ok(fmtChartNum(15000, 'ms').includes('s'), `unexpected: ${fmtChartNum(15000, 'ms')}`);
    assert.equal(fmtChartNum(5000, 'token'), '5.0k');
    assert.equal(fmtChartNum(500, 'token'), '500');
    assert.equal(fmtChartNum(50000, ''), '50.0k');
});

await check('FIT-observability-center-format-008: shortAttrKey strips gen_ai prefixes', async () => {
    assert.equal(shortAttrKey('gen_ai.agent.a2at.task.type'), 'task.type');
    assert.equal(shortAttrKey('gen_ai.agent.a2a.operation.name'), 'a2a.operation.name');
    assert.equal(shortAttrKey('other.key'), 'other.key');
});

await check('FIT-observability-center-format-009: agentStats aggregates per service', async () => {
    const task = {
        trace: {
            spans: [
                { service: 'svc1', spanID: 's1', kind: 'SERVER', durationMs: 100, startOffsetMs: 0, status: 'ok' },
                { service: 'svc1', spanID: 's2', kind: 'CLIENT', durationMs: 50, startOffsetMs: 10, status: 'error' },
                { service: 'svc2', spanID: 's3', kind: 'SERVER', durationMs: 200, startOffsetMs: 5, status: 'ok' },
            ],
        },
    };
    const stats = agentStats(task);
    assert.equal(stats.length, 2);
    const svc1 = stats.find((s) => s.service === 'svc1');
    assert.ok(svc1, 'svc1 should be in stats');
    assert.equal(svc1.spans, 2);
    assert.equal(svc1.errors, 1);
    assert.equal(svc1.messages, 1);
});

await check('FIT-observability-center-format-010: fmtAgo returns relative time', async () => {
    const recent = new Date(Date.now() - 5000).toISOString();
    const result = fmtAgo(recent);
    assert.ok(typeof result === 'string' && result.length > 0);
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
