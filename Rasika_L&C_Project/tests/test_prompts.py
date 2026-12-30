import unittest
from unittest.mock import patch

from cargomatch.console.prompts import ask_form, ask_parsed, ask_password, choose_form
from cargomatch.errors import FormCancelled, ValidationError
from cargomatch.services.validation import require_password, require_phone


class PromptTest(unittest.TestCase):
    def test_back_leaves_a_form_field(self) -> None:
        with patch("builtins.input", return_value="back"):
            with self.assertRaises(FormCancelled):
                ask_form("Goods")

    def test_badly_typed_phone_asks_again(self) -> None:
        answers = iter(["123", "9111111111"])

        with patch("builtins.input", side_effect=lambda _: next(answers)):
            phone = ask_parsed("Phone", require_phone)

        self.assertEqual(phone, "9111111111")

    def test_password_uses_hidden_input(self) -> None:
        with patch("cargomatch.console.prompts.getpass", return_value="secret1") as hidden:
            password = ask_password()

        hidden.assert_called_once()
        self.assertEqual(password, "secret1")

    def test_back_leaves_a_form_choice(self) -> None:
        with patch("builtins.input", return_value="back"):
            with self.assertRaises(FormCancelled):
                choose_form("Handling type", ("general", "fragile"))

    def test_invalid_choice_asks_again(self) -> None:
        answers = iter(["9", "1"])

        with patch("builtins.input", side_effect=lambda _: next(answers)):
            choice = choose_form("Handling type", ("general", "fragile"))

        self.assertEqual(choice, "general")


class PasswordValidationTest(unittest.TestCase):
    def test_short_password_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            require_password("123")


if __name__ == "__main__":
    unittest.main()
