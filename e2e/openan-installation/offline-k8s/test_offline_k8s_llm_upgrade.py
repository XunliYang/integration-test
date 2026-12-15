import base64

import pytest

from utils.env import install_config
from utils.helm_install import add_vendor_credential, wait_pods_ready
from utils.llm_reconfig import (
    KEY_AFTER,
    KEY_BEFORE,
    MODEL_AFTER,
    MODEL_BEFORE,
    pod_uids,
    require_stub_host,
    scratch_dir,
    semantic_query,
    start_stub,
    wait_pods_replaced,
)
from utils.offline_install import (
    access_base,
    helm_revision,
    install_offline_k8s,
    offline_k8s_bundle,
    secret_data,
    uninstall_offline_k8s,
    write_offline_config,
)
from utils.shell import kubectl

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    pytest.mark.offline,
    pytest.mark.full,
    getattr(pytest.mark, "skip-temporarily"),
]

OFFLINE_PODS = ("registry-center", "orchestration-center", "openan-frontend")
#: The offline installer keeps the two chat keys in one Secret (scripts/install.sh, LLM_PAIRS).
LLM_SECRET = "openan-llm-keys"
LLM_ENTRIES = {"registry": "registry-chat", "orchestration": "orch-chat"}


def _wait_offline_pods() -> None:
    assert wait_pods_ready(OFFLINE_PODS), kubectl(["-n", "openan", "get", "pods"]).output


def _config_with(bundle, cfg, directory, model: str, key: str, stub) -> None:
    """config.env copy with both centres on the stub's chat endpoint and the given model and key."""
    return write_offline_config(
        bundle, cfg, directory, REGISTRY_CHAT_MODEL=model, REGISTRY_CHAT_URL=stub.chat_url(), REGISTRY_CHAT_APIKEY=key,
        ORCH_CHAT_MODEL=model, ORCH_CHAT_URL=stub.chat_url(), ORCH_CHAT_APIKEY=key)


def _assert_secret_keys(key: str) -> None:
    data = secret_data(LLM_SECRET)
    for centre, entry in LLM_ENTRIES.items():
        assert base64.b64decode(data[entry]).decode() == key, f"{LLM_SECRET}/{entry} does not hold the key of {centre}"


def _query_and_check(stub, platform: str, token: str, key: str, model: str, moment: str) -> None:
    # The cluster entry serves registry-center under /registry.
    status, body = semantic_query(f"{platform.rstrip('/')}/registry", token)
    assert status == "200", f"{moment}: semantic query answered {status}: {body[:300]}"
    keys, models = stub.keys(), stub.models()
    assert keys == {key}, f"{moment}: the LLM stub received requests with keys {sorted(keys)}, expected only {key}"
    assert models == {model}, f"{moment}: the LLM stub received requests for models {sorted(models)}, expected only {model}"


@getattr(pytest.mark, "FIT-openan-installation-offline-k8s-003")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P1
@pytest.mark.skip(reason="the orchestration-center Pods of the offline stack were evicted before the case reached "
                         "the change of the chat settings, so its outcome on the offline installer is not known")
def test_offline_installer_rerun_with_changed_llm_settings_applies_them(require_profile, cleanup, request):
    require_profile("offline-node")
    require_stub_host()
    cfg = install_config()
    bundle = offline_k8s_bundle(cfg)
    cleanup.add("offline k8s uninstall", uninstall_offline_k8s, bundle, cfg)
    stub = start_stub(cleanup, [KEY_BEFORE], request)
    directory = scratch_dir("offline-k8s-003")
    config = _config_with(bundle, cfg, directory, MODEL_BEFORE, KEY_BEFORE, stub)
    install = install_offline_k8s(bundle, cfg, config=config, evidence_stem="offline-k8s-003-first")
    assert install.exit_code == 0, install.output
    _wait_offline_pods()
    platform = access_base(install.output)
    token = add_vendor_credential()
    revision = helm_revision()
    _query_and_check(stub, platform, token, KEY_BEFORE, MODEL_BEFORE, "before the change")
    pods_before = pod_uids()
    # QUICKSTART "Changing configuration and upgrading": LLM keys go into their Secret once; to rotate one,
    # delete the Secret and re-run the installer with the edited config.env.
    deleted = kubectl(["-n", "openan", "delete", "secret", LLM_SECRET], timeout=120)
    assert deleted.exit_code == 0, deleted.output
    config = _config_with(bundle, cfg, directory, MODEL_AFTER, KEY_AFTER, stub)
    rerun = install_offline_k8s(bundle, cfg, config=config, evidence_stem="offline-k8s-003-rerun")
    assert rerun.exit_code == 0, rerun.output
    _wait_offline_pods()
    assert helm_revision() == revision + 1, "the re-run did not create a new Helm revision"
    _assert_secret_keys(KEY_AFTER)
    wait_pods_replaced(pods_before)
    stub.accept(KEY_AFTER, clear=True)
    _query_and_check(stub, platform, token, KEY_AFTER, MODEL_AFTER, "after the change")
    uninstall = uninstall_offline_k8s(bundle, cfg, config=config)
    assert uninstall.exit_code == 0, uninstall.output


@getattr(pytest.mark, "FIT-openan-installation-offline-k8s-004")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P2
@pytest.mark.skip(reason="the suite's helper for a vendor credential reads a Secret the online wizard creates; "
                         "the offline installer does not create it, so the case cannot call registry-center")
def test_offline_installer_rerun_keeps_the_llm_key_when_its_secret_is_not_deleted(require_profile, cleanup, request):
    require_profile("offline-node")
    require_stub_host()
    cfg = install_config()
    bundle = offline_k8s_bundle(cfg)
    cleanup.add("offline k8s uninstall", uninstall_offline_k8s, bundle, cfg)
    stub = start_stub(cleanup, [KEY_BEFORE, KEY_AFTER], request)
    directory = scratch_dir("offline-k8s-004")
    config = _config_with(bundle, cfg, directory, MODEL_BEFORE, KEY_BEFORE, stub)
    install = install_offline_k8s(bundle, cfg, config=config, evidence_stem="offline-k8s-004-first")
    assert install.exit_code == 0, install.output
    _wait_offline_pods()
    platform = access_base(install.output)
    token = add_vendor_credential()
    # The cluster entry serves registry-center under /registry.
    status, body = semantic_query(f"{platform.rstrip('/')}/registry", token)
    assert status == "200", f"semantic query answered {status}: {body[:300]}"
    assert stub.keys() == {KEY_BEFORE}, sorted(stub.keys())
    # The documented trap: editing the key in config.env alone does not update the existing Secret.
    config = _config_with(bundle, cfg, directory, MODEL_BEFORE, KEY_AFTER, stub)
    rerun = install_offline_k8s(bundle, cfg, config=config, evidence_stem="offline-k8s-004-rerun")
    assert rerun.exit_code == 0, rerun.output
    _wait_offline_pods()
    _assert_secret_keys(KEY_BEFORE)
    stub.accept(KEY_BEFORE, KEY_AFTER, clear=True)
    _query_and_check(stub, platform, token, KEY_BEFORE, MODEL_BEFORE, "after the re-run without deleting the Secret")
    uninstall = uninstall_offline_k8s(bundle, cfg, config=config)
    assert uninstall.exit_code == 0, uninstall.output
