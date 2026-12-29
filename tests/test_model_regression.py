"""Regresiones de estado compartido sin procesos ni ajustes reales."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from visualminipro.minipro.processors.utils import KeyValuePair
from visualminipro.ui import model, settings_page, window, mame_view
from visualminipro.utils.settings import Settings
from gi.repository import Adw, Gdk, Gtk


class ModelTests(TestCase):
    def setUp(self):
        self.data = model.MiniproModel()

    @patch.object(model, "settings")
    @patch.object(model, "find_database")
    def test_analysis_is_reset_when_buffer_changes(self, find, settings):
        data = self.data
        self.assertEqual(data.analyze_buffer_blocking(), (None, None, None))
        data.set_buffer(b"abc", "original")
        find.return_value = None
        for settings.mame_database_path in ("", "missing.db"):
            sha, matches, error = data.analyze_buffer_blocking()
            self.assertEqual(sha, "A9993E364706816ABA3E25717850C26C9CD0D89D")
            self.assertIsNone(matches)
            self.assertIsInstance(error, model.MameDatabaseError)
        find.return_value = Path("fake.db")
        with patch.object(model, "find_by_sha1", return_value=[]) as lookup:
            data.apply_analysis(*data.analyze_buffer_blocking())
            lookup.assert_called_once_with(find.return_value, sha)
            self.assertTrue(data.mame_searched)
            self.assertEqual(data.mame_matches, [])
            lookup.side_effect = model.MameDatabaseError("invalid")
            data.apply_analysis(*data.analyze_buffer_blocking())
            self.assertIs(data.mame_error, lookup.side_effect)
        data.set_buffer(None)
        self.assertFalse(data.mame_searched)
        self.assertIsNone(data.mame_error)
        self.assertIsNone(data.buffer_sha1)

    @patch.object(model, "MiniproAPI")
    @patch.object(model, "logicic_path", return_value=Path("logic.xml"))
    @patch.object(model, "resolve_infoic_path")
    def test_detect_disconnect_and_database_failure(self, info, logic, api):
        data = self.data
        self.assertIsNone(data.load_supported_devices())
        info.return_value = None
        data.apply_refresh(*data.refresh_blocking())
        self.assertIsInstance(data.devices_error, FileNotFoundError)
        info.return_value = Path("info.xml")
        api.get_supported_devices.side_effect = OSError("database unavailable")
        data.apply_refresh(*data.refresh_blocking())
        self.assertIs(data.devices_error, api.get_supported_devices.side_effect)
        api.get_supported_devices.side_effect = None
        data.apply_refresh(*data.refresh_blocking())
        self.assertIsNone(data.devices_error)
        self.assertIs(data.supported_devices, api.get_supported_devices.return_value)
        api.get_programmer_info.side_effect = OSError("offline")
        data.apply_refresh(*data.refresh_blocking())
        self.assertIsNone(data.supported_devices)
        self.assertIsNone(data.programmer_info)


def descendants(widget):
    child = widget.get_first_child()
    while child:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


@skipUnless(Gdk.Display.get_default(), "GTK requiere una pantalla")
class SharedPageTests(TestCase):
    def setUp(self):
        Adw.init()
        self.data = model.MiniproModel()
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": temporary.name}):
            self.prefs = Settings()
        for module in (model, settings_page, mame_view):
            replacement = patch.object(module, "settings", self.prefs)
            replacement.start()
            self.addCleanup(replacement.stop)

    @patch.object(mame_view, "find_database", return_value=None)
    def test_mame_transitions(self, find):
        view = mame_view.MameResultsView()
        find.return_value = Path("test.db")
        with patch.object(mame_view, "database_summary", return_value="10 ROMs") as summary:
            view.show_idle()
            self.assertIn("10 ROMs", view._detail.get_text())
            summary.side_effect = OSError()
            view.show_idle()
            self.assertIn("test.db", view._detail.get_text())
        view.show_searching()
        self.assertFalse(view._detail.get_visible())
        view.show_matches([model.MameMatch("x.bin", "test", "Arcade", "A", year, 1)
                           for year in (1982, 0)])
        cards = view._results_box
        self.assertIn("1982", cards.get_first_child().get_first_child().get_text())
        self.assertNotIn("(0)", cards.get_last_child().get_first_child().get_text())
        view.show_matches([])
        self.assertIsNone(cards.get_first_child())
        view.show_error(OSError("offline"))
        self.assertEqual(view._detail.get_text(), "offline")

    @patch.object(settings_page, "find_database", return_value=None)
    @patch.object(settings_page, "incompatible_candidates", return_value=())
    @patch.object(settings_page, "find_minipro", return_value=None)
    @patch.object(settings_page, "reset_minipro_cache")
    def test_settings_paths_and_favorites(self, reset, executable, rejected, database):
        page = settings_page.SettingsPage(self.data, None)
        previous = page._locations_group
        chips = ["AT28", "W25"]
        self.assertEqual(self.data.filter_favorite_chips(chips), chips)
        entry = next(w for w in descendants(page) if isinstance(w, Adw.EntryRow))
        for text in (" ", " at ", "at"):
            entry.set_text(text)
            entry.emit("entry-activated")
        self.assertEqual(self.prefs.favorite_chips, ["at"])
        self.assertEqual(self.data.filter_favorite_chips(chips), ["AT28"])
        self.assertEqual(self.data.filter_favorite_chips(["W25"]), ["W25"])
        remove = next(w for w in descendants(page._favorite_rows[0])
                      if isinstance(w, Gtk.Button) and w.get_icon_name() == "user-trash-symbolic")
        remove.emit("clicked")
        self.assertEqual(self.prefs.favorite_chips, [])
        with patch.object(Gtk, "FileDialog") as chooser:
            dialog = chooser.return_value
            for choose, path in [(page._on_choose_minipro, "/binary"),
                                 (page._on_choose_mame_database, "/roms.db")]:
                choose(None)
                callback = dialog.open.call_args.args[-1]
                dialog.open_finish.side_effect = settings_page.GLib.Error("cancel")
                callback(dialog, None)
                dialog.open_finish.side_effect = None
                dialog.open_finish.return_value.get_path.return_value = path
                callback(dialog, None)
        self.assertIsNone(previous.get_parent())
        self.assertIsNotNone(page._locations_group.get_parent())
        self.assertEqual(self.prefs.minipro_path, "/binary")
        self.assertEqual(self.prefs.mame_database_path, "/roms.db")
        executable.return_value = "/binary"
        rejected.return_value = ("other",)
        page._update_minipro_rows()
        self.assertTrue(page._minipro_warning_row.get_visible())
        self.assertIn("/binary", page._minipro_row.get_subtitle())
        with patch.object(settings_page, "database_summary", return_value="12 ROMs") as summary:
            page._update_mame_row(Path("/roms.db"))
            self.assertIn("12 ROMs", page._mame_row.get_subtitle())
            summary.side_effect = OSError()
            page._update_mame_row(Path("/roms.db"))
            self.assertEqual(page._mame_row.get_subtitle(), "/roms.db")
        page._on_reset_minipro(None)
        page._on_reset_mame_database(None)
        self.assertEqual(reset.call_count, 2)
        self.assertEqual((self.prefs.minipro_path, self.prefs.mame_database_path), ("", ""))
        with patch("visualminipro.utils.settings.apply_libusb_debug_logging"):
            for switch in descendants(page):
                if isinstance(switch, Adw.SwitchRow):
                    switch.set_active(True)
        self.assertTrue(self.prefs.libusb_debug_logging)
        self.assertTrue(self.prefs.use_legacy_infoic)

    @patch.object(window, "reset_minipro_cache")
    @patch.object(window, "error_dialog")
    @patch.object(window, "find_minipro", return_value=None)
    @patch.object(window, "incompatible_candidates", return_value=())
    def test_refresh_status_and_about(self, rejected, executable, error, reset):
        host = Mock()
        host._status_label = Gtk.Label()
        host._load_about_info = lambda: window.MainWindow._load_about_info(host)
        host._pages = {"about": window.AboutPage(self.data, None)}
        window.MainWindow.refresh(host)
        rejected.return_value = ("bad-cli",)
        window.MainWindow.refresh(host)
        self.assertIn("bad-cli", error.call_args.args[2])
        executable.return_value = "fake"
        host._model = self.data

        def dispatch(work, done, failed):
            try:
                value = work()
            except Exception as exc:
                return failed(exc)
            done(value)

        info = Mock()
        info.model.value = "T48"
        details = Mock(details=[KeyValuePair("Version", "1.2.3")])
        with patch.object(window, "run_async", dispatch), \
                patch.object(window.MiniproAPI, "get_visual_minipro_info", return_value=details), \
                patch.object(self.data, "refresh_blocking") as load:
            for outcome, status in [((None, None), "No programmer"), ((info, None), "0"),
                                    ((info, Mock(eeprom_ics=["A", "B"])), "2")]:
                load.return_value = outcome
                window.MainWindow.refresh(host)
                self.assertIn(status, host._status_label.get_text())
            self.assertIs(self.data.visual_minipro_info, details)
            self.data.devices_error = OSError()
            window.MainWindow.refresh(host)
            self.assertIn("unavailable", host._status_label.get_text())
            load.side_effect = OSError("USB")
            window.MainWindow.refresh(host)
            self.assertIn("USB", error.call_args.args[2])
