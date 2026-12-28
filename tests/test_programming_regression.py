"""Regresiones de programación, cambios de perfil y pruebas lógicas sin USB."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from visualminipro.minipro import (
    DeviceDetails, InvocationResult, KeyValuePair, LogicICTestResult, MiniproAPI,
    MiniproInvoker, ProgrammerInfo, ProgrammerModel, ReadOptions, SupportedDevices,
    WriteOptions,
)
from visualminipro.ui import chip_programming as chip, logic_test, mame_view, model, widgets
from visualminipro.ui.hex_view import HexLineModel, format_hex_row
from visualminipro.utils import MameMatch
from gi.repository import Gdk


def immediate(work, done, failed=None):
    """Controlar el orden de las respuestas sin hilos ni temporizadores."""
    try:
        value = work()
    except Exception as exc:
        if failed is None:
            raise
        failed(exc)
    else:
        done(value)


class ApiRegressionTests(TestCase):
    def test_hex_rows(self):
        data = bytes(range(16)) + b"A ~\x7f"
        rows = HexLineModel(data)
        self.assertEqual(rows.get_n_items(), 2)
        self.assertIsNone(rows.get_item(2))
        self.assertEqual(rows.get_item(0).get_string(), format_hex_row(data, 0))
        line = rows.get_item(1).get_string()
        self.assertTrue(line.startswith("00000010  41 20 7E 7F"))
        self.assertTrue(line.endswith("A ~."))
        self.assertEqual(HexLineModel().get_n_items(), 0)

    @patch.object(MiniproInvoker, "invoke")
    def test_api_flags_and_binary_channel(self, invoke):
        data = b"\x00\xff\xff\n"
        invoke.return_value = InvocationResult(0, data, "")
        args = ["--device", "ROM", "--read", "-", "--infoic", "db", "--algorithms", "a"]
        read = MiniproAPI.read("ROM", Path("a"), ReadOptions(True), Path("db"))
        self.assertEqual(read, data)
        self.assertEqual(invoke.call_args.args[0], args + ["--no_id_error"])
        self.assertIsNone(invoke.call_args.kwargs["output"])
        invoke.return_value = InvocationResult(0, b"", "Writing Code... OK\n")
        MiniproAPI.write("ROM", data, Path("a"), WriteOptions(True, True, True, True, True), Path("db"))
        self.assertEqual(invoke.call_args.kwargs["stdin_data"], data)
        args[2] = "--write"
        self.assertEqual(invoke.call_args.args[0], args + [
            "--no_size_error", "--no_id_error", "--skip_verify", "--unprotect", "--protect",
        ])


@skipUnless(Gdk.Display.get_default(), "GTK requiere una pantalla")
class ProgrammingRegressionTests(TestCase):
    def setUp(self):
        chip.Adw.init()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.invoke = self.replace(MiniproInvoker, "invoke")
        self.replace(chip, "run_async", immediate)
        self.replace(logic_test, "run_async", immediate)
        self.replace(chip, "on_main_thread", lambda fn, *args: fn(*args))
        self.replace(mame_view, "find_database", Mock(return_value=None))
        self.replace(model, "find_database", Mock(return_value=None))
        self.replace(model, "settings", Mock(favorite_chips=[], mame_database_path=""))
        self.info = ProgrammerInfo(ProgrammerModel.T48, "0x1234", "", "", "", "", "")
        self.details = DeviceDetails("ROM", [KeyValuePair("Name", "ROM")],
                                     [KeyValuePair("Default write pulse", "50 us")])
        self.model = model.MiniproModel()
        self.model.infoic_path = Mock(return_value=self.root / "info.xml")
        self.page = chip.ChipProgrammingPage(self.model, None)

    def replace(self, target, key, value=None):
        change = patch.object(target, key, value if value is not None else Mock())
        self.addCleanup(change.stop)
        return change.start()

    def test_profile_response_order_and_disconnect(self):
        page = self.page
        self.assertEqual(page._chip_stack.get_visible_child_name(), "not-connected")
        page._on_chip_selected("ignored")
        page._on_read_clicked(None)
        page._on_write_clicked(None)
        page._on_save_file(None)
        self.invoke.assert_not_called()
        self.model.apply_refresh(self.info, SupportedDevices(eeprom_ics=["OLD", "ROM"]))
        changes = []
        self.model.connect("chip-changed", lambda m: changes.append(m.device_details))
        with patch.object(chip, "run_async") as queue:
            page._on_chip_selected("OLD")
            page._on_chip_selected("ROM")
            old, new = queue.call_args_list
            new.args[1](self.details)
            old.args[1](DeviceDetails("OLD"))
        self.assertEqual(changes, [None, None, self.details])
        self.assertEqual(self.model.device_details.name, "ROM")
        self.assertEqual(len(page._details_panel._groups), 2)
        self.assertTrue(page._read_button.get_sensitive())
        self.assertFalse(page._write_button.get_sensitive())
        self.model.set_buffer(b"A")
        self.assertTrue(page._write_button.get_sensitive())
        page._on_chip_selected(None)
        self.assertFalse(page._read_button.get_sensitive())
        self.assertFalse(page._write_button.get_sensitive())
        self.assertTrue(page._details_panel._placeholder.get_visible())
        self.model.apply_refresh(None, None)
        self.assertEqual(page._chip_list._items, [])

    def test_filter_and_selection(self):
        self.model.programmer_info = self.info
        details = self.replace(MiniproAPI, "get_device_details", Mock(return_value=self.details))
        view = self.page._chip_list
        model.settings.favorite_chips = ["ro"]
        view.set_items(["ROM", "OTHER"])
        self.assertEqual(view._visible_items(), ["ROM"])
        model.settings.favorite_chips = ["absent"]
        self.assertEqual(view._visible_items(), ["ROM", "OTHER"])
        view._filter_toggle.set_active(False)
        view._search.set_text("rom")
        view._refilter()
        first = view._list_box.get_row_at_index(0)
        view._list_box.select_row(first)
        self.assertEqual(view.selected_item, "ROM")
        view._on_row_selected(view._list_box, first)
        view._refilter()
        details.assert_called_once_with("ROM", self.model.infoic_path())
        self.assertEqual(self.model.device_details, self.details)
        view._list_box.unselect_all()
        self.assertIsNone(self.model.device_details)
        view._search.set_text("")
        view.set_items(str(i) for i in range(2001))
        self.assertIn("2001", view._count_label.get_label())
        self.assertIsNone(view._list_box.get_row_at_index(2000))

    def test_missing_algorithms(self):
        page = self.page
        self.model.programmer_info = self.info
        self.model.device_details = self.details
        with patch.object(chip, "needs_algorithm_installation", return_value=True), \
                patch.object(chip, "XgproFirmwareUtils") as firmware:
            for matching, latest in [("A", "B"), (None, "B"), (None, None)]:
                firmware.get_software_name.return_value = matching
                firmware.get_latest_software_name.return_value = latest
                page._sync_state()
                self.assertEqual(page._chip_stack.get_visible_child_name(), "missing-algorithms")
                self.assertFalse(page._read_button.get_sensitive())
                banner = page._missing_algorithms_box.get_first_child()
                self.assertIsNone(banner.get_next_sibling())
                self.assertIn(matching or latest or "", banner._body.get_text())
            self.info.firmware_version = "unknown"
            page._sync_state()
        self.assertFalse(self.invoke.called)

    def test_open_save_and_analysis(self):
        page = self.page
        source = self.root / "a ü.bin"
        source.write_bytes(b"abc")
        target = self.root / "b.bin"
        error = self.replace(chip, "error_dialog")
        dialog = self.replace(chip.Gtk, "FileDialog").return_value
        page._on_open_file(None)
        opened = dialog.open.call_args.args[-1]
        dialog.open_finish.side_effect = chip.GLib.Error("cancel")
        opened(dialog, None)
        self.assertIsNone(self.model.buffer)
        dialog.open_finish.side_effect = None
        dialog.open_finish.return_value.get_path.return_value = str(target)
        opened(dialog, None)
        error.assert_called_once()
        dialog.open_finish.return_value.get_path.return_value = str(source)
        opened(dialog, None)
        self.assertEqual(page._hex_view.data, b"abc")
        self.assertIn(source.name, page._source_label.get_text())
        self.assertIn("a9993e364706816aba3e25717850c26c9cd0d89d", page._sha1_label.get_text().lower())
        self.assertTrue(page._save_button.get_sensitive())
        page._on_save_file(None)
        save = dialog.save.call_args.args[-1]
        dialog.save_finish.side_effect = chip.GLib.Error("cancel")
        save(dialog, None)
        self.assertFalse(target.exists())
        dialog.save_finish.side_effect = None
        dialog.save_finish.return_value.get_path.return_value = str(self.root)
        save(dialog, None)
        self.assertEqual(error.call_count, 2)
        dialog.save_finish.return_value.get_path.return_value = str(target)
        save(dialog, None)
        self.assertEqual(target.read_bytes(), b"abc")
        with patch.object(self.model, "analyze_buffer_blocking", side_effect=OSError("test")):
            page._start_analysis()
        self.assertEqual(page._mame_view._detail.get_text(), "test")
        match = MameMatch("rom", "id", "Game", "Maker", 1987, 3)
        self.model.apply_analysis("digest", [match], None)
        card = page._mame_view._results_box.get_first_child()
        self.assertIn("Game", card.get_first_child().get_text())
        self.model.apply_analysis("digest", [], None)
        self.assertIsNone(page._mame_view._results_box.get_first_child())
        page._clear_button.emit("clicked")
        page._sync_analysis()
        self.assertFalse(page._save_button.get_sensitive())
        self.assertIsNone(page._hex_view.data)

    def test_confirm_read_and_write(self):
        self.model.programmer_info = self.info
        self.model.device_details = self.details
        alert = self.replace(chip.Adw, "AlertDialog").return_value
        progress = self.replace(chip, "ProgressDialog").return_value
        error = self.replace(chip, "error_dialog")
        data = b"\x00\xff"
        def transport(args, **kwargs):
            callback = kwargs["on_progress"]
            callback(b"status")
            if "--read" in args:
                callback(b"Reading Code...  50%")
                return InvocationResult(0, data, "")
            callback(b"Writing Code...  50%")
            callback(b"Reading Code...  90%")
            return InvocationResult(0, b"", "Verification OK\n")
        self.invoke.side_effect = transport
        self.page._on_read_clicked(None)
        read = alert.connect.call_args.args[1]
        read(alert, "cancel")
        self.invoke.assert_not_called()
        read(alert, "read")
        self.assertEqual(self.model.buffer, data)
        self.assertNotIn("--no_id_error", self.invoke.call_args.args[0])
        progress.set_progress.assert_called_once_with("Reading Code", 50)
        self.page._on_write_clicked(None)
        alert.set_default_response.assert_called_with("cancel")
        write = alert.connect.call_args.args[1]
        write(alert, "cancel")
        self.invoke.assert_called_once()
        write(alert, "write")
        self.assertIn("--write", self.invoke.call_args.args[0])
        self.assertEqual(self.invoke.call_args.kwargs["stdin_data"], data)
        progress.set_label.assert_called_once()
        self.assertEqual(progress.close.call_count, 2)
        error.assert_not_called()
        self.invoke.side_effect = OSError("disconnected")
        self.page._start_read("ROM")
        self.page._start_write("ROM", data)
        self.assertEqual(error.call_count, 2)
        self.assertEqual(progress.close.call_count, 4)
        self.assertEqual(self.model.buffer, data)
        self.model.infoic_path.return_value = None
        self.page._on_chip_selected("ROM")
        self.page._start_read("ROM")
        self.page._start_write("ROM", data)
        self.assertEqual(error.call_count, 4)
        self.assertEqual(self.invoke.call_count, 4)

    def test_logic_selection_and_vectors(self):
        page = logic_test.LogicICTestPage(self.model, None)
        page._on_chip_selected(None)
        page._on_test_clicked(None)
        with patch.object(logic_test, "needs_algorithm_installation", return_value=True):
            self.model.apply_refresh(self.info, SupportedDevices(logic_ics=["7400"]))
            self.assertEqual(page._stack.get_visible_child_name(), "missing-algorithms")
        page._sync_state()
        self.assertEqual(page._stack.get_visible_child_name(), "tester")
        details = self.replace(MiniproAPI, "get_device_details", Mock(return_value=self.details))
        page._on_chip_selected("ROM")
        self.assertFalse(page._test_button.get_sensitive())
        self.assertTrue(page._details_panel._groups[-1].has_css_class("warning"))
        details.return_value = DeviceDetails("7400", is_logic_chip=True)
        page._on_chip_selected("7400")
        self.assertTrue(page._test_button.get_sensitive())
        test = self.replace(MiniproAPI, "test_logic_ic")
        test.return_value = LogicICTestResult("7400", 0)
        page._on_test_clicked(None)
        self.assertTrue(self.model.logic_ic_test_result.is_success)
        test.return_value = LogicICTestResult("7400", 1, [["L", "H-"]])
        page._on_test_clicked(None)
        grid = page._result_box.get_last_child()
        self.assertTrue(grid.get_child_at(2, 0).has_css_class("error"))
        self.assertFalse(grid.get_child_at(1, 0).has_css_class("error"))
        test.side_effect = OSError("disconnected")
        error = self.replace(logic_test, "error_dialog")
        page._on_test_clicked(None)
        error.assert_called_once()
        self.assertIsNone(self.model.logic_ic_test_result)
        details.side_effect = OSError()
        page._on_chip_selected("7400")
        self.assertFalse(page._test_button.get_sensitive())
        self.model.infoic_path.return_value = None
        page._on_chip_selected("7400")
        self.assertEqual(details.call_count, 3)
        self.model.apply_refresh(None, None)
        self.assertEqual(page._chip_list._items, [])

    def test_progress_and_hex_binding(self):
        parent = chip.Gtk.Window()
        self.addCleanup(parent.destroy)
        dialog = widgets.ProgressDialog(parent, "ROM")
        self.addCleanup(dialog.destroy)
        dialog.pulse()
        dialog.set_label("verify")
        dialog.set_progress("Reading  Code", 150)
        self.assertEqual(dialog._progress.get_fraction(), 1)
        self.assertFalse(dialog._pulsing)
        self.assertEqual(dialog._label.get_text(), "verify")
        dialog.set_progress("custom", -1)
        self.assertEqual(dialog._detail.get_text(), "custom")
        self.assertEqual(dialog._progress.get_fraction(), 0)
        view = self.page._hex_view
        row = Mock()
        view._on_setup(None, row)
        label = row.set_child.call_args.args[0]
        row.get_child.return_value = label
        row.get_item.return_value = None
        view._on_bind(None, row)
        self.assertEqual(label.get_text(), "")
        row.get_item.return_value = HexLineModel(b"R").get_item(0)
        view._on_bind(None, row)
        self.assertIn("52", label.get_text())
        alert = self.replace(widgets.Adw, "AlertDialog")
        widgets.error_dialog(parent, "title", "detail")
        alert.return_value.present.assert_called_once_with(parent)
