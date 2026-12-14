// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-prom-query-001..015: prom-query data layer tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/prom-query.test.mjs
// Source: observability-center/src/services/prom-query.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
let testNum = 0;
async function check(name, fn) {
    testNum++;
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'services/prom-query.js');
const pq = await import(pathToFileURL(SRC).href);

function makeMockClient(signalsByMetric) {
    return {
        getMetrics: async () => ({ signals: Object.entries(signalsByMetric).map(([metric, series]) => ({ metric, series })) }),
    };
}

function series(metric, labels, values) {
    return { metric: { __name__: metric, ...labels }, values };
}

// Each test uses a unique runId to avoid the module-level snapshotCache.
await check('FIT-observability-center-prom-query-001: fetchSeries returns series for known metric', async () => {
    const client = makeMockClient({ foo_total: [series('foo_total', { service_name: 'svc1' }, [[1000, '5']])] });
    const result = await pq.fetchSeries(client, `run-series-${testNum}`, 'foo_total');
    assert.equal(result.length, 1);
});

await check('FIT-observability-center-prom-query-002: fetchSeries throws for missing metric', async () => {
    const client = makeMockClient({});
    await assert.rejects(async () => { await pq.fetchSeries(client, `run-missing-${testNum}`, 'missing_total'); });
});

await check('FIT-observability-center-prom-query-003: fetchWorkflowDuration computes avg = sum/count', async () => {
    const base = 'gen_ai_agent_a2at_workflow_duration_milliseconds';
    const client = makeMockClient({
        [`${base}_sum`]: [series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_a2at_workflow_type: 'fault' }, [[1000, '600']])],
        [`${base}_count`]: [series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_a2at_workflow_type: 'fault' }, [[1000, '3']])],
    });
    const rows = await pq.fetchWorkflowDuration(client, `run-wf-dur-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].avg, 200);
    assert.equal(rows[0].count, 3);
});

await check('FIT-observability-center-prom-query-004: fetchWorkflowCount aggregates by service', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_workflow_count_total: [
            series('gen_ai_agent_a2at_workflow_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_workflow_type: 'fault', gen_ai_agent_a2at_workflow_status: 'completed' }, [[1000, '5']]),
            series('gen_ai_agent_a2at_workflow_count_total', { service_name: 'complaint-transport', gen_ai_agent_a2at_workflow_type: 'diag', gen_ai_agent_a2at_workflow_status: 'failed' }, [[1000, '2']]),
        ],
    });
    const rows = await pq.fetchWorkflowCount(client, `run-wf-cnt-${testNum}`);
    assert.equal(rows.length, 2);
    assert.equal(rows[0].service, 'complaint-waimo');
    assert.equal(rows[0].total, 5);
});

await check('FIT-observability-center-prom-query-005: fetchStepDuration groups by agent+service', async () => {
    const base = 'gen_ai_agent_a2at_step_duration_milliseconds';
    const client = makeMockClient({
        [`${base}_sum`]: [series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_workflow_step_status: 'success' }, [[1000, '300']])],
        [`${base}_count`]: [series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_workflow_step_status: 'success' }, [[1000, '2']])],
    });
    const rows = await pq.fetchStepDuration(client, `run-step-dur-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].agent, 'WAIMO Complaint Agent');
    assert.equal(rows[0].avg, 150);
});

await check('FIT-observability-center-prom-query-006: fetchStepCount aggregates by agent+service', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_step_count_total: [
            series('gen_ai_agent_a2at_step_count_total', { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_workflow_step_status: 'success' }, [[1000, '3']]),
        ],
    });
    const rows = await pq.fetchStepCount(client, `run-step-cnt-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].count, 3);
});

await check('FIT-observability-center-prom-query-007: fetchClientOperationDuration computes avg', async () => {
    const base = 'gen_ai_client_operation_duration_seconds';
    const client = makeMockClient({
        [`${base}_sum`]: [series(`${base}_sum`, { service_name: 'complaint-transport', gen_ai_agent_a2a_operation_name: 'SendMessage' }, [[1000, '0.5']])],
        [`${base}_count`]: [series(`${base}_count`, { service_name: 'complaint-transport', gen_ai_agent_a2a_operation_name: 'SendMessage' }, [[1000, '2']])],
    });
    const rows = await pq.fetchClientOperationDuration(client, `run-cli-op-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].operation, 'SendMessage');
    assert.equal(rows[0].avg, 0.25);
});

