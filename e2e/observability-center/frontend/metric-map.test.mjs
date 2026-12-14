// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-metric-map-001..004: metric mapping tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/metric-map.test.mjs
// Source: observability-center/src/services/metric-map.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'services/metric-map.js');
const mm = await import(pathToFileURL(SRC).href);
const { resolveMetricCharts, metricAvailability } = mm;

function mockHistogramCharts() {
    const base = 'gen_ai_agent_a2at_task_duration_milliseconds';
    return {
        supported: [base],
        histograms: {
            [base]: [
                { le: '50', labels: {}, points: [{ ts: 1000, value: 2 }, { ts: 2000, value: 5 }] },
                { le: '100', labels: {}, points: [{ ts: 1000, value: 5 }, { ts: 2000, value: 10 }] },
                { le: '+Inf', labels: {}, points: [{ ts: 1000, value: 10 }, { ts: 2000, value: 20 }] },
            ],
        },
        sums: { [base]: [{ labels: {}, points: [{ ts: 1000, value: 500 }, { ts: 2000, value: 1000 }] }] },
        counts: { [base]: [{ labels: {}, points: [{ ts: 1000, value: 10 }, { ts: 2000, value: 20 }] }] },
        lines: {},
    };
}

function mockCounterCharts() {
    const base = 'gen_ai_agent_a2at_workflow_count_total';
    return {
        supported: [base],
        histograms: {},
        sums: {},
        counts: {},
        lines: { [base]: [{ labels: {}, points: [{ ts: 1000, value: 3 }, { ts: 2000, value: 5 }] }] },
    };
}

await check('FIT-observability-center-metric-map-001: resolveMetricCharts returns histogram for duration', async () => {
    const charts = mockHistogramCharts();
    const result = resolveMetricCharts('gen_ai.agent.a2at.task.duration', charts);
    assert.equal(result.status, 'ok');
    assert.ok(result.hist, 'hist should be non-null');
    assert.equal(typeof result.avg, 'number');
    assert.ok(result.avg > 0, `avg was ${result.avg}`);
});

await check('FIT-observability-center-metric-map-002: resolveMetricCharts returns line for counter', async () => {
    const charts = mockCounterCharts();
    const result = resolveMetricCharts('gen_ai.agent.a2at.workflow.count', charts);
    assert.equal(result.status, 'ok');
    assert.ok(result.line, 'line should be non-null');
    assert.equal(result.hist, null);
});

await check('FIT-observability-center-metric-map-003: resolveMetricCharts returns unsupported for unknown', async () => {
    const result = resolveMetricCharts('unknown.metric.name', { supported: [] });
    assert.equal(result.status, 'unsupported');
});

await check('FIT-observability-center-metric-map-004: metricAvailability reports ok/empty/unsupported per metric', async () => {
    const charts = mockHistogramCharts();
    charts.supported.push('gen_ai_agent_a2at_workflow_count_total');
    charts.lines['gen_ai_agent_a2at_workflow_count_total'] = [{ labels: {}, points: [] }];
    const avail = metricAvailability(['gen_ai.agent.a2at.task.duration', 'unknown.metric'], charts);
    assert.equal(avail['gen_ai.agent.a2at.task.duration'], 'ok');
    assert.notEqual(avail['unknown.metric'], 'ok');
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
