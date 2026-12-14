"""Slaptažodžių maišos, žetonų ir rolių taisyklės."""

import unittest
from datetime import datetime, timedelta, timezone

from gym_sync.auth import (AuthenticationError, PermissionDeniedError, Principal, Role, TokenService, User,
                           authenticate, hash_password, verify_password)

SECRET = "bandymo-raktas-bent-32-simboliu-ilgio"
PRINCIPAL = Principal("gym-vadovas", "gym-plius", Role.MANAGER)


class PasswordTest(unittest.TestCase):
    def test_hash_is_salted_and_verifies_only_correct_password(self):
        first, second = hash_password("slaptas"), hash_password("slaptas")

        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("slaptas", first))
        self.assertFalse(verify_password("kitas", first))

    def test_authenticate_rejects_unknown_user_and_wrong_password(self):
        user = User("gym-vadovas", hash_password("slaptas"), "gym-plius", Role.MANAGER)

        self.assertEqual(authenticate(user, "slaptas"), PRINCIPAL)
        for candidate, password in ((user, "blogas"), (None, "slaptas")):
            with self.subTest(password=password), self.assertRaises(AuthenticationError):
                authenticate(candidate, password)


class TokenTest(unittest.TestCase):
    def setUp(self):
        self.tokens = TokenService(SECRET, ttl_minutes=60)

    def test_token_carries_user_tenant_and_role(self):
        self.assertEqual(self.tokens.verify(self.tokens.issue(PRINCIPAL)), PRINCIPAL)

    def test_other_process_with_same_secret_accepts_token(self):
        token = self.tokens.issue(PRINCIPAL)

        self.assertEqual(TokenService(SECRET).verify(token), PRINCIPAL)

    def test_token_signed_with_other_secret_is_rejected(self):
        with self.assertRaises(AuthenticationError):
            TokenService("kitas-raktas-" + "x" * 32).verify(self.tokens.issue(PRINCIPAL))

    def test_expired_token_is_rejected(self):
        old = self.tokens.issue(PRINCIPAL, now=datetime.now(timezone.utc) - timedelta(hours=2))

        with self.assertRaises(AuthenticationError):
            self.tokens.verify(old)


    def test_short_secret_is_not_accepted(self):
        with self.assertRaises(ValueError):
            TokenService("trumpas")


class RoleTest(unittest.TestCase):
    def test_analyst_cannot_do_manager_action(self):
        with self.assertRaises(PermissionDeniedError):
            Principal("gym-analitikas", "gym-plius", Role.ANALYST).require(Role.MANAGER)

    def test_manager_can_do_manager_action(self):
        PRINCIPAL.require(Role.MANAGER)


if __name__ == "__main__":
    unittest.main()
