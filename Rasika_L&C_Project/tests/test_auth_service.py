import unittest

from cargomatch.errors import AuthenticationError, DuplicateError, ValidationError
from cargomatch.models.user import ADMIN, PROVIDER, SHIPPER, AdminAccount, NewProvider, NewShipper
from cargomatch.services.auth_service import AuthService
from tests.fakes import FakeUserRepository


class AuthServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.users = FakeUserRepository()
        self.auth = AuthService(self.users)

    def test_registers_shipper_with_hashed_password(self) -> None:
        session = self.auth.register_shipper(
            NewShipper("Asha", "Asha Traders", "9111111111", "secret1")
        )

        stored = self.users.find_by_phone("9111111111")
        self.assertEqual(session.role, SHIPPER)
        self.assertNotEqual(stored.password_hash, "secret1")
        self.assertTrue(stored.password_salt)

    def test_registers_provider(self) -> None:
        session = self.auth.register_provider(
            NewProvider("Ravi", "Ravi Fleet", "9222222222", "secret1")
        )

        self.assertEqual(session.role, PROVIDER)
        self.assertEqual(session.phone, "9222222222")

    def test_rejects_duplicate_phone(self) -> None:
        self.auth.register_shipper(
            NewShipper("Asha", "Asha Traders", "9111111111", "secret1")
        )

        with self.assertRaises(DuplicateError):
            self.auth.register_provider(
                NewProvider("Ravi", "Ravi Fleet", "9111111111", "secret1")
            )

    def test_rejects_short_password(self) -> None:
        with self.assertRaises(ValidationError):
            self.auth.register_shipper(
                NewShipper("Asha", "Asha Traders", "9111111111", "123")
            )

    def test_login_succeeds_with_correct_password(self) -> None:
        self.auth.register_shipper(
            NewShipper("Asha", "Asha Traders", "9111111111", "secret1")
        )

        session = self.auth.login("9111111111", "secret1")

        self.assertEqual(session.name, "Asha")
        self.assertEqual(session.role, SHIPPER)

    def test_login_fails_with_wrong_password(self) -> None:
        self.auth.register_shipper(
            NewShipper("Asha", "Asha Traders", "9111111111", "secret1")
        )

        with self.assertRaises(AuthenticationError):
            self.auth.login("9111111111", "wrong-password")

    def test_seeds_one_admin(self) -> None:
        admin = AdminAccount("CargoMatch Admin", "9000000001", "admin123")

        self.auth.seed_admin(admin)
        self.auth.seed_admin(admin)

        stored = self.users.find_by_phone("9000000001")
        self.assertEqual(stored.role, ADMIN)
        self.assertEqual(len(self.users._users), 1)


if __name__ == "__main__":
    unittest.main()
