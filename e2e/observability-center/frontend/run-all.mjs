// SPDX-License-Identifier: Apache-2.0
// Copyright (c) 2026 Huawei Technologies Co., Ltd. All Rights Reserved.
// Run all frontend tests sequentially, exit non-zero on any failure
// Run: node e2e/observability-center/frontend/run-all.mjs
//
// The i18n/index.js module imports 'react' (for the browser). In Node tests
// we stub it so the pure-logic functions (t, hasText, detectLocale, etc.)
// can be tested without a full React install.
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync, existsSync } from 'node:fs';

const __dirname = dirname(fileURLToPath(import.meta.url));

// Create minimal react stub next to the test files AND in the source tree's
// node_modules so 'import "react"' from i18n/index.js resolves in Node
// without a full npm install.
function ensureReactStub(nodeModulesDir) {
    const reactDir = resolve(nodeModulesDir, 'react');
    if (!existsSync(resolve(reactDir, 'index.js'))) {
        mkdirSync(reactDir, { recursive: true });
        writeFileSync(resolve(reactDir, 'package.json'), '{"name":"react","version":"18.3.1","type":"module","main":"index.js","exports":{".":"./index.js"}}');
        writeFileSync(resolve(reactDir, 'index.js'), 'export function useEffect(){} export function useReducer(r,s){return [s,(a)=>s]} export default {}');
    }
}

ensureReactStub(resolve(__dirname, 'node_modules'));

// Also stub react in the source tree so the i18n module can resolve it
const srcRoot = process.env.OBS_CENTER_SRC || resolve(__dirname, '..', '..', '..', '..', 'observability-center', 'src');
if (existsSync(srcRoot)) {
    ensureReactStub(resolve(srcRoot, 'node_modules'));
}

const tests = [
    'config.test.mjs',
    'obs-api.test.mjs',
    'obs-adapter.test.mjs',
    'token-attrs.test.mjs',
    'metric-map.test.mjs',
    'i18n.test.mjs',
    'prom-query.test.mjs',
    'format.test.mjs',
    'net-error.test.mjs',
    'span.test.mjs',
    'urls.test.mjs',
];

let totalFailed = 0;
for (const f of tests) {
    const path = resolve(__dirname, f);
    console.log(`\n--- ${f} ---`);
    try {
        execFileSync(process.execPath, [path], { stdio: 'inherit' });
    } catch {
        totalFailed++;
    }
}

console.log(totalFailed ? `\n${totalFailed} FILE(S) FAILED` : '\nALL FILES PASSED');
process.exit(totalFailed ? 1 : 0);
