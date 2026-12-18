import dataclasses
import pytest

from utils.env import install_config
from utils.helm_install import (
    FULL_STACK_PODS,
    add_vendor_credential,
    configure_online_helm,
    install_values,
    platform_base,
    require_helm_env,
    uninstall_online_helm,
    wait_pods_ready,
)
from utils.llm_reconfig import (
    KEY_AFTER,
    KEY_BEFORE,
    MODEL_AFTER,
    MODEL_BEFORE,
    pod_uids,
    require_stub_host,
    secret_value,
    semantic_query,
    start_stub,
    wait_pods_replaced,
)
from utils.offline_install import helm_revision
from utils.shell import kubectl

pytestmark = [
    getattr(pytest.mark, "openan-installation"),
    getattr(pytest.mark, "with-workload-cluster"),
    pytest.mark.full,
    getattr(pytest.mark, "skip-temporarily"),
]

#: The online wizard keeps each centre's chat key in its runtime Secret; the values file only names the Secret.
LLM_SECRETS = {"registry": ("openan-rc-runtime", "LLM_CHAT_API_KEY"),
               "orchestration": ("openan-oc-runtime", "LLM_CHAT_API_KEY")}


def _deploy_against_stub(cfg, cleanup, stem: str, request):
    """Configure and deploy the online stack with both centres on the stub (KEY_BEFORE, MODEL_BEFORE)."""
    stub = start_stub(cleanup, [KEY_BEFORE, KEY_AFTER], request)
    cfg = dataclasses.replace(cfg, llm_model=MODEL_BEFORE, llm_api_url=stub.chat_url(), llm_api_key=KEY_BEFORE)
    configure = configure_online_helm(cfg, evidence_stem=f"{stem}-configure")
    assert configure.exit_code == 0, configure.output
    install = install_values(cfg, evidence_stem=f"{stem}-install")
    assert install.exit_code == 0, install.output
    assert wait_pods_ready(FULL_STACK_PODS), kubectl(["-n", "openan", "get", "pods"]).output
    return stub, cfg


def _assert_stub_served(stub, after: int, key: str, model: str, moment: str) -> None:
    keys, models = stub.keys(after), stub.models(after)
    assert keys == {key}, f"{moment}: the LLM stub received requests with keys {sorted(keys)}, expected only {key}"
    assert models == {model}, f"{moment}: the LLM stub received requests for models {sorted(models)}, expected only {model}"


def _redeploy_with(cfg, cleanup, stem: str, *, model: str | None = None, url: str | None = None,
                   api_key: str | None = None) -> None:
    """Re-run the online wizard with changed chat settings and redeploy the generated values in place."""
    changes = {}
    if model is not None:
        changes["llm_model"] = model
    if url is not None:
        changes["llm_api_url"] = url
    if api_key is not None:
        changes["llm_api_key"] = api_key
    cfg = dataclasses.replace(cfg, **changes)
    configure = configure_online_helm(cfg, evidence_stem=f"{stem}-redeploy-configure")
    assert configure.exit_code == 0, configure.output
    redeploy = install_values(cfg, evidence_stem=f"{stem}-redeploy")
    assert redeploy.exit_code == 0, redeploy.output
    assert wait_pods_ready(FULL_STACK_PODS), kubectl(["-n", "openan", "get", "pods"]).output


def _query_and_check(stub, platform: str, token: str, key: str, model: str, moment: str) -> int:
    # The cluster entry serves registry-center under /registry.
    status, body = semantic_query(f"{platform.rstrip('/')}/registry", token)
    assert status == "200", f"{moment}: semantic query answered {status}: {body[:300]}"
    _assert_stub_served(stub, 0, key, model, moment)
    return stub.records()[-1]["seq"]


@getattr(pytest.mark, "FIT-openan-installation-helm-values-002")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P1
@pytest.mark.skip(reason="the online installer keeps the chat settings in the models ConfigMaps and the runtime Secrets "
                         "created by its wizard and does not update them on a later run "
                         "(https://github.com/project-openan/openan-installation/issues/75)")
def test_in_place_redeploy_with_changed_llm_settings_applies_them(require_profile, cleanup, request):
    require_profile("cluster-ops")
    require_stub_host()
    cfg = install_config()
    require_helm_env(cfg)
    cleanup.add("uninstall online helm", uninstall_online_helm, cfg)
    stub, cfg = _deploy_against_stub(cfg, cleanup, "helm-values-002", request)
    platform = platform_base("")
    token = add_vendor_credential()
    revision = helm_revision()
    _query_and_check(stub, platform, token, KEY_BEFORE, MODEL_BEFORE, "before the change")
    pods_before = pod_uids()
    _redeploy_with(cfg, cleanup, "helm-values-002", model=MODEL_AFTER, api_key=KEY_AFTER)
    assert helm_revision() == revision + 1, "the redeploy did not create a new Helm revision"
    for centre, (secret, entry) in LLM_SECRETS.items():
        assert secret_value(secret, entry) == KEY_AFTER, f"{secret} does not hold the new key of {centre}"
    wait_pods_replaced(pods_before)
    stub.accept(KEY_AFTER, clear=True)
    _query_and_check(stub, platform, token, KEY_AFTER, MODEL_AFTER, "after the change")
    uninstall = uninstall_online_helm(cfg)
    assert uninstall.exit_code == 0, uninstall.output


@getattr(pytest.mark, "FIT-openan-installation-helm-values-003")
@getattr(pytest.mark, "26-winter")
@pytest.mark.P1
@pytest.mark.skip(reason="the online installer keeps the chat settings in the models ConfigMaps and the runtime Secrets "
                         "created by its wizard and does not update them on a later run "
                         "(https://github.com/project-openan/openan-installation/issues/75)")
def test_in_place_redeploy_with_rotated_llm_key_applies_the_new_key(require_profile, cleanup, request):
    require_profile("cluster-ops")
    require_stub_host()
    cfg = install_config()
    require_helm_env(cfg)
    cleanup.add("uninstall online helm", uninstall_online_helm, cfg)
    stub, cfg = _deploy_against_stub(cfg, cleanup, "helm-values-003", request)
    platform = platform_base("")
    token = add_vendor_credential()
    revision = helm_revision()
    _query_and_check(stub, platform, token, KEY_BEFORE, MODEL_BEFORE, "before the rotation")
    pods_before = pod_uids()
    _redeploy_with(cfg, cleanup, "helm-values-003", api_key=KEY_AFTER)
    assert helm_revision() == revision + 1, "the redeploy did not create a new Helm revision"
    for centre, (secret, entry) in LLM_SECRETS.items():
        assert secret_value(secret, entry) == KEY_AFTER, f"{secret} does not hold the rotated key of {centre}"
    wait_pods_replaced(pods_before)
    # The old key is revoked at the model provider: a service still holding it is refused.
    stub.accept(KEY_AFTER, clear=True)
    _query_and_check(stub, platform, token, KEY_AFTER, MODEL_BEFORE, "after the rotation")
    uninstall = uninstall_online_helm(cfg)
    assert uninstall.exit_code == 0, uninstall.output
