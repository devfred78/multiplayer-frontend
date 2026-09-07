"""Tests of the localisation of the user interface texts."""

import json
import re
from pathlib import Path

import pytest

from multiplayer_frontend.constants import languages_directory
from multiplayer_frontend.exceptions import ConfigurationError
from multiplayer_frontend.i18n import LANGUAGES, Translator

# Pattern of the arguments substituted in a text.
PLACEHOLDER_PATTERN = re.compile(r"\{(\w+)\}")


def catalogue(language: str) -> dict[str, str]:
    """Reads a language catalogue shipped with the package.

    Args:
        language (str): The code of the language to read.

    Returns:
        dict[str, str]: The texts of the language, indexed by key.
    """
    path = languages_directory() / f"frontend_{language}.lng"
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_shipped_languages_have_a_catalogue() -> None:
    """English and French are both available on disk."""
    translator = Translator("en", languages_directory())

    assert translator.available_languages[0] == "en"
    assert set(translator.available_languages) >= {"en", "fr"}


def test_every_catalogue_holds_the_same_keys() -> None:
    """The French catalogue translates exactly the English keys."""
    english = catalogue("en")
    french = catalogue("fr")

    assert set(english) == set(french)


def test_every_translation_uses_the_same_arguments() -> None:
    """A translated text substitutes the same arguments as the English one."""
    english = catalogue("en")
    french = catalogue("fr")

    for key, text in english.items():
        assert set(PLACEHOLDER_PATTERN.findall(text)) == set(
            PLACEHOLDER_PATTERN.findall(french[key])
        ), key


def test_every_known_language_has_a_name_in_every_catalogue() -> None:
    """Each language is named in each catalogue, as the interface shows it."""
    for language in LANGUAGES:
        for code in ("en", "fr"):
            assert f"language.{language}" in catalogue(code)


def test_a_text_is_translated_in_the_selected_language() -> None:
    """The selected language decides which text is returned."""
    translator = Translator("fr", languages_directory())

    assert translator.translate("menu.home") == "Accueil"

    translator.language = "en"
    assert translator.translate("menu.home") == "Home"


def test_a_translator_is_callable() -> None:
    """A translator may be called instead of calling `translate`."""
    translator = Translator("en", languages_directory())

    assert translator("menu.home") == translator.translate("menu.home")


def test_arguments_are_substituted() -> None:
    """The arguments of a text are substituted in it."""
    translator = Translator("en", languages_directory())

    assert translator("group.games_count", count=7) == "Games: 7"


def test_a_missing_argument_returns_the_untouched_text() -> None:
    """A text whose arguments are missing is returned as it is."""
    translator = Translator("en", languages_directory())

    assert "{count}" in translator("group.games_count")


def test_an_unknown_key_returns_the_key() -> None:
    """An unknown key is returned as it is, to make the omission visible."""
    translator = Translator("en", languages_directory())

    assert translator("this.key.does.not.exist") == "this.key.does.not.exist"


def test_a_key_missing_from_a_language_falls_back_to_english(
    tmp_path: Path,
) -> None:
    """A key absent from a catalogue is read from the English one."""
    (tmp_path / "frontend_en.lng").write_text(
        json.dumps({"menu.home": "Home", "menu.only_english": "Only English"}),
        encoding="utf-8",
    )
    (tmp_path / "frontend_fr.lng").write_text(
        json.dumps({"menu.home": "Accueil"}), encoding="utf-8"
    )

    translator = Translator("fr", tmp_path)

    assert translator("menu.home") == "Accueil"
    assert translator("menu.only_english") == "Only English"


def test_an_unknown_language_falls_back_to_english(tmp_path: Path) -> None:
    """Selecting a language without catalogue keeps the English texts."""
    (tmp_path / "frontend_en.lng").write_text(
        json.dumps({"menu.home": "Home"}), encoding="utf-8"
    )

    translator = Translator("de", tmp_path)

    assert translator("menu.home") == "Home"


def test_an_empty_language_selects_english(tmp_path: Path) -> None:
    """An empty language code selects English."""
    (tmp_path / "frontend_en.lng").write_text(
        json.dumps({"menu.home": "Home"}), encoding="utf-8"
    )
    translator = Translator("en", tmp_path)

    translator.language = ""

    assert translator.language == "en"


def test_a_missing_english_catalogue_raises(tmp_path: Path) -> None:
    """The English catalogue is mandatory."""
    with pytest.raises(ConfigurationError) as raised:
        Translator("en", tmp_path)

    assert "frontend_en.lng" in str(raised.value)


def test_a_broken_english_catalogue_raises(tmp_path: Path) -> None:
    """A malformed English catalogue raises a configuration error."""
    (tmp_path / "frontend_en.lng").write_text("{ broken", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        Translator("en", tmp_path)


def test_an_english_catalogue_holding_an_array_raises(tmp_path: Path) -> None:
    """The English catalogue must hold a JSON object."""
    (tmp_path / "frontend_en.lng").write_text("[]", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        Translator("en", tmp_path)


def test_a_broken_secondary_catalogue_is_ignored(tmp_path: Path) -> None:
    """A malformed catalogue only loses its own texts."""
    (tmp_path / "frontend_en.lng").write_text(
        json.dumps({"menu.home": "Home"}), encoding="utf-8"
    )
    (tmp_path / "frontend_fr.lng").write_text("{ broken", encoding="utf-8")

    translator = Translator("fr", tmp_path)

    assert translator("menu.home") == "Home"


def test_a_language_is_named_in_the_language_of_the_interface() -> None:
    """A language name follows the language currently displayed."""
    translator = Translator("en", languages_directory())

    assert translator.language_name("en") == "English"
    assert translator.language_name("fr") == "French"

    translator.language = "fr"
    assert translator.language_name("en") == "Anglais"
    assert translator.language_name("fr") == "Français"


def test_an_unknown_language_is_named_by_its_code() -> None:
    """A language without name and without description keeps its code."""
    translator = Translator("en", languages_directory())

    assert translator.language_name("zz") == "zz"


def test_every_known_language_has_a_flag() -> None:
    """Each known language provides a flag as an image data URL."""
    for code in LANGUAGES:
        assert Translator.language_flag(code).startswith("data:image/svg+xml")


def test_an_unknown_language_has_no_flag() -> None:
    """A language outside the known ones provides no flag."""
    assert Translator.language_flag("zz") == ""
