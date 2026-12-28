"""Regresiones de recursos sintéticos y acciones simuladas del programador."""

import base64
import gzip
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from visualminipro.minipro import InvocationResult, ProgrammerInfo, ProgrammerInfoUnavailable
from visualminipro.minipro import ProgrammerModel as Model
from visualminipro.minipro.invoker import ProcessInvoker
from visualminipro.ui import programmer_info as ui
from visualminipro.utils import algorithm_xml as xml
from visualminipro.utils import xgpro_extractor as extractor
from visualminipro.utils import xgpro_firmware as fw
from gi.repository import Adw, Gdk

Utils = fw.XgproFirmwareUtils
Status = fw.SoftwareBundleVerificationStatus


def info(model, version="0x321"):
    return ProgrammerInfo(model, version, "code", "serial", "date", "speed", "voltage")


class TemporaryResources(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mock(xml, "data_dir", return_value=self.root)

    def mock(self, obj, name, **options):
        manager = patch.object(obj, name, **options)
        self.addCleanup(manager.stop)
        return manager.start()


class ResourceTests(TemporaryResources):
    def test_paths_and_missing_algorithms(self):
        for programmer in (None, info(Model.T48), info(Model.T56, "?")):
            self.assertFalse(xml.needs_algorithm_installation(programmer))
            self.assertIsNone(xml.algorithm_xml_path_if_needed(programmer))
        for programmer in (None, info(Model.T76, "?")):
            with self.assertRaises(ProgrammerInfoUnavailable):
                xml.resolve_algorithm_xml_path_for(programmer)
        for model in (Model.T56, Model.T76):
            programmer = info(model)
            path = self.root / model.value / "0x321" / "algorithm.xml"
            self.assertEqual(xml.algorithm_xml_path_if_needed(programmer), path)
            self.assertTrue(xml.needs_algorithm_installation(programmer))
            path.parent.mkdir(parents=True)
            path.touch()
            self.assertFalse(xml.needs_algorithm_installation(programmer))
            self.assertTrue(xml.needs_algorithm_installation(info(model, "0x322")))

    def test_synthetic_headers(self):
        (self.root / ".ignore").touch()
        (self.root / "manual.txt").touch()
        with self.assertRaisesRegex(fw.FirmwareNotFound, "updatet56.dat"):
            Utils.get_firmware_info(self.root)
        t56 = self.root / "UPDATET56.DAT"
        t56.write_bytes(b"\x01")
        with self.assertRaisesRegex(fw.FileTooSmall, ".+"):
            Utils.get_firmware_info(self.root)
        t56.write_bytes(b"\x21\x03")
        self.assertEqual(Utils.get_firmware_info(self.root), fw.FirmwareInfo(Model.T56, 801, t56.name))
        t76 = self.root / fw.T76_FILE_NAME
        t76.write_bytes(b"\x02\x00")
        self.assertEqual(Utils.get_firmware_info(self.root), fw.FirmwareInfo(Model.T76, 2, t76.name))
        with self.assertRaisesRegex(fw.ReadFailed, ".+"):
            Utils._extract_firmware_version(self.root)
        with self.assertRaises(fw.FileTooSmall):
            fw._read_uint16_le(b"")

    def test_algorithm_payload_and_progress(self):
        for model, folder, prefix in ((Model.T56, "algorithm", ""), (Model.T76, "algoT76", "T7_")):
            sub = self.root / folder
            sub.mkdir()
            (sub / ".hidden.alg").touch()
            with self.assertRaisesRegex(fw.AlgorithmsNotFound, ".+"):
                Utils.create_algorithm_xml(self.root, model)
            first = sub / f"{prefix}AAA.alg"
            first.write_bytes(bytes(544))
            with self.assertRaises(fw.FileTooSmall):
                Utils.create_algorithm_xml(self.root, model)
            if model == Model.T56:
                header = b"demo".ljust(544, b"\0")
                payload = b"test"
            else:
                header = bytes(4) + b"12345678" + bytes(4) + b"demo".rjust(4080, b"\0")
                payload = b"12345678test"
            first.write_bytes(header + b"test")
            (sub / f"{prefix}BBB.ALG").write_bytes(header + b"more")
            updates = []
            text = Utils.create_algorithm_xml(self.root, model, updates.append)
            self.assertEqual(text, Utils.create_algorithm_xml(self.root, model))
            nodes = ElementTree.fromstring(text).findall(".//algorithm")
            self.assertEqual([node.get("name") for node in nodes], ["AAA", "BBB"])
            self.assertEqual(nodes[0].get("description"), "demo")
            self.assertEqual(gzip.decompress(base64.b64decode(nodes[0].get("bitstream"))), payload)
            self.assertEqual([step.percentage for step in updates], [50, 100])
        with self.assertRaisesRegex(fw.UnsupportedProgrammerType, ".+"):
            Utils.create_algorithm_xml(self.root, Model.T48)
        self.assertEqual(Utils._description_t56(b"\xff"), "")
        self.assertEqual(fw._extract_strings(b"abcd\x00xyz", 4), ["abcd"])
        with self.assertRaises(fw.FileTooSmall):
            Utils.create_algorithm_bitstream_t76(bytes(4095))

    def test_bundle_integrity(self):
        path = self.root / "test.RAR"
        payload = b"A" * (1024 * 1024 + 1)
        known = fw._SoftwareBundleInfo(fw.FirmwareInfo(Model.T56, 801, "test.dat"),
                                       hashlib.sha256(payload).hexdigest())
        self.mock(fw, "_SOFTWARE_INFO", new={"test.rar": known})
        self.assertEqual(Utils.get_software_name(Model.T56, 801), "test.rar")
        self.assertEqual(Utils.get_latest_software_name(Model.T56), "test.rar")
        self.assertIsNone(Utils.get_latest_software_name(Model.T76))
        self.assertIsNone(Utils.get_software_name(Model.T56, 802))
        verify = Utils.verify_software_bundle
        self.assertEqual(verify(self.root, None), Status.CHECKSUM_NOT_AVAILABLE)
        self.assertEqual(verify(path, Model.T76), Status.PROGRAMMER_MODEL_MISMATCH)
        self.assertEqual(verify(path, Model.T56), Status.VERIFICATION_FAILED)
        path.write_bytes(payload)
        self.assertEqual(verify(path, Model.T56), Status.CHECKSUM_MATCH)
        path.write_bytes(payload[:-1])
        self.assertEqual(verify(path, Model.T56), Status.CHECKSUM_MISMATCH)

    def test_extraction_errors_and_input_handoff(self):
        invoke = self.mock(ProcessInvoker, "invoke")
        extract = extractor.XgproSoftwareExtractor.extract_rar
        path, out = self.root / "test.rar", self.root / "out"
        tool = self.mock(extractor.shutil, "which", return_value=None)
        with patch.object(Path, "is_file", return_value=False):
            with self.assertRaisesRegex(extractor.ToolUnavailable, "bsdtar"):
                extract(path, out)
        invoke.assert_not_called()
        tool.return_value = "/mock/bsdtar"
        good = InvocationResult(0, b"mock", "")
        bad = InvocationResult(1, b"", "failure")
        for results in ([bad], [good, bad]):
            invoke.side_effect = results
            with self.assertRaisesRegex(extractor.ExtractionFailed, "failure"):
                extract(path, out)
        invoke.side_effect = [good, good]
        extract(path, out)
        self.assertEqual(invoke.call_args.kwargs["stdin_data"], b"mock")
        self.assertEqual(invoke.call_args.kwargs["cwd"], str(out))


@skipUnless(Gdk.Display.get_default(), "GTK requiere una pantalla")
class ProgrammerPageTests(TemporaryResources):
    def setUp(self):
        super().setUp()
        Adw.init()
        self.model = ui.MiniproModel()
        self.refresh = self.mock(self.model, "refresh_blocking", return_value=(None, None))
        self.mock(ui, "run_async", side_effect=self.run_inline)
        self.mock(ui, "on_main_thread", side_effect=lambda fn, *args: fn(*args))
        self.mock(ui.tempfile, "gettempdir", return_value=str(self.root))
        self.extract = self.mock(ui.XgproSoftwareExtractor, "extract_rar")
        self.flash = self.mock(ui.MiniproAPI, "update_firmware")
        self.error = self.mock(ui, "error_dialog")
        self.progress = self.mock(ui, "ProgressDialog").return_value
        self.dialog = self.mock(ui.Adw, "AlertDialog").return_value
        self.page = ui.ProgrammerInfoPage(self.model, Mock())

    @staticmethod
    def run_inline(work, done, failed):
        try:
            result = work()
        except Exception as exc:
            failed(exc)
        else:
            done(result)

    def test_device_sections(self):
        self.assertIsNotNone(self.page._content.get_first_child())
        programmer = info(Model.TL866A)
        programmer.warnings = ["test warning"]
        self.model.apply_refresh(programmer, None)
        first = self.page._content.get_first_child()
        self.assertEqual(first.get_next_sibling().get_title(), ui._("Warnings"))
        self.model.apply_refresh(info(Model.T48), None)
        self.assertEqual(self.page._file_row.get_title(), ui._("Firmware file"))
        self.assertFalse(self.page._action_button.get_sensitive())
        self.model.apply_refresh(info(Model.T76), None)
        self.assertEqual(self.page._file_row.get_title(), ui._("Software Bundle file"))
        with patch.object(Utils, "get_software_name", return_value="known.rar"):
            self.page.rebuild()
        with patch.object(Utils, "get_latest_software_name", return_value=None):
            self.page.rebuild()
        for status, (message, css, icon) in ui._STATUS_TEXT.items():
            with patch.object(Utils, "verify_software_bundle", return_value=status):
                self.page._update_checksum_status(self.root / "sample.RAR")
            self.assertEqual(self.page._action_row.get_title(), message)
            self.assertTrue(self.page._status_icon.has_css_class(css))
            self.assertEqual(self.page._status_icon.get_icon_name(), icon)

    def test_confirm_or_cancel_file_selection(self):
        self.model.apply_refresh(info(Model.T48), None)
        self.page._on_action_clicked()
        self.dialog.present.assert_not_called()
        chooser = self.mock(ui.Gtk, "FileDialog").return_value
        self.page._choose_file(["dat"], self.page._file_row)
        complete = chooser.open.call_args.args[-1]
        chooser.open_finish.side_effect = ui.GLib.Error("cancelled")
        complete(chooser, None)
        self.assertIsNone(self.page._selected_file)
        chooser.open_finish.side_effect = None
        path = self.root / "mock.dat"
        chooser.open_finish.return_value.get_path.return_value = str(path)
        complete(chooser, None)
        self.assertTrue(self.page._action_button.get_sensitive())
        self.assertFalse(self.page._status_icon.get_visible())
        self.page._action_button.emit("clicked")
        self.dialog.set_default_response.assert_called_once_with("cancel")
        self.dialog.set_close_response.assert_called_once_with("cancel")
        respond = self.dialog.connect.call_args.args[-1]
        respond(self.dialog, "cancel")
        self.flash.assert_not_called()
        self.flash.side_effect = lambda name, callback: callback(ui.ProgressUpdate("test", 42))
        respond(self.dialog, "go")
        self.progress.set_progress.assert_called_once_with("test", 42)
        self.assertIsNone(self.page._selected_file)
        self.refresh.assert_called_once()
        self.flash.side_effect = OSError("disconnect")
        self.page._update_firmware(path)
        self.assertEqual(self.error.call_args.args[-1], "disconnect")
        self.assertEqual(self.progress.close.call_count, 2)

    def test_software_confirmation_and_errors(self):
        self.model.apply_refresh(info(Model.T56), None)
        self.page._selected_file = self.root / "test.rar"
        self.page._on_action_clicked()
        respond = self.dialog.connect.call_args.args[-1]
        respond(self.dialog, "cancel")
        self.extract.assert_not_called()
        self.extract.side_effect = extractor.ExtractionFailed("mock")
        respond(self.dialog, "go")
        self.assertIn("mock", self.error.call_args.args[-1])
        self.flash.assert_not_called()
        self.progress.close.assert_called_once()
        self.refresh.assert_called_once()

    def test_bundle_compatibility_and_cleanup(self):
        def synthesize(path, folder):
            (folder / "algoT76").mkdir(parents=True)
            (folder / fw.T76_FILE_NAME).write_bytes(b"\x21\x03")
            (folder / "algoT76" / "test.alg").write_bytes(bytes(4096) + b"test")

        self.extract.side_effect = synthesize
        self.flash.side_effect = lambda name, callback: callback(ui.ProgressUpdate("test", 90))
        path = self.root / "test.rar"
        for programmer in (None, info(Model.T56), info(Model.T76, "unknown")):
            self.model.apply_refresh(programmer, None)
            self.page._process_rar_firmware(path)
            self.flash.assert_not_called()
        self.assertEqual(self.error.call_count, 3)
        self.model.apply_refresh(info(Model.T76), None)
        self.page._process_rar_firmware(path)
        self.assertEqual(self.error.call_count, 3)
        self.flash.assert_not_called()
        target = self.root / "T76" / "0x321" / "algorithm.xml"
        self.assertIn("algorithms_T76", target.read_text())
        self.assertFalse(target.with_suffix(".xml.tmp").exists())
        self.model.apply_refresh(info(Model.T76, "0x300"), None)
        self.page._process_rar_firmware(path)
        self.flash.assert_called_once()
        self.assertEqual(Path(self.flash.call_args.args[0]).name, fw.T76_FILE_NAME)
        self.assertFalse(list(self.root.glob("xgpro-firmware-*")))
        self.assertEqual(self.progress.close.call_count, 5)
