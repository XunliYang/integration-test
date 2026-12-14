// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-obs-adapter-001..006: adapter tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/obs-adapter.test.mjs
// Source: observability-center/src/services/obs-adapter.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'services/obs-adapter.js');
const adapter = await import(pathToFileURL(SRC).href);
const { buildTask, buildListTask, buildListMeta, buildCharts, parsePoints, inferMetricType } = adapter;

await check('FIT-observability-center-obs-adapter-001: buildTask maps spans matching spanCount', async () => {
    const summary = {
        runId: 'run-1', traceId: 'trace-1', spanCount: 3, status: 'completed',
        startedAt: '2026-01-01T00:00:00Z', workflowType: 'fault-diagnosis',
        psop: { steps: [] },
    };
    const trace = {
        resourceSpans: [{
            resource: { attributes: [{ key: 'service.name', value: { stringValue: 'test-svc' } }] },
            scopeSpans: [{
                spans: [
                    { spanId: 's1', traceId: 'trace-1', name: 'workflow', startTimeUnixNano: '1000', endTimeUnixNano: '2000', kind: 1, attributes: [] },
                    { spanId: 's2', traceId: 'trace-1', name: 'step.intake', startTimeUnixNano: '1100', endTimeUnixNano: '1500', kind: 1, attributes: [] },
                    { spanId: 's3', traceId: 'trace-1', name: 'SendMessage', startTimeUnixNano: '1200', endTimeUnixNano: '1800', kind: 3, attributes: [] },
                ],
            }],
        }],
    };
    const logs = { items: [] };
    const metrics = { signals: [] };
    const task = buildTask(summary, trace, logs, metrics);
    assert.equal(task.trace.spans.length, 3, `span count was ${task.trace.spans.length}`);
    assert.equal(task.spanCount, 3);
    assert.ok(task.trace.spans.every((s) => s.traceID === 'trace-1'), 'every span belongs to trace-1');
});

await check('FIT-observability-center-obs-adapter-002: buildListTask produces rows with runId title status', async () => {
    const item = {
        runId: 'run-1', workflowType: 'fault_diagnosis', status: 'completed',
        startedAt: '2026-01-01T00:00:00Z', durationMs: 5000, spanCount: 10, traceId: 't1',
    };
    const row = buildListTask(item);
    assert.ok(row.runId, 'row has runId');
    assert.ok(row.title, 'row has title');
    assert.ok(row.status, 'row has status');
    assert.equal(typeof row.title, 'string');
});

await check('FIT-observability-center-obs-adapter-003: buildListMeta aggregates total and successRate', async () => {
    const list = {
        items: [],
        aggregates: { total: 100, success: 80, error: 20, successRate: 80.0 },
        facets: { workflowTypes: [{ value: 'fault-diagnosis', count: 50 }] },
        sourceStatus: {},
    };
    const meta = buildListMeta(list);
    assert.equal(meta.total, 100);
    assert.equal(typeof meta.successRate, 'number');
});

await check('FIT-observability-center-obs-adapter-004: buildCharts produces histograms and lines', async () => {
    const signals = [
        {
            metric: 'gen_ai_agent_a2at_task_duration_milliseconds_bucket',
            series: [{
                metric: { le: '100' },
                values: [[1000, '5'], [2000, '10']],
            }],
        },
        {
            metric: 'gen_ai_agent_a2at_workflow_count_total',
            series: [{
                metric: {},
                values: [[1000, '3'], [2000, '5']],
            }],
        },
    ];
    const charts = buildCharts(signals);
    assert.ok(Object.keys(charts.histograms).length > 0, `histograms was: ${JSON.stringify(Object.keys(charts.histograms))}`);
    assert.ok(Object.keys(charts.lines).length > 0, `lines was: ${JSON.stringify(Object.keys(charts.lines))}`);
});

await check('FIT-observability-center-obs-adapter-005: parsePoints parses Prometheus range values', async () => {
    const pts = parsePoints([[1000, '1.5'], [2000, '2.5'], [3000, 'invalid'], null]);
    assert.equal(pts.length, 2);
    assert.equal(pts[0].ts, 1000);
    assert.equal(pts[0].value, 1.5);
    assert.equal(pts[1].ts, 2000);
    assert.equal(pts[1].value, 2.5);
});

await check('FIT-observability-center-obs-adapter-006: inferMetricType deduces type from name suffix', async () => {
    assert.equal(inferMetricType('foo_bucket'), 'histogram');
    assert.equal(inferMetricType('foo_sum'), 'histogram');
    assert.equal(inferMetricType('foo_count'), 'counter');
    assert.equal(inferMetricType('foo_total'), 'counter');
    assert.equal(inferMetricType('foo'), 'gauge');
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
