from __future__ import annotations

from urllib.parse import quote, urlencode

from utils.http import HttpError, HttpResult, request

REGISTRY_API = "/rest/v1/registry-center"


class RegistryError(RuntimeError):
    """The Registry Center call could not be completed."""


class RegistryClient:
    """Client for the token-protected Registry Center agent-card API."""

    def __init__(self, base_url: str, token: str | None = None, *, verify_tls: bool = False):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.verify_tls = verify_tls

    def request(self, method: str, path: str, *, json_body=None, timeout: float = 60.0) -> HttpResult:
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            return request(method, self.base_url + path, json_body=json_body, headers=headers,
                           timeout=timeout, verify_tls=self.verify_tls)
        except HttpError as exc:
            raise RegistryError(str(exc)) from exc

    # ---- agent cards -----------------------------------------------------

    def register_cards(self, cards: list[dict]) -> HttpResult:
        """Register (or update) AgentCards: 200/201 means the store accepted them."""
        return self.request("POST", f"{REGISTRY_API}/agent-cards", json_body={"agentCards": cards})

    def list_cards(self, *, name: str | None = None, organization: str | None = None) -> HttpResult:
        query = {}
        if name is not None:
            query["name"] = name
        if organization is not None:
            query["organization"] = organization
        path = f"{REGISTRY_API}/agent-cards"
        if query:
            path += "?" + urlencode(query)
        return self.request("GET", path)

    def get_card(self, organization: str, name: str) -> HttpResult:
        """Detail route: answers 200 with an empty agentCards list for a missing card."""
        return self.request("GET", f"{REGISTRY_API}/agent-cards/{quote(organization, safe='')}/{quote(name, safe='')}")

    def delete_card(self, organization: str, name: str) -> HttpResult:
        return self.request("DELETE", f"{REGISTRY_API}/agent-cards/{quote(organization, safe='')}/{quote(name, safe='')}")

    # ---- helpers ----------------------------------------------------------

    def cards(self, **filters) -> list[dict]:
        res = self.list_cards(**filters)
        if res.status != 200:
            raise RegistryError(f"agent-card listing failed: HTTP {res.status} {res.body[:200]}")
        payload = res.json or {}
        cards = payload.get("agentCards")
        if not isinstance(cards, list):
            raise RegistryError(f"agent-card listing returned no agentCards list: {res.body[:200]}")
        return cards

    def card(self, name: str) -> dict:
        """The one published card with this name (fails when absent or ambiguous)."""
        matches = [c for c in self.cards(name=name) if c.get("name") == name]
        if len(matches) != 1:
            raise RegistryError(f"expected exactly one card named {name!r}, found {len(matches)}")
        return matches[0]

    @staticmethod
    def card_identity(card: dict) -> tuple[str, str]:
        organization = (card.get("provider") or {}).get("organization")
        name = card.get("name")
        if not organization or not name:
            raise RegistryError(f"stored card without organization/name: {card!r:.200}")
        return organization, name

    @staticmethod
    def card_url(card: dict) -> str:
        """First declared interface URL of a card (the A2A endpoint)."""
        interfaces = card.get("supportedInterfaces") or []
        for iface in interfaces:
            if iface.get("url"):
                return iface["url"]
        return card.get("url") or ""

    @staticmethod
    def card_skills(card: dict) -> set[str]:
        return {s.get("id") for s in (card.get("skills") or [])}

    @staticmethod
    def card_extensions(card: dict) -> set[str]:
        return {e.get("uri") for e in ((card.get("capabilities") or {}).get("extensions") or [])}

    def assert_card_gone(self, organization: str, name: str) -> None:
        res = self.get_card(organization, name)
        assert res.status == 200, f"detail GET for {organization}/{name}: HTTP {res.status}"
        assert (res.json or {}).get("agentCards") == [], f"card {organization}/{name} still registered"
