// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// FIT-observability-center-span-001..003: span tree building tests
// Source CSV: docs/plans/26-winter/testcases-observability-center.csv
// Run: node e2e/observability-center/frontend/span.test.mjs
// Source: observability-center/src/lib/span.js
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

let failed = 0;
async function check(name, fn) {
    try { await fn(); console.log('PASS  ' + name); }
    catch (e) { failed += 1; console.log('FAIL  ' + name + '  -> ' + String(e && e.message || e).slice(0, 200)); }
}

const SRC = resolve(process.env.OBS_CENTER_SRC || '../../../../observability-center/src', 'lib/span.js');
const spanMod = await import(pathToFileURL(SRC).href);
const { buildSpanTree } = spanMod;

await check('FIT-observability-center-span-001: buildSpanTree builds parent-child relationships', async () => {
    const spans = [
        { spanID: 'root', parentSpanID: '', startOffsetMs: 0 },
        { spanID: 'child1', parentSpanID: 'root', startOffsetMs: 10 },
        { spanID: 'child2', parentSpanID: 'root', startOffsetMs: 20 },
    ];
    const tree = buildSpanTree(spans);
    assert.equal(tree.roots.length, 1);
    assert.equal(tree.roots[0].spanID, 'root');
    assert.equal(tree.children.get('root').length, 2);
});

await check('FIT-observability-center-span-002: buildSpanTree sorts children by startOffsetMs', async () => {
    const spans = [
        { spanID: 'root', parentSpanID: '', startOffsetMs: 0 },
        { spanID: 'b', parentSpanID: 'root', startOffsetMs: 20 },
        { spanID: 'a', parentSpanID: 'root', startOffsetMs: 10 },
    ];
    const tree = buildSpanTree(spans);
    const children = tree.children.get('root');
    assert.equal(children[0].spanID, 'a');
    assert.equal(children[1].spanID, 'b');
});

await check('FIT-observability-center-span-003: buildSpanTree handles orphan spans as roots', async () => {
    const spans = [
        { spanID: 'orphan1', parentSpanID: '', startOffsetMs: 0 },
        { spanID: 'orphan2', parentSpanID: 'nonexistent', startOffsetMs: 5 },
    ];
    const tree = buildSpanTree(spans);
    assert.equal(tree.roots.length, 2);
    assert.equal(tree.roots[0].spanID, 'orphan1');
    assert.equal(tree.roots[1].spanID, 'orphan2');
});

console.log(failed ? `\n${failed} FAILED` : '\nALL PASSED');
process.exit(failed ? 1 : 0);
