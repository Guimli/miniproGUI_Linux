"""Integración GTK del comparador, sin programador ni archivos del usuario."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from visualminipro import i18n
from visualminipro.acquisition import Acquisition
from visualminipro.minipro import DeviceDetails, MiniproAPI
from visualminipro.minipro.processors.utils import KeyValuePair
from visualminipro.ui import comparator as ui
from visualminipro.ui.model import MiniproModel
from gi.repository import Adw, Gdk
from tests.test_acquisition import FAKE


@skipUnless(Gdk.Display.get_default(), "GTK requiere una pantalla")
class ComparatorPageTests(TestCase):
    def setUp(self):
        Adw.init()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.left = self.root / "a é.bin"
        self.right = self.root / "b.bin"
        self.left.write_bytes(bytes(1024))
        self.right.write_bytes(b"XYY" + bytes(1020))
        self.model = MiniproModel()
        self.model.set_buffer(b"original")
        self.page = ui.ComparatorPage(self.model, Mock())
        self.addCleanup(self.page.request_stop)

    def wait(self):
        deadline = monotonic() + 5
        while self.page.cancel is not None:
            self.assertLess(monotonic(), deadline)
            ui.GLib.MainContext.default().iteration(False)
            sleep(.001)

    def select(self, action, path, callback):
        with patch.object(ui.Gtk, "FileDialog") as chooser:
            dialog = chooser.return_value
            getattr(dialog, action + "_finish").return_value.get_path.return_value = path
            callback()
            getattr(dialog, action).call_args.args[-1](dialog, None)

    def open_files(self):
        self.select("open", str(self.left), lambda: self.page.files.get_first_child().emit("clicked"))
        self.page._select(1, self.right)
        self.page.compare_button.emit("clicked")
        self.wait()

    def test_navigation_and_export(self):
        page = self.page
        self.open_files()
        self.assertEqual(page.diff.count, 4)
        self.assertEqual(page.selected, 0)
        self.assertIn("<u>58</u>", page.columns[2].get_label())
        self.assertIn("SHA-256", page.hashes[0].get_text())
        page.next.emit("clicked")
        self.assertEqual(page.selected, 1)
        page.previous.emit("clicked")
        self.assertEqual(page.selected, 0)
        page.blocks.set_active(True)
        page.next.emit("clicked")
        self.assertEqual(page.selected, 1023)
        self.assertIn("--", page.columns[2].get_text())
        self.assertFalse(page.next.get_sensitive())
        page._wheel(None, 0, -1)
        report = self.root / "test.json"
        self.select("save", str(report), page._save)
        self.wait()
        self.assertEqual(json.loads(report.read_text())["variable_count"], 4)
        self.assertEqual(self.model.buffer, b"original")
        self.right.write_bytes(b"x")
        page._render()
        self.assertIsNone(page.result)
        self.assertFalse(page.export.get_sensitive())

    def test_empty_files_and_invalid_destination(self):
        page = self.page
        self.left.write_bytes(b"")
        self.right.write_bytes(b"")
        self.open_files()
        self.assertIn("No data", page.summary.get_text())
        self.assertFalse(page.next.get_sensitive())
        self.select("open", None, lambda: page.files.get_first_child().emit("clicked"))
        self.assertIn("local", page.status.get_text())
        with self.assertRaises(ValueError):
            page._select(1, self.root)
        self.assertEqual(page.paths[1], self.right)

    def test_acquire_and_switch_pairs(self):
        page = self.page
        fake = self.root / "minipro"
        fake.write_text(FAKE)
        fake.chmod(0o700)
        (self.root / "model").write_text("T48")
        self.assertFalse(page.read_button.get_sensitive())
        with patch("visualminipro.minipro.invoker._resolved", (str(fake), ())):
            self.model.programmer_info = MiniproAPI.get_programmer_info()
            self.model.device_details = DeviceDetails("Test", [KeyValuePair("Memory", "14 Bytes")])
            self.model.emit("chip-changed")
            self.assertTrue(page.read_button.get_sensitive())
            with patch.object(self.model, "infoic_path", return_value=None):
                page._read()
                self.assertIn("Missing", page.status.get_text())
            with patch.object(self.model, "infoic_path", return_value=self.left):
                self.select("select_folder", str(self.root), page._read)
                self.wait()
        self.assertEqual(len(page.result.sources), 3, page.summary.get_text())
        self.assertIn("do not prove", page.summary.get_text())
        page.pair.set_selected(2)
        self.wait()
        self.assertEqual(page.diff.count, 0)
        self.assertEqual(page.sides[0].path.name, "read-02.bin")
        report = self.root / "all.json"
        self.select("save", str(report), page._save)
        self.wait()
        exported = json.loads(report.read_text())
        self.assertEqual(exported["verdict"], "equal")
        self.assertEqual([(v["reference"], v["ordinal"]) for v in exported["comparisons"]],
                         [(1, 2), (1, 3), (2, 3)])
        self.assertEqual(self.model.buffer, b"original")
        self.assertEqual(page.window.set_programmer_busy.call_args.args, (False,))

    def test_partial_and_changed_reading(self):
        page = self.page
        data = {"readings": [{"sha256": hashlib.sha256(self.left.read_bytes()).hexdigest()}],
                "requested": 3, "expected_bytes": None}
        partial = Acquisition(self.root, [self.left], "cancelled", metadata=data)
        page._acquired(partial)
        self.assertTrue(page.review.get_visible())
        page.review.emit("clicked")
        self.wait()
        self.assertIn("Incomplete", page.summary.get_text())
        self.assertIn("1/3", page.summary.get_text())
        self.assertTrue(page.export.get_sensitive())
        page._clear()
        self.left.write_bytes(b"changed")
        partial.state = "failed"
        page._acquired(partial)
        self.wait()
        self.assertIn("changed", page.status.get_text())

    def test_stop_and_late_dispatch(self):
        page = self.page
        def worker(token, progress):
            token.wait(2)
            progress(99)
            raise InterruptedError()
        page._run("Test", worker, self.fail)
        self.assertTrue(page.request_stop())
        self.assertTrue(page.request_stop())
        self.wait()
        self.assertEqual(page.status.get_text(), i18n._("Cancelled"))
        self.assertFalse(page.request_stop())

    def test_window_page(self):
        from visualminipro.ui.window import MainWindow
        with patch.object(MainWindow, "refresh"), patch("visualminipro.ui.settings_page.find_minipro", return_value=None), \
                patch("visualminipro.ui.settings_page.incompatible_candidates", return_value=()):
            app = Adw.Application()
            app.register(None)
            window = MainWindow(app)
            self.addCleanup(window.destroy)
            window._list_box.select_row(window._list_box.get_row_at_index(1))
            self.assertEqual(window._stack.get_visible_child_name(), "comparator")
            window.set_programmer_busy(True)
            self.assertFalse(window._refresh_button.get_sensitive())
            window.set_programmer_busy(False)


    def test_spanish_and_hash_conflict(self):
        self.addCleanup(i18n.configure, "en")
        i18n.configure("es")
        page = ui.ComparatorPage(self.model, Mock())
        self.addCleanup(page.request_stop)
        self.assertEqual(page.compare_button.get_label(), "Comparar")
        self.assertEqual(page.count.get_selected(), 1)
        self.assertEqual(page.count.get_model().get_n_items(), 9)
        result = ui.compare([self.left, self.right], ui.Event(), lambda pct: None)
        result.hash_conflict = True
        page._show_result(result)
        self.assertIn("discrepan", page.summary.get_text())
        self.assertIn("Bloques", page.location.get_text())

    def test_file_dialog_errors(self):
        page = self.page
        with patch.object(ui.Gtk, "FileDialog") as chooser:
            dialog = chooser.return_value
            page._choose("open", self.fail)
            done = dialog.open.call_args.args[-1]
            for code in (ui.Gtk.DialogError.DISMISSED, ui.Gtk.DialogError.FAILED):
                dialog.open_finish.side_effect = ui.GLib.Error.new_literal(
                    ui.Gtk.dialog_error_quark(), "test", code)
                done(dialog, None)
                self.assertEqual(bool(page.status.get_text()), code == ui.Gtk.DialogError.FAILED)
