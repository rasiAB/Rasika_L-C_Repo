from collections.abc import Callable
from getpass import getpass

from cargomatch.errors import FormCancelled, ValidationError


def ask(label: str) -> str:
    try:
        return input(f"{label}: ").strip()
    except EOFError as error:
        raise ValidationError("Input ended") from error


def ask_form(label: str) -> str:
    value = ask(label)
    if _is_back(value):
        raise FormCancelled()
    return value


def ask_password(label: str = "Password") -> str:
    try:
        value = getpass(f"{label}: ").strip()
    except EOFError as error:
        raise ValidationError("Input ended") from error
    if _is_back(value):
        raise FormCancelled()
    return value


def ask_parsed(label: str, parser: Callable[[str], object]) -> object:
    return _ask_parsed(label, parser, ask_form)


def ask_parsed_password(label: str, parser: Callable[[str], object]) -> object:
    return _ask_parsed(label, parser, ask_password)


def choose(title: str, options: tuple[str, ...]) -> str:
    return _choose(title, options, ask)


def choose_form(title: str, options: tuple[str, ...]) -> str:
    return _choose(title, options, ask_form)


def _ask_parsed(
    label: str,
    parser: Callable[[str], object],
    reader: Callable[[str], str],
) -> object:
    while True:
        try:
            return parser(reader(label))
        except ValidationError as error:
            print(error)


def _choose(title: str, options: tuple[str, ...], reader: Callable[[str], str]) -> str:
    print(title)
    for index, option in enumerate(options, start=1):
        print(f"  {index}. {option}")
    while True:
        raw = reader("Choice")
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(options):
                return options[index - 1]
        print("Enter a number from the list")


def _is_back(value: str) -> bool:
    return value.casefold() == "back"
