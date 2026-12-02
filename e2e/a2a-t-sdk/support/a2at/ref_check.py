"""Checkers of the a2a-t-sdk harness (a2at-ref-check). Exit 0 when every check passes, 1 otherwise.

Inputs are looked up like the inputs of ``a2at-ref-client``; ``--actual`` and ``--out`` names are relative to the case
directory when they are not absolute.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from a2at.config import EXTENSION_URIS, NEGOTIATION_CONTEXT_KEY, TEMPLATE_URI_KEY
from a2at.paths import default_case_dir, dump, locate, output

MARKERS = ("{{", "(required)", "(optional)", "Requirement:")
NEGOTIATION = EXTENSION_URIS["Negotiation-T"]
ENVELOPE_KEYS = [NEGOTIATION, TEMPLATE_URI_KEY, NEGOTIATION_CONTEXT_KEY]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def normalize(value):
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


class Checks:
    def __init__(self):
        self.failures = []
        self.count = 0

    def that(self, condition: bool, message: str) -> None:
        self.count += 1
        if not condition:
            self.failures.append(message)

    def golden(self, golden_dir: Path, actual_dir: Path, language: str) -> None:
        """Every rendered envelope equals its golden file of the language: key order, template, performative and prompt text."""
        actual_paths = sorted(actual_dir.glob("*.json"))
        golden_paths = sorted(golden_dir.glob(f"*.{language}.json"))
        self.that(len(actual_paths) == len(golden_paths) and actual_paths, f"{len(actual_paths)} envelopes in {actual_dir}, {len(golden_paths)} golden files for {language}")
        for actual_path in actual_paths:
            actual = load(actual_path)
            golden_path = golden_dir / f"{actual_path.stem}.{language}.json"
            if not golden_path.is_file():
                self.that(False, f"{actual_path.name}: no golden file {golden_path.name}")
                continue
            golden = load(golden_path)
            self.that(list(actual) == ENVELOPE_KEYS, f"{actual_path.name}: key order {list(actual)}")
            self.that(actual.get(TEMPLATE_URI_KEY) == golden["template_uri"], f"{actual_path.name}: templateUri")
            context = actual.get(NEGOTIATION_CONTEXT_KEY) or {}
            self.that(context.get("performative") == golden["performative"],
                      f"{actual_path.name}: performative {context.get('performative')} instead of {golden['performative']}")
            self.that(normalize(context) == golden["negotiation_context"], f"{actual_path.name}: negotiationContext {context}")
            prompt = actual.get(NEGOTIATION) or ""
            self.that(prompt == golden["prompt_text"], f"{actual_path.name}: prompt text differs from the golden file")
            for marker in MARKERS:
                self.that(marker not in prompt, f"{actual_path.name}: contains {marker!r}")

    def json_equal(self, expected_path: Path, actual_path: Path) -> None:
        """``/validate`` answers: HTTP 200, success, and ``data`` equal to the expected data of each envelope."""
        expected = load(expected_path)
        actual = load(actual_path)
        if not all(isinstance(value, dict) and "body" in value for value in actual.values()):
            self.that(normalize(actual) == normalize(expected), "documents differ")
            return
        self.that(sorted(actual) == sorted(expected), f"validated {sorted(actual)} instead of {sorted(expected)}")
        for name, wanted in expected.items():
            result = actual.get(name)
            if result is None:
                continue
            body = result["body"]
            self.that(result["status"] == 200 and body.get("success") is True, f"{name}: status {result['status']} success {body.get('success')} {body.get('code')}")
            got = normalize(body.get("data"))
            self.that(got == normalize(wanted["data"]), f"{name}: data differs\n  expected {json.dumps(normalize(wanted['data']), ensure_ascii=False)}\n  actual   {json.dumps(got, ensure_ascii=False)}")

    def headings(self, templates_root: Path, actual_dir: Path, language: str) -> None:
        """The ``## `` headings of each rendered prompt equal, in order, the headings of its template; no marker remains."""
        for path in sorted(actual_dir.glob("*.json")):
            actual = load(path)
            family = next((key for key in actual if key.startswith("https://")), None)
            if family is None:
                continue
            template_path = templates_root / actual[TEMPLATE_URI_KEY] / language / "template.md"
            if not template_path.is_file():
                self.that(False, f"{path.name}: template {template_path} not found")
                continue
            template_headings = re.findall(r"^## (.+)$", template_path.read_text(encoding="utf-8"), re.M)
            actual_headings = re.findall(r"^## (.+)$", actual[family], re.M)
            self.that(actual_headings == template_headings, f"{path.name}: headings\n  template {template_headings}\n  actual   {actual_headings}")
            self.that(TEMPLATE_URI_KEY in actual and NEGOTIATION_CONTEXT_KEY not in actual, f"{path.name}: keys {list(actual)}")
            for marker in MARKERS[:1]:
                self.that(marker not in actual[family], f"{path.name}: contains {marker!r}")

    def interop(self, left: Path, right: Path, out: Path) -> None:
        report = {"identical": [], "marker_difference": [], "other_difference": []}
        for left_path in sorted(left.glob("*.json")):
            right_path = right / left_path.name
            if not right_path.is_file():
                report["other_difference"].append(f"{left_path.name}: missing on the other side")
                continue
            a, b = load(left_path), load(right_path)
            if list(a) != list(b):
                report["other_difference"].append(f"{left_path.name}: key order {list(a)} vs {list(b)}")
            for key in (TEMPLATE_URI_KEY, NEGOTIATION_CONTEXT_KEY):
                if key in a and normalize(a[key]) != normalize(b.get(key)):
                    report["other_difference"].append(f"{left_path.name}: {key} differs")
            family = next((key for key in a if key.startswith("https://")), None)
            if family is None:
                continue
            if a[family] == b[family]:
                report["identical"].append(left_path.name)
            elif re.sub(r" \((required|optional)\)", "", a[family]).strip() == re.sub(r" \((required|optional)\)", "", b[family]).strip():
                report["marker_difference"].append(left_path.name)
            else:
                report["other_difference"].append(left_path.name)
        dump(out, report)
        self.that(not report["other_difference"], f"interop differences: {report['other_difference']}")

    def catalog(self, python: Path, java: Path, expect: Path) -> None:
        expected = load(expect)
        py, ja = load(python), load(java)
        py_templates, ja_templates = set(py["templates"]), set(ja["templates"])
        self.that(sorted(py_templates - ja_templates) == sorted(expected["python_only_templates"]), f"python-only templates {sorted(py_templates - ja_templates)}")
        self.that(not sorted(ja_templates - py_templates), f"java-only templates {sorted(ja_templates - py_templates)}")
        self.that(sorted(set(py["scenarios"]) - set(ja["scenarios"])) == sorted(expected["python_only_scenarios"]), "scenario difference")
        self.that(len(py_templates) == expected["python_template_count"] and len(ja_templates) == expected["java_template_count"], "template counts")

    def secret(self, key: str, files: list[Path]) -> None:
        for path in files:
            if path.is_file():
                self.that(key not in path.read_text(encoding="utf-8", errors="replace"), f"{path.name}: secret found")

    def same_image(self, first: Path, second: Path) -> None:
        def digest(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest()

        self.that(digest(first) == digest(second), "image digests differ")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case-dir", type=Path, default=None, help="directory the relative --actual / --out names belong to")
    parser.add_argument("--golden", help="directory of the golden Negotiation-T prompts")
    parser.add_argument("--actual", help="directory of the rendered envelopes")
    parser.add_argument("--language", default="en-US", help="language of the golden files and templates")
    parser.add_argument("--json-equal", nargs=2, metavar=("EXPECTED", "ACTUAL"))
    parser.add_argument("--headings-against", help="templates root of the SDK, or sdk:templates for the installed SDK")
    parser.add_argument("--interop", nargs=2, metavar=("LEFT", "RIGHT"), help="directories of the two SDKs to compare")
    parser.add_argument("--out", help="output file of the interop report")
    parser.add_argument("--catalog-diff", nargs=2, metavar=("PYTHON", "JAVA"))
    parser.add_argument("--expect", help="expected catalogue difference document")
    parser.add_argument("--secret", nargs="+", metavar=("KEY", "FILE"))
    parser.add_argument("--same-image", nargs=2, metavar=("FIRST", "SECOND"))
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    case_dir = args.case_dir or default_case_dir()
    checks = Checks()

    def located(value: str) -> Path:
        return locate(value, case_dir)

    if args.golden:
        checks.golden(located(args.golden), located(args.actual), args.language)
    if args.json_equal:
        checks.json_equal(located(args.json_equal[0]), located(args.json_equal[1]))
    if args.headings_against:
        checks.headings(located(args.headings_against), located(args.actual), args.language)
    if args.interop:
        checks.interop(located(args.interop[0]), located(args.interop[1]), output(args.out, case_dir))
    if args.catalog_diff:
        checks.catalog(located(args.catalog_diff[0]), located(args.catalog_diff[1]), located(args.expect))
    if args.secret:
        checks.secret(args.secret[0], [located(item) for item in args.secret[1:]])
    if args.same_image:
        checks.same_image(located(args.same_image[0]), located(args.same_image[1]))
    for failure in checks.failures:
        print("FAIL", failure)
    print(f"{'PASS' if not checks.failures else 'FAIL'} {checks.count - len(checks.failures)}/{checks.count} checks")
    return 1 if checks.failures else 0


if __name__ == "__main__":
    sys.exit(main())
