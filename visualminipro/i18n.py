"""Traducciones GNU gettext privadas de la interfaz, sin alterar el entorno de minipro."""

import gettext
import logging
import os
import re
from pathlib import Path
from struct import error as StructError

LANGUAGES = ("auto", "en", "es")
LOCALE_DIR = Path(__file__).parent / "locale"
_catalog = gettext.NullTranslations()


def system_language() -> str:
    """Resuelve las preferencias por orden, sin exigir locales instalados."""
    for key in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(key):
            for locale in value.split(":"):
                code = re.split(r"[-_.@]", locale, maxsplit=1)[0].lower()
                if code in ("en", "es", "c", "posix"):
                    return "es" if code == "es" else "en"
            break
    return "en"


def configure(language: str) -> None:
    """Carga el catálogo al arrancar. Conserva el inglés si falta o está dañado."""
    global _catalog
    _catalog = gettext.NullTranslations()
    if language == "auto":
        language = system_language()
    if language == "es":
        try:
            with (LOCALE_DIR / "es/LC_MESSAGES/visual-minipro.mo").open("rb") as stream:
                _catalog = gettext.GNUTranslations(stream)
        except (OSError, StructError, ValueError, LookupError) as exc:
            logging.getLogger(__name__).warning("Cannot load Spanish catalog: %s", exc)


def _(message: str) -> str:
    return _catalog.gettext(message)
