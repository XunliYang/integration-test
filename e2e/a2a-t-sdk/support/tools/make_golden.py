"""Generate the negotiation matrix, the validate set, the crafted envelopes and the golden Negotiation-T prompts with the real SDK.

Also derives the ``expected.json`` documents of the peer-validation cases (validate set, Task-T and Authorization-T
fixtures) from the fixture data. Review the diff of ``static/`` after every run.

Usage (with a2a-t-sdk installed): python support/tools/make_golden.py e2e/a2a-t-sdk/static
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SUPPORT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SUPPORT))

from a2at.config import EXTENSION_URIS, NEGOTIATION_TEMPLATES, PERFORMATIVE_TEMPLATE_PHASE, load_json, sdk_env_text  # noqa: E402
from a2at.sdkfacade import Sdk, abort_data, context_from, ending_data, envelope, propose_data  # noqa: E402

NID = "11111111-1111-4111-8111-111111111111"
LANGUAGES = ("en-US", "zh-CN")
ABORT_URI = "Negotiation-T/common/abort/v1"
VALIDATE_SET = {"information-propose", "information-accept", "target-propose", "target-accept", "feasibility-propose", "feasibility-accept",
                "feasibility-reject", "information-abort"}
#: The performative the matrix entries carry in their context on purpose: the generator takes it from the addressed template.
CARRIED_PERFORMATIVE = {"PROPOSE": "ACCEPT", "ACCEPT": "REJECT", "REJECT": "ACCEPT", "ABORT": "ACCEPT"}
FAMILY_SETS = {"task": ("ran-energy-saving.create", "private-line-complaint", "ipran-service-assurance", "ran-intelligent-backup-battery-endurance.create"),
               "authz": ("policy-add", "policy-modify", "policy-delete", "policy-query")}
NEGOTIATION = EXTENSION_URIS["Negotiation-T"]


def template_uri(kind: str, performative: str) -> str:
    if performative == "ABORT":
        return ABORT_URI
    return NEGOTIATION_TEMPLATES[(kind, PERFORMATIVE_TEMPLATE_PHASE[performative])]


def entry(kind: str, performative: str, fixture: str, name: str | None = None) -> dict:
    return {"name": name or f"{kind}-{performative.lower()}", "kind": kind, "performative": performative, "template_uri": template_uri(kind, performative),
            "content": f"negotiation/{fixture}.json", "context": {"id": NID, "round": 1, "maxRounds": 5, "performative": CARRIED_PERFORMATIVE[performative]}}


def matrix_entries() -> list[dict]:
    entries = []
    for kind in ("information", "target", "feasibility"):
        for performative in ("PROPOSE", "ACCEPT", "REJECT"):
            fixture = "feasibility-evaluation-propose" if (kind, performative) == ("feasibility", "PROPOSE") else f"{kind}-{performative.lower()}"
            entries.append(entry(kind, performative, fixture))
        entries.append(entry(kind, "ABORT", "abort"))
    entries.append(entry("feasibility", "PROPOSE", "feasibility-alternative-propose", "feasibility-propose-alternative"))
    entries.append(entry("feasibility", "PROPOSE", "feasibility-confirm-propose", "feasibility-propose-confirm"))
    return entries


def render(sdk: Sdk, item: dict) -> dict:
    performative = item["performative"]
    context = context_from(item["context"])
    content = load_json(item["content"])["content"] if isinstance(item["content"], str) else item["content"]
    if performative == "PROPOSE":
        data = propose_data(item["kind"], content, context)
    elif performative == "ABORT":
        data = abort_data(content, context)
    else:
        data = ending_data(item["kind"], content, context)
    return envelope(sdk.generate_negotiation(performative, data, item["template_uri"]))


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def without_none(value):
    if isinstance(value, dict):
        return {key: without_none(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [without_none(item) for item in value]
    return value


def main() -> None:
    static = Path(sys.argv[1]).resolve()
    entries = matrix_entries()
    dump(static / "negotiation-matrix.json", entries)
    with tempfile.TemporaryDirectory() as tmp:
        for language in LANGUAGES:
            env_path = Path(tmp) / f"{language}.env"
            env_path.write_text(sdk_env_text(language=language), encoding="utf-8", newline="\n")
            sdk = Sdk(env_path, "client")
            for item in entries:
                result = render(sdk, item)
                dump(static / "golden" / "negotiation" / f"{item['name']}.{language}.json", {
                    "name": item["name"], "language": language, "performative": item["performative"],
                    "template_uri": item["template_uri"], "prompt_text": result[NEGOTIATION],
                    "negotiation_context": without_none(result["negotiationContext"])})
        for name in VALIDATE_SET:
            dump(static / "negotiation" / "validate-set" / f"{name}.json", next(item for item in entries if item["name"] == name))
        expected = {}
        for item in entries:
            if item["name"] in VALIDATE_SET:
                # The validator merges the rule-gate context parameters (id, round, maxRounds) into the extracted data.
                merged = {**load_json(item["content"])["content"], **{key: value for key, value in item["context"].items() if key != "performative"}}
                expected[item["name"]] = {"template_uri": item["template_uri"], "performative": item["performative"], "data": without_none(merged)}
        dump(static / "negotiation" / "validate-set" / "expected.json", expected)
        for family, names in FAMILY_SETS.items():
            dump(static / family / "expected.json", {name: {"data": load_json(f"{family}/{name}.json")["data"]} for name in names})
        accept = next(item for item in entries if item["name"] == "information-accept")
        env_path = Path(tmp) / "crafted.env"
        env_path.write_text(sdk_env_text(), encoding="utf-8", newline="\n")
        sdk = Sdk(env_path, "client")
        for name, context in (("invalid-id", {"id": "not-a-uuid", "round": 1, "maxRounds": 5, "performative": "ACCEPT"}),
                              ("round-6", {"id": NID, "round": 6, "maxRounds": 5, "performative": "ACCEPT"})):
            dump(static / "negotiation" / f"accept.{name}.envelope.json", render(sdk, {**accept, "context": context}))
    print(f"golden prompts: {len(entries) * len(LANGUAGES)}; validate set: {len(VALIDATE_SET)}; crafted envelopes: 2; expected documents: 3")


if __name__ == "__main__":
    main()
