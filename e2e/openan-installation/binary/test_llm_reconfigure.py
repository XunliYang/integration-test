import pytest

from utils.agentcard import make_sample_agent_card, register_card
from utils.binary_install import (
    REGISTRY_BASE,
    _private_env_value,
    install_binary,
    registry_auth_headers,
    run_binary_script,
    uninstall_binary,
    wait_orchestration_up,
    wait_registry_up,
)
from utils.env import install_config
from utils.llm_reconfig import KEY_AFTER, KEY_BEFORE, MODEL_AFTER, MODEL_BEFORE, semantic_query, start_stub
from utils.shell import run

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


def _restart_services() -> None:
    """The services read the LLM settings only at start; restart both and wait until they answer again."""
    restarted = run(["systemctl", "restart", "openan-registry-center.service", "openan-orchestration-center.service"], timeout=300)
    assert restarted.exit_code == 0, restarted.output
    wait_registry_up()
    wait_orchestration_up()


def _assert_llm_settings(cfg, model: str, key: str) -> None:
    """The chat model is in models.yaml of each centre; the key is only in its private runtime env."""
    for centre in ("registry-center", "orchestration-center"):
        text = (cfg.binary_dir / centre / "etc" / "config" / "models.yaml").read_text(encoding="utf-8")
        assert model in text, f"{centre}/etc/config/models.yaml does not hold the model {model}"
        assert key not in text, f"{centre}/etc/config/models.yaml holds the API key"
        assert _private_env_value(cfg, centre, "LLM_CHAT_API_KEY") == key, f"{centre} does not hold the new API key"


def _register_agent(cfg) -> None:
    """Register one published agent card, so that a semantic query has a candidate to select."""
    body, status = register_card(REGISTRY_BASE, make_sample_agent_card(), registry_auth_headers(cfg))
    assert status == "201", f"registering the agent answered {status}: {body[:200]}"


def _query_and_check(stub, key: str, model: str, moment: str) -> None:
    """Send the semantic query and check the chat request it makes.

    registry-center calls the chat model only to select among registered agents, so one agent is registered
    first; the stub is asked for the requests made during the query alone.
    """
    wait_registry_up()
    before = len(stub.records())
    status, body = semantic_query(REGISTRY_BASE)
    assert status == "200", f"{moment}: semantic query answered {status}: {body[:300]}"
    requests = stub.records()[before:]
    assert requests, f"{moment}: the semantic query made no chat request"
    keys = {request["key"] for request in requests}
    models = {request["model"] for request in requests}
    assert keys == {key}, f"{moment}: the chat requests were made with keys {sorted(keys)}, expected only {key}"
    assert models == {model}, f"{moment}: the chat requests were made for models {sorted(models)}, expected only {model}"


@getattr(pytest.mark, "FIT-openan-installation-llm-config-003")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P1
def test_rerunning_configure_llm_applies_the_new_settings(require_profile, cleanup, request):
    require_profile("online-vm")
    cfg = install_config()
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    stub = start_stub(cleanup, [KEY_BEFORE, KEY_AFTER], request)
    url = stub.chat_url("127.0.0.1")
    install = install_binary(cfg, evidence_stem="llm-config-003-install")
    assert install.exit_code == 0, install.output
    wait_registry_up()
    _configure_llm(cfg, MODEL_BEFORE, url, KEY_BEFORE, "llm-config-003-configure-before")
    _restart_services()
    # registry-center asks the chat model to choose among the registered agents; with none registered the
    # query returns an empty list without calling the model.
    _register_agent(cfg)
    _query_and_check(stub, KEY_BEFORE, MODEL_BEFORE, "after the first configuration")
    # The QUICKSTART allows configuring the LLM at any time after the installation by re-running the script.
    _configure_llm(cfg, MODEL_AFTER, url, KEY_AFTER, "llm-config-003-configure-after")
    _assert_llm_settings(cfg, MODEL_AFTER, KEY_AFTER)
    _restart_services()
    # The old key is revoked at the model provider: a service still holding it is refused.
    stub.accept(KEY_AFTER, clear=True)
    _query_and_check(stub, KEY_AFTER, MODEL_AFTER, "after the second configuration")
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
