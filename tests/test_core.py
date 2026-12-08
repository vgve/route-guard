import unittest

from knowledge_platform.routing import decide
from knowledge_platform.security import (
    ExpiringStore,
    IdentityService,
    Principal,
    authorized,
    mask_pii,
    validate_query,
    visible,
)
from knowledge_platform.tickets import project_ticket, ticket_id


class SecurityTests(unittest.TestCase):
    def test_server_identity_and_bad_password(self):
        service = IdentityService({"operator": "operator-test-123", "engineer": "engineer-test-456"})
        with self.assertRaises(ValueError):
            service.login("operator", "engineer-test-456")
        token = service.login("operator", "operator-test-123")
        self.assertEqual(service.authenticate(token), Principal("operator", "operator"))
        service.logout(token)
        with self.assertRaises(ValueError):
            service.authenticate(token)

    def test_unknown_user_and_missing_token(self):
        service = IdentityService({"operator": "operator-test-123", "engineer": "engineer-test-456"})
        for username in ("admin", ""):
            with self.assertRaises(ValueError):
                service.login(username, "operator-test-123")
        with self.assertRaises(ValueError):
            service.authenticate("")

    def test_deny_by_default(self):
        self.assertFalse(authorized(Principal("u", "admin"), "ticket_status"))
        self.assertFalse(authorized(Principal("u", "operator"), "equipment_regulations"))
        self.assertTrue(authorized(Principal("u", "engineer"), "equipment_regulations"))
        self.assertFalse(authorized(Principal("u", "engineer"), "unknown"))

    def test_missing_and_malformed_acl(self):
        for acl in (None, [], "operator", {"operator": True}):
            self.assertFalse(visible(Principal("u", "operator"), acl))
        self.assertFalse(visible(Principal("u", "unknown"), ["unknown"]))

    def test_expiry_owner_replay_and_capacity(self):
        now = [0.0]
        store = ExpiringStore(ttl=5, capacity=1, clock=lambda: now[0])
        token = store.put("alice", ("query", ("ticket_status",)))
        with self.assertRaises(ValueError):
            store.put("bob", ("other", ()))
        with self.assertRaises(ValueError):
            store.get(token, "bob", consume=True)
        self.assertEqual(store.get(token, "alice", consume=True)[0], "query")
        with self.assertRaises(ValueError):
            store.get(token, "alice")
        token = store.put("alice", ("query", ()))
        now[0] = 5
        with self.assertRaises(ValueError):
            store.get(token, "alice")
        store.put("alice", ("new", ()))

    def test_input_limits(self):
        for text in ("", " " * 10, "x" * 501, "text\x00"):
            with self.assertRaises(ValueError):
                validate_query(text)

    def test_limited_pii_mask(self):
        text = mask_pii("a@example.org +7 (999) 123-45-67 Иван ТО-104")
        self.assertEqual(text, "[EMAIL] [PHONE] Иван ТО-104")


class RoutingPolicyTests(unittest.TestCase):
    """Synthetic scores exercise policy, not the pretrained model's quality."""

    def test_each_route(self):
        for expected in ("ticket_status", "instruction_search", "equipment_regulations"):
            scores = dict.fromkeys(("ticket_status", "instruction_search", "equipment_regulations"), .5)
            scores[expected] = .9
            self.assertEqual(decide(scores, .8, .03).route, expected)

    def test_ambiguity(self):
        decision = decide({"ticket_status": .9, "instruction_search": .89, "equipment_regulations": .5}, .8, .03)
        self.assertEqual(decision.outcome, "clarify")
        self.assertEqual(decision.candidates, ("ticket_status", "instruction_search"))

    def test_unsupported(self):
        decision = decide({"ticket_status": .4, "instruction_search": .3, "equipment_regulations": .2}, .8, .03)
        self.assertEqual(decision.outcome, "unsupported")

    def test_invalid_scores_and_thresholds(self):
        scores = {"ticket_status": float("nan"), "instruction_search": .3, "equipment_regulations": .2}
        with self.assertRaises(ValueError):
            decide(scores, .8, .03)
        with self.assertRaises(ValueError):
            decide(dict.fromkeys(scores, .5), .8, 0)


class TicketTests(unittest.TestCase):
    def test_identifier_is_not_query_language(self):
        self.assertEqual(ticket_id("ТО-104'; DROP TABLE tickets; --"), "ТО-104")
        self.assertIsNone(ticket_id("' OR 1=1 --"))
        self.assertIsNone(ticket_id("ТО-104 и ТО-105"))
        self.assertIsNone(ticket_id("ТО-1049999"))

    def test_private_and_missing_indistinguishable(self):
        principal = Principal("operator", "operator")
        self.assertEqual(
            project_ticket({"allowed_roles": ["engineer"], "private": "secret"}, principal),
            project_ticket(None, principal),
        )

    def test_output_allowlist(self):
        result = project_ticket({
            "id": "ТО-104", "status": "open", "equipment_id": "X",
            "allowed_roles": ["operator"], "private_notes": "secret",
        }, Principal("operator", "operator"))
        self.assertNotIn("secret", str(result))
        self.assertNotIn("allowed_roles", str(result))
        self.assertEqual(result["items"][0]["source"]["system"], "postgresql")


if __name__ == "__main__":
    unittest.main()
