"""Localisation of the user interface texts.

Every text displayed by the user interface is stored in a JSON catalogue named
`frontend_<language>.lng`, one per available language. English is the default
language and acts as the fallback: a key missing from another catalogue is
looked up in the English one.

The module also exposes the description of each language, namely its native
name and a small flag rendered as an inline SVG image, used by the language
drop-down lists of the interface.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import DEFAULT_LANGUAGE
from .constants import languages_directory
from .exceptions import ConfigurationError

logger = logging.getLogger(__name__)

# Template of the name of a language catalogue.
CATALOGUE_TEMPLATE = "frontend_{language}.lng"


def _svg_data_url(svg: str) -> str:
    """Converts an inline SVG document into an image data URL.

    Args:
        svg (str): The SVG document.

    Returns:
        str: A data URL usable as the source of an image element.
    """
    return "data:image/svg+xml;utf8," + quote(svg)


# Flag of the United Kingdom (Union Jack), used for the English language. It
# is drawn with its official 1:2 proportions, then stretched to the 60 x 36
# frame shared by every flag. The red saltire is clipped so that it is offset
# counterclockwise, as on the official flag.
_ENGLISH_FLAG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 36">'
    '<svg width="60" height="36" viewBox="0 0 60 30" preserveAspectRatio="none">'
    '<clipPath id="t">'
    '<path d="M30,15 h30 v15 z v15 h-30 z h-30 v-15 z v-15 h30 z"/>'
    "</clipPath>"
    '<rect width="60" height="30" fill="#012169"/>'
    '<path d="M0,0 L60,30 M60,0 L0,30" stroke="#ffffff" stroke-width="6"/>'
    '<path d="M0,0 L60,30 M60,0 L0,30" clip-path="url(#t)" stroke="#c8102e"'
    ' stroke-width="4"/>'
    '<path d="M30,0 v30 M0,15 h60" stroke="#ffffff" stroke-width="10"/>'
    '<path d="M30,0 v30 M0,15 h60" stroke="#c8102e" stroke-width="6"/>'
    "</svg>"
    '<rect width="60" height="36" fill="none" stroke="#c8c8c8"/>'
    "</svg>"
)

# Flag of France, used for the French language.
_FRENCH_FLAG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 36">'
    '<rect width="20" height="36" fill="#002395"/>'
    '<rect x="20" width="20" height="36" fill="#ffffff"/>'
    '<rect x="40" width="20" height="36" fill="#ed2939"/>'
    '<rect width="60" height="36" fill="none" stroke="#c8c8c8"/>'
    "</svg>"
)


@dataclass(frozen=True)
class Language:
    """Description of a language offered by the user interface.

    Attributes:
        code (str): The code of the language, as used in the name of its
            catalogue.
        native_name (str): The name of the language written in that language.
        flag (str): A data URL holding the flag of the language.
    """

    code: str
    native_name: str
    flag: str


# Languages known by the frontend, indexed by language code.
LANGUAGES: dict[str, Language] = {
    "en": Language(code="en", native_name="English", flag=_svg_data_url(_ENGLISH_FLAG)),
    "fr": Language(code="fr", native_name="Français", flag=_svg_data_url(_FRENCH_FLAG)),
}


class Translator:
    """Provides the user interface texts in the selected language.

    Attributes:
        directory (Path): The directory holding the language catalogues.
    """

    def __init__(
        self,
        language: str = DEFAULT_LANGUAGE,
        directory: Path | None = None,
    ):
        """Initializes the translator and loads the required catalogues.

        Args:
            language (str): The language to select. Defaults to `"en"`.
            directory (Path | None): The directory holding the catalogues.
                When `None`, the directory of the package is used. Defaults to
                `None`.

        Raises:
            ConfigurationError: If the English catalogue cannot be loaded.
        """
        self.directory: Path = (
            directory if directory is not None else languages_directory()
        )
        self.__catalogues: dict[str, dict[str, str]] = {}
        self.__language: str = DEFAULT_LANGUAGE
        self._catalogue(DEFAULT_LANGUAGE)
        self.language = language

    # ------------------------------------------------------------------ #
    # Catalogue management
    # ------------------------------------------------------------------ #
    def _catalogue_path(self, language: str) -> Path:
        """Returns the path of the catalogue of a language.

        Args:
            language (str): The language code.

        Returns:
            Path: The path of the `frontend_<language>.lng` file.
        """
        return self.directory / CATALOGUE_TEMPLATE.format(language=language)

    def _catalogue(self, language: str) -> dict[str, str]:
        """Returns the catalogue of a language, loading it when needed.

        Args:
            language (str): The language code.

        Returns:
            dict[str, str]: The texts of the language, indexed by key. An
            empty catalogue is returned when the file is missing or invalid,
            except for English which is mandatory.

        Raises:
            ConfigurationError: If the English catalogue cannot be loaded.
        """
        if language in self.__catalogues:
            return self.__catalogues[language]

        path = self._catalogue_path(language)
        catalogue: dict[str, str] = {}
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            if language == DEFAULT_LANGUAGE:
                logger.exception("Cannot read the default language catalogue.")
                raise ConfigurationError(
                    f"Cannot read the language catalogue '{path}': {exc}"
                ) from exc
            logger.warning("Cannot read the language catalogue '%s': %s", path, exc)
        except json.JSONDecodeError as exc:
            if language == DEFAULT_LANGUAGE:
                logger.exception("Cannot parse the default language catalogue.")
                raise ConfigurationError(
                    f"The language catalogue '{path}' is not valid JSON: {exc}"
                ) from exc
            logger.warning("Cannot parse the language catalogue '%s': %s", path, exc)
        else:
            if isinstance(content, dict):
                catalogue = {
                    key: value
                    for key, value in content.items()
                    if isinstance(key, str) and isinstance(value, str)
                }
            elif language == DEFAULT_LANGUAGE:
                raise ConfigurationError(
                    f"The language catalogue '{path}' must contain a JSON object, "
                    f"got {type(content).__name__}."
                )
            else:
                logger.warning(
                    "The language catalogue '%s' does not contain a JSON object.", path
                )

        self.__catalogues[language] = catalogue
        return catalogue

    @property
    def available_languages(self) -> tuple[str, ...]:
        """The codes of the languages having a catalogue on disk.

        Returns:
            tuple[str, ...]: The available language codes, sorted with the
            default language first.
        """
        codes: list[str] = []
        for path in sorted(self.directory.glob("frontend_*.lng")):
            code = path.stem.removeprefix("frontend_")
            if code:
                codes.append(code)
        if DEFAULT_LANGUAGE in codes:
            codes.remove(DEFAULT_LANGUAGE)
            codes.insert(0, DEFAULT_LANGUAGE)
        return tuple(codes)

    # ------------------------------------------------------------------ #
    # Translation
    # ------------------------------------------------------------------ #
    @property
    def language(self) -> str:
        """The language currently used to translate the texts.

        Returns:
            str: The selected language code.
        """
        return self.__language

    @language.setter
    def language(self, code: str) -> None:
        """Selects the language used to translate the texts.

        An unknown language falls back to English instead of raising, so that
        an obsolete configuration file cannot prevent the interface from
        starting.

        Args:
            code (str): The language code to select.
        """
        if not code:
            self.__language = DEFAULT_LANGUAGE
            return
        self._catalogue(code)
        self.__language = code

    def translate(self, key: str, **arguments: Any) -> str:
        """Returns the text associated with a key in the selected language.

        Args:
            key (str): The key of the text to return.
            **arguments: The values to substitute in the text, using the
                `str.format` syntax.

        Returns:
            str: The translated text. When the key is unknown in the selected
            language, the English text is returned; when it is unknown in
            English too, the key itself is returned.
        """
        text = self._catalogue(self.__language).get(key)
        if text is None:
            text = self._catalogue(DEFAULT_LANGUAGE).get(key)
        if text is None:
            logger.warning("Missing translation for the key '%s'.", key)
            return key
        if not arguments:
            return text
        try:
            return text.format(**arguments)
        except (KeyError, IndexError, ValueError):
            logger.warning(
                "Cannot format the translation of the key '%s' with %r.", key, arguments
            )
            return text

    def __call__(self, key: str, **arguments: Any) -> str:
        """Shorthand for `translate`.

        Args:
            key (str): The key of the text to return.
            **arguments: The values to substitute in the text.

        Returns:
            str: The translated text.
        """
        return self.translate(key, **arguments)

    def language_name(self, code: str) -> str:
        """Returns the name of a language, written in the selected language.

        For example, English is named `"English"` when the interface is in
        English, and `"Anglais"` when it is in French.

        Args:
            code (str): The code of the language to name.

        Returns:
            str: The name of the language. When the language is unknown, its
            native name is returned when available, otherwise its code.
        """
        key = f"language.{code}"
        name = self._catalogue(self.__language).get(key) or self._catalogue(
            DEFAULT_LANGUAGE
        ).get(key)
        if name:
            return name
        known = LANGUAGES.get(code)
        return known.native_name if known is not None else code

    @staticmethod
    def language_flag(code: str) -> str:
        """Returns the flag of a language as an image data URL.

        Args:
            code (str): The code of the language.

        Returns:
            str: A data URL holding the flag, or an empty string when the
            language has no known flag.
        """
        known = LANGUAGES.get(code)
        return known.flag if known is not None else ""
