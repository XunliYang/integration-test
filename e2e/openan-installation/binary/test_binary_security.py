import pytest

from utils.binary_install import configure_llm_interactive, install_binary, uninstall_binary
from utils.env import install_config

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.online,
    pytest.mark.P1,
    pytest.mark.full,
]


@getattr(pytest.mark, "DFX-openan-installation-security-001")
@getattr(pytest.mark, "26-winter")
def test_api_key_input_is_masked_and_never_echoed_in_full(require_profile, cleanup):
    require_profile("online-vm")
    cfg = install_config()
    if not (cfg.llm_model and cfg.llm_api_url and cfg.llm_api_key):
        pytest.skip("OPENAN_INSTALL_LLM_MODEL / _API_URL / _API_KEY are not configured")
    cleanup.add("binary uninstall", uninstall_binary, cfg)
    install = install_binary(cfg, "--reg")
    assert install.exit_code == 0, install.output
    # configure_llm.sh writes the model and the URL to models.yaml and the API key
    # only to the service's private runtime env file (as LLM_CHAT_API_KEY).
    models_file = cfg.binary_dir / "registry-center" / "etc" / "config" / "models.yaml"
    runtime_env = cfg.binary_dir / "registry-center" / "etc" / "conf" / "openan-runtime.env"
    backup = runtime_env.read_bytes() if runtime_env.is_file() else None
    result = configure_llm_interactive(cfg, cfg.llm_model, cfg.llm_api_url, cfg.llm_api_key)
    assert result.exit_code == 0, result.output
    raw = result.output
    leaked = cfg.llm_api_key in raw
    assert not leaked, "API key plaintext appears in the captured script output"
    assert "*" * len(cfg.llm_api_key) in raw, "API key input is not echoed as one asterisk per character"
    # The script reports the stored key only as "***"; it prints neither the
    # plaintext nor an abbreviation of it.
    assert "key=***" in raw, "masked key form missing from the script output"
    assert f"{cfg.llm_api_key[:4]}...{cfg.llm_api_key[-4:]}" not in raw, "an abbreviation of the API key appears in the script output"
    assert cfg.llm_api_key not in models_file.read_text(), f"{models_file} must not contain the API key"
    key_line = next((line for line in runtime_env.read_text().splitlines() if line.startswith("LLM_CHAT_API_KEY=")), None)
    assert key_line is not None, f"LLM_CHAT_API_KEY is missing from {runtime_env}"
    assert cfg.llm_api_key in key_line, f"{runtime_env} does not contain the entered API key"
    if backup is not None:
        runtime_env.write_bytes(backup)
        assert runtime_env.read_bytes() == backup, f"{runtime_env} was not restored"
    uninstall = uninstall_binary(cfg)
    assert uninstall.exit_code == 0, uninstall.output