await check('FIT-observability-center-prom-query-008: fetchStreamingDuration computes avg', async () => {
    const base = 'gen_ai_agent_a2a_streaming_duration_seconds';
    const client = makeMockClient({
        [`${base}_sum`]: [series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_a2a_operation_name: 'SendStreamingMessage' }, [[1000, '1.2']])],
        [`${base}_count`]: [series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_a2a_operation_name: 'SendStreamingMessage' }, [[1000, '1']])],
    });
    const rows = await pq.fetchStreamingDuration(client, `run-stream-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].avg, 1.2);
});

await check('FIT-observability-center-prom-query-009: fetchTaskDuration computes per-task avg', async () => {
    const base = 'gen_ai_agent_a2at_task_duration_milliseconds';
    const client = makeMockClient({
        [`${base}_sum`]: [series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_a2at_task_type: 'fault', gen_ai_agent_a2at_task_object: 'obj1' }, [[1000, '800']])],
        [`${base}_count`]: [series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_a2at_task_type: 'fault', gen_ai_agent_a2at_task_object: 'obj1' }, [[1000, '4']])],
    });
    const rows = await pq.fetchTaskDuration(client, `run-task-dur-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].avg, 200);
    assert.equal(rows[0].object, 'obj1');
});

await check('FIT-observability-center-prom-query-010: fetchTaskCount returns per-task counts', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_task_count_total: [
            series('gen_ai_agent_a2at_task_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_task_type: 'fault', gen_ai_agent_a2at_task_object: 'obj1' }, [[1000, '4']]),
        ],
    });
    const rows = await pq.fetchTaskCount(client, `run-task-cnt-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].count, 4);
});

await check('FIT-observability-center-prom-query-011: fetchNegotiationRounds reads sum directly', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_negotiation_rounds_sum: [
            series('gen_ai_agent_a2at_negotiation_rounds_sum', { service_name: 'complaint-waimo', gen_ai_agent_a2at_negotiation_result: 'accept', gen_ai_agent_a2at_negotiation_id: 'neg-1' }, [[1000, '3']]),
        ],
    });
    const rows = await pq.fetchNegotiationRounds(client, `run-neg-rounds-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].rounds, 3);
    assert.equal(rows[0].result, 'accept');
});

await check('FIT-observability-center-prom-query-012: fetchNegotiationCount aggregates by service', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_negotiation_count_total: [
            series('gen_ai_agent_a2at_negotiation_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_negotiation_result: 'accept' }, [[1000, '2']]),
            series('gen_ai_agent_a2at_negotiation_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_negotiation_result: 'reject' }, [[1000, '1']]),
        ],
    });
    const rows = await pq.fetchNegotiationCount(client, `run-neg-cnt-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].total, 3);
    assert.equal(rows[0].results.length, 2);
});

await check('FIT-observability-center-prom-query-013: fetchNotificationCount splits sent/failed', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_notification_count_total: [
            series('gen_ai_agent_a2at_notification_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_notification_topic: 'alert', gen_ai_agent_a2at_notification_result: 'sent' }, [[1000, '5']]),
            series('gen_ai_agent_a2at_notification_count_total', { service_name: 'complaint-waimo', gen_ai_agent_a2at_notification_topic: 'alert', gen_ai_agent_a2at_notification_result: 'failed' }, [[1000, '1']]),
        ],
    });
    const rows = await pq.fetchNotificationCount(client, `run-notif-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].sent, 5);
    assert.equal(rows[0].failed, 1);
    assert.equal(rows[0].total, 6);
});

await check('FIT-observability-center-prom-query-014: fetchAuthorizationPreauthorizeCount aggregates by op type', async () => {
    const client = makeMockClient({
        gen_ai_agent_a2at_authorization_preauthorize_count_total: [
            series('gen_ai_agent_a2at_authorization_preauthorize_count_total', { service_name: 'complaint-west', gen_ai_agent_a2at_authorization_policy_operation_type: 'query', gen_ai_agent_a2at_authorization_result: 'allowed' }, [[1000, '3']]),
        ],
    });
    const rows = await pq.fetchAuthorizationPreauthorizeCount(client, `run-auth-cnt-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].operationType, 'query');
    assert.equal(rows[0].total, 3);
});

await check('FIT-observability-center-prom-query-015: fetchSubstepDuration groups by agent+service with statuses', async () => {
    const base = 'gen_ai_agent_a2at_substep_duration_milliseconds';
    const client = makeMockClient({
        [`${base}_sum`]: [
            series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_substep_status: 'success' }, [[1000, '200']]),
            series(`${base}_sum`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_substep_status: 'failed' }, [[1000, '100']]),
        ],
        [`${base}_count`]: [
            series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_substep_status: 'success' }, [[1000, '2']]),
            series(`${base}_count`, { service_name: 'complaint-waimo', gen_ai_agent_name: 'WAIMO Complaint Agent', gen_ai_agent_a2at_substep_status: 'failed' }, [[1000, '1']]),
        ],
    });
    const rows = await pq.fetchSubstepDuration(client, `run-substep-${testNum}`);
    assert.equal(rows.length, 1);
    assert.equal(rows[0].count, 3);
    assert.equal(rows[0].sum, 300);
    assert.equal(rows[0].avg, 100);
    assert.equal(rows[0].statuses.length, 2);
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
