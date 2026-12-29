"""Pruebas de idioma, persistencia y sincronización del catálogo GNU."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from visualminipro import i18n
from visualminipro.utils.settings import Settings


class LanguageTests(unittest.TestCase):
    def tearDown(self):
        i18n.configure("en")

    def test_system_preferences(self):
        for env, expected in [
            ({}, "Settings"),
            ({"LANG": "es_MX.UTF-8"}, "Ajustes"),
            ({"LANG": "es", "LC_MESSAGES": "fr"}, "Settings"),
            ({"LC_ALL": "C.UTF-8", "LC_MESSAGES": "es"}, "Settings"),
            ({"LANGUAGE": "fr:es-AR:en", "LC_ALL": "en"}, "Ajustes"),
            ({"LANGUAGE": "en:es"}, "Settings"),
            ({"LANG": "../../es"}, "Settings"),
        ]:
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                i18n.configure("auto")
                self.assertEqual(i18n._("Settings"), expected)

    def test_override_and_unknown_message(self):
        with patch.dict(os.environ, {"LANGUAGE": "es"}):
            i18n.configure("en")
            self.assertEqual(i18n._("Settings"), "Settings")
        with patch.dict(os.environ, {"LANGUAGE": "en"}):
            i18n.configure("es")
            self.assertEqual(i18n._("Settings"), "Ajustes")
            self.assertEqual(i18n._("untranslated"), "untranslated")

    def test_missing_and_corrupt_catalog(self):
        with TemporaryDirectory() as tmp, patch.object(i18n, "LOCALE_DIR", Path(tmp)):
            catalog = Path(tmp, "es/LC_MESSAGES/visual-minipro.mo")
            catalog.parent.mkdir(parents=True)
            for data in (None, b"bad"):
                if data:
                    catalog.write_bytes(data)
                with self.assertLogs(i18n.__name__, level="WARNING"):
                    i18n.configure("es")
                self.assertEqual(i18n._("Settings"), "Settings")

    def test_persistence(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            prefs = Settings()
            self.assertEqual(prefs.language, "auto")
            prefs.minipro_path = "/opt/minipro"
            for code in ("es", "en", "auto"):
                prefs.language = code
                self.assertEqual(Settings().language, code)
                self.assertEqual(Settings().minipro_path, "/opt/minipro")
            with self.assertRaises(ValueError):
                prefs.language = "../es"
            prefs._path.write_text('{"language": []}')
            self.assertEqual(Settings().language, "auto")

    def test_catalog_matches_sources(self):
        root = Path(__file__).resolve().parents[1]
        po = root / "po/es.po"
        with TemporaryDirectory() as tmp:
            template = Path(tmp, "messages.pot")
            sources = sorted((root / "visualminipro").rglob("*.py"))
            subprocess.run(["xgettext", "--from-code=UTF-8", "-k_", "-o", template, *sources],
                           check=True)
            subprocess.run(["msgcmp", po, template], check=True)
            compiled = subprocess.check_output(["msgfmt", "--check", "-o", "-", po])
            self.assertEqual(compiled, (i18n.LOCALE_DIR / "es/LC_MESSAGES/visual-minipro.mo").read_bytes())

    def test_minipro_protocol_stays_in_english(self):
        from visualminipro.minipro.errors import DeviceNotFound
        from visualminipro.minipro.processors.simple import ProgressUpdateProcessor

        i18n.configure("es")
        self.assertEqual("No se encontró el chip: AT28C64", str(DeviceNotFound("AT28C64")))
        update = ProgressUpdateProcessor.run(b"Reading Code...  42%")
        self.assertEqual((update.operation, update.percentage), ("Reading Code", 42))

    def test_gtk_selector(self):
        from visualminipro.ui import settings_page as ui

        from gi.repository import Gdk
        if Gdk.Display.get_default() is None:
            self.skipTest("GTK requiere una pantalla")
        ui.Adw.init()
        i18n.configure("es")
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}), \
                patch.object(ui, "settings", Settings()), patch.object(ui, "incompatible_candidates", return_value=()), \
                patch.object(ui, "find_minipro", return_value=None):
            page = ui.SettingsPage(ui.MiniproModel(), None)

            def descendants(widget):
                yield widget
                child = widget.get_first_child()
                while child:
                    yield from descendants(child)
                    child = child.get_next_sibling()

            row = next(w for w in descendants(page) if isinstance(w, ui.Adw.ComboRow))
            self.assertEqual(row.get_title(), "Idioma")
            for index, code in [(2, "es"), (1, "en"), (0, "auto")]:
                row.set_selected(index)
                self.assertEqual(Settings().language, code)
