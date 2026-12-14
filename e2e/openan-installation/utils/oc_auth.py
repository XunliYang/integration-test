from __future__ import annotations

import json
import time
from dataclasses import dataclass

from utils.shell import EVIDENCE_DIR, curl_request, redact, register_secret, save_evidence

LOGIN_PATH = "/api/orchestrate/rest/v1/orchestrate/auth/login"
CHANGE_PASSWORD_PATH = "/api/orchestrate/rest/v1/orchestrate/auth/change-password"
# The frontend nginx only proxies the OC API under /api/orchestrate/; the bare
# /api/v1/auth/token path is 404 there.
TOKEN_PATH = "/api/orchestrate/api/v1/auth/token"
JSON_HEADERS = ["Content-Type: application/json"]
PASSWORD_CHANGE_REQUIRED = "Password change required"
TOKEN_FIELDS = frozenset({"access_token", "token_type", "expires_in"})


@dataclass(frozen=True)
class AdminToken:
    body: str
    status: str
    password: str
    changed: bool

    @property
    def payload(self) -> dict:
        return json.loads(self.body)


def _post(base: str, path: str, payload: dict, cookie_jar=None, evidence_stem: str | None = None):
    body, status = curl_request(
        "POST",
        f"{base}{path}",
        data=json.dumps(payload),
        headers=JSON_HEADERS,
        cookie_jar=cookie_jar,
    )
    if evidence_stem:
        # The answer is masked only for the evidence file. The caller reads
        # the access token from the unmasked answer: redact() also masks
        # credential-named fields such as access_token.
        save_evidence(f"{evidence_stem}-{path.replace('/', '_').strip('_')}", f"{status}\n{redact(body)}")
    return body, status


def _token(base: str, password: str, evidence_stem: str | None = None, cookie_jar=None):
    body, status = _post(
        base,
        TOKEN_PATH,
        {"username": "admin", "password": password},
        cookie_jar=cookie_jar,
        evidence_stem=evidence_stem,
    )
    return body, status, status == "200" and "access_token" in body


def get_admin_token(base: str, initial_password: str, evidence_stem: str | None = None) -> AdminToken:
    """Obtain an OC admin Bearer token, handling the first-boot forced password change.

    Flow per the OC auth contract: the first token call with the initial password
    returns 403 Password change required (no token issued). The web login then
    issues a session cookie, /auth/change-password clears the flag, and the token
    call succeeds with the new password. On re-runs against kept data the password
    may already be the derived changed one; both are tried. ``changed`` tells
    whether the forced-change branch was taken.
    """
    changed_password = initial_password + "1aA!"
    register_secret(initial_password, changed_password)

    body, status, issued = _token(base, initial_password, evidence_stem=evidence_stem)
    if issued:
        # The token is registered as soon as it is read, so that it is masked
        # when a caller includes the answer in a message.
        _register_access_token(body)
        return AdminToken(body, status, initial_password, changed=False)

    if status == "403" and PASSWORD_CHANGE_REQUIRED in body:
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        cookie_jar = EVIDENCE_DIR / f"oc-session-{time.strftime('%Y%m%d-%H%M%S')}.cookies"
        login_body, login_status = _post(
            base,
            LOGIN_PATH,
            {"username": "admin", "password": initial_password},
            cookie_jar=cookie_jar,
            evidence_stem=evidence_stem,
        )
        if login_status != "200":
            return AdminToken(login_body, login_status, initial_password, changed=False)
        change_body, change_status = _post(
            base,
            CHANGE_PASSWORD_PATH,
            {"old_password": initial_password, "new_password": changed_password},
            cookie_jar=cookie_jar,
            evidence_stem=evidence_stem,
        )
        if change_status != "200":
            return AdminToken(change_body, change_status, initial_password, changed=False)
        body, status, _ = _token(base, changed_password, evidence_stem=evidence_stem)
        if status == "200":
            _register_access_token(body)
        return AdminToken(body, status, changed_password, changed=True)

    body, status, _ = _token(base, changed_password, evidence_stem=evidence_stem)
    if status == "200" and "access_token" in body:
        _register_access_token(body)
        return AdminToken(body, status, changed_password, changed=False)
    return AdminToken(body, status, initial_password, changed=False)


def _register_access_token(body: str) -> None:
    """Register the access token of a token answer as a secret."""
    try:
        value = json.loads(body).get("access_token")
    except (ValueError, AttributeError):
        return
    if isinstance(value, str) and value:
        register_secret(value)
