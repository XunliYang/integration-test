import pytest

from utils.binary_install import (
    REGISTRY_BASE,
    install_binary,
    run_binary_script,
    uninstall_binary,
    wait_registry_up,
)
from utils.env import install_config
from utils.llm_reconfig import KEY_AFTER, KEY_BEFORE, MODEL_AFTER, MODEL_BEFORE, semantic_query, start_stub

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    getattr(pytest.mark, "26-winter"),
    pytest.mark.online,
    pytest.mark.full,
]


def _configure_llm(cfg, model: str, url: str, key: str, stem: str):
    """configure_llm.sh for both centres; the script asks model, URL and key once per centre."""
    answers = []
    for _ in ("--reg", "--orc"):
        answers += [
            (r"Enter LLM model name", model),
            (r"Enter LLM API URL", url),
            (r"Enter (?:your API key|API key \[\*\*\*\])", key),
        ]
    result = run_binary_script(cfg, "configure_llm.sh", "--reg", "--orc", answers=answers, evidence_stem=stem)
    assert result.exit_code == 0, result.output
    return result


def _llm_config(cfg, centre: str):
    return cfg.binary_dir / centre / "common" / "config" / "llm_config.json"


def _query_and_check(stub, key: str, model: str, moment: str) -> None:
    status, body = semantic_query(REGISTRY_BASE)
    assert status == "200", f"{moment}: semantic query answered {status}: {body[:300]}"
    keys, models = stub.keys(), stub.models()
    assert keys == {key}, f"{moment}: the LLM stub received requests with keys {sorted(keys)}, expected only {key}"
    assert models == {model}, f"{moment}: the LLM stub received requests for models {sorted(models)}, expected only {model}"


@getattr(pytest.mark, "FIT-openan-installation-llm-config-003")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P1
def test_rerunning_configure_llm_applies_the_new_settings(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    stub = start_stub(cleanup, [KEY_BEFORE, KEY_AFTER])
    url = stub.chat_url("127.0.0.1")
    install = install_binary(cfg, evidence_stem="llm-config-003-install")
    assert install.exit_code == 0, install.output
    wait_registry_up()
    _configure_llm(cfg, MODEL_BEFORE, url, KEY_BEFORE, "llm-config-003-configure-before")
    _query_and_check(stub, KEY_BEFORE, MODEL_BEFORE, "after the first configuration")
    # The QUICKSTART allows configuring the LLM at any time after the installation by re-running the script.
    _configure_llm(cfg, MODEL_AFTER, url, KEY_AFTER, "llm-config-003-configure-after")
    for centre in ("registry-center", "orchestration-center"):
        text = _llm_config(cfg, centre).read_text(encoding="utf-8")
        assert MODEL_AFTER in text and KEY_AFTER in text, f"{_llm_config(cfg, centre)} does not hold the new settings"
    # The old key is revoked at the model provider: a service still holding it is refused.
    stub.accept(KEY_AFTER, clear=True)
    _query_and_check(stub, KEY_AFTER, MODEL_AFTER, "after the second configuration")
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
