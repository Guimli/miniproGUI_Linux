"""Prueba del transporte y custodia con ejecutable aislado, sin acceso USB."""

import hashlib
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from visualminipro.acquisition import acquire
from visualminipro.minipro import MiniproAPI, ProgrammerModel, ReadOptions, WriteOptions
from visualminipro.minipro.invoker import programmer_access


FAKE = """#!/bin/sh
cd "$(dirname "$0")" || exit 1
echo "$@" >> commands
if [ "$1" = --version ]; then
    echo "Found $(cat model) 01.2.3
Device code: DEADBEEF
Serial code: secret-serial
minipro version 0.7.4     Test" >&2
    [ ! -f badversion ]
    exit
fi
[ "$3" = --read ] || exit 8
echo 'Reading Code...  100%' >&2
[ ! -f empty ] || exit 0
printf 'private-marker'
[ ! -f error ] || exit 2
[ ! -f mismatch ] || echo 'Chip ID mismatch: expected 0x11, got 0x22' >&2
[ ! -f disconnect ] || echo 'IO error: disconnected' >&2
exit 0
"""


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        binary = self.root / "minipro"
        binary.write_text(FAKE)
        binary.chmod(0o700)
        fake = patch("visualminipro.minipro.invoker._resolved", (str(binary), ()))
        fake.start()
        self.addCleanup(fake.stop)
        self.info = self.root / "InfoIC.xml"
        self.info.touch()
        self.model = self.root / "model"
        self.model.write_text("T48")
        self.cancel = threading.Event()
        self.args = dict(folder=self.root, count=3, device="AT28C64",
                         programmer=MiniproAPI.get_programmer_info(), infoic=self.info,
                         algorithms=None, expected=14, cancel=self.cancel,
                         progress=lambda i, p: None)

    def capture(self, **kw):
        return acquire(**(self.args | kw))

    def test_all_models_and_log_privacy(self):
        with self.assertLogs("visualminipro.invoker", level="INFO") as logs:
            for model in ProgrammerModel:
                self.model.write_text(model.value)
                programmer = MiniproAPI.get_programmer_info()
                algorithms = self.info if model.is_algo_based else None
                run = self.capture(programmer=programmer, algorithms=algorithms)
                self.assertEqual(run.state, "complete", run.error)
                self.assertEqual(len(set(run.paths)), 3)
                for path, meta in zip(run.paths, run.metadata["readings"]):
                    self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(path.read_bytes(), b"private-marker")
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), meta["sha256"])
                self.assertNotIn("secret-serial", json.dumps(run.metadata))
                self.assertNotIn(str(self.root), json.dumps(run.metadata))
            self.assertEqual(MiniproAPI.read("AT28C64", None, ReadOptions(), self.info), b"private-marker")
        self.assertNotIn("private-marker", str(logs.output))
        commands = (self.root / "commands").read_text().splitlines()
        for line in commands:
            base = f"--device AT28C64 --read - --infoic {self.info}"
            self.assertIn(line, ["--version", base, base + f" --algorithms {self.info}"])

    def test_invalid_configuration(self):
        for count in (1, 2.5, 11, ""):
            with self.assertRaises(ValueError):
                self.capture(count=count)
        with self.assertRaises(ValueError):
            self.capture(expected=-1)
        self.model.write_text("T76")
        self.assertEqual(self.capture(programmer=MiniproAPI.get_programmer_info()).state, "failed")
        self.assertEqual(self.capture().state, "failed")
        self.model.write_text("T48")
        (self.root / "badversion").touch()
        self.assertEqual(self.capture().state, "failed")
        self.assertNotIn("--read", (self.root / "commands").read_text())

    def test_second_read_failure(self):
        for mode in ("error", "disconnect", "empty", "mismatch"):
            marker = self.root / mode

            def fail_second(i, percent):
                if i == 2:
                    marker.touch()

            run = self.capture(progress=fail_second)
            self.assertEqual(run.state, "failed")
            self.assertEqual(len(run.paths), 1)
            self.assertTrue((run.folder / "read-02.part").exists())
            self.assertEqual(run.metadata["failed_at"], 2)
            marker.unlink()
        self.assertEqual(self.capture(expected=15).state, "failed")
        self.assertEqual(self.capture(expected=None, count=10).state, "complete")
        self.assertEqual(self.capture(expected=10**18).state, "failed")

    def test_resources_changed(self):
        for when in (0, 100):
            def change(i, percent):
                if percent == when:
                    self.info.write_text(str(when))
            run = self.capture(progress=change)
            self.assertEqual(run.state, "failed")
            self.assertFalse(run.paths)

    def test_stop_after_active_child(self):
        for when in (0, 100):
            self.cancel.clear()

            def stop(i, percent):
                if percent == when:
                    self.cancel.set()

            run = self.capture(progress=stop)
            self.assertEqual(run.state, "cancelled")
            self.assertEqual(len(run.paths), int(when == 100))
        self.assertEqual(self.capture().state, "cancelled")

    def test_competing_calls_rejected(self):
        with programmer_access(exclusive=True), ThreadPoolExecutor(1) as pool:
            self.assertEqual(pool.submit(self.capture).result().state, "failed")
            api = MiniproAPI
            for command, args in (
                (api.get_visual_minipro_info, ()),
                (api.get_supported_devices, (self.info, self.info)),
                (api.get_device_details, ("chip", self.info)),
                (api.read, ("chip", None, ReadOptions(True), self.info)),
                (api.write, ("chip", b"test", self.info, WriteOptions(True, True, True, True, True), self.info)),
                (api.update_firmware, ("test.dat",)),
                (api.test_logic_ic, ("chip", self.info)),
                (api.read_device_id, ("chip", self.info, self.info)),
            ):
                with self.assertRaisesRegex(RuntimeError, "Programmer busy"):
                    pool.submit(command, *args).result()
        self.assertEqual((self.root / "commands").read_text(), "--version\n")
        self.assertEqual(self.capture(count=2).state, "complete")

    def test_stream_error_releases_after_exit(self):
        def full(chunk):
            raise OSError("disk full")
        with self.assertRaisesRegex(OSError, "disk full"):
            MiniproAPI.read("AT28C64", None, ReadOptions(), self.info, output=full)
        self.assertEqual(self.capture().state, "complete")

    def test_existing_bin_cannot_be_overwritten(self):
        def collision(i, percent):
            if i == 1 and percent == 0:
                folder = next(self.root.glob("capture-*"))
                (folder / "read-01.bin").write_bytes(b"keep")

        run = self.capture(progress=collision)
        self.assertEqual(run.state, "failed")
        self.assertEqual((run.folder / "read-01.bin").read_bytes(), b"keep")
        self.assertEqual((run.folder / "read-01.part").read_bytes(), b"private-marker")
        self.assertEqual(run.paths, [])

    def test_diagnostics_limit_and_private_repr(self):
        from visualminipro.minipro.invoker import InvocationResult, ProcessInvoker

        self.assertNotIn("private-marker", repr(InvocationResult(0, b"private-marker", "")))
        with self.assertRaisesRegex(RuntimeError, "Excessive programmer diagnostics"):
            ProcessInvoker.invoke("/bin/sh", ["-c", "head -c 5000000 /dev/zero >&2"],
                                  output=lambda chunk: None)
        echoed = ProcessInvoker.invoke("/bin/cat", [], stdin_data=b"compatibility")
        self.assertEqual(echoed.std_out, b"compatibility")

    def test_cancel_during_probe(self):
        from visualminipro.acquisition import ProgrammerInfoProcessor

        def stop(status):
            self.cancel.set()
            return self.args["programmer"]

        with patch.object(ProgrammerInfoProcessor, "run", stop):
            run = self.capture()
        self.assertEqual(run.state, "cancelled")
        self.assertNotIn("--read", (self.root / "commands").read_text())

    def test_existing_api_with_repository_simulator(self):
        # El parche de _resolved dirige todas las órdenes al temporal.
        binary = self.root / "minipro"
        binary.write_bytes(Path(__file__).with_name("fake_minipro.py").read_bytes())
        self.info.write_text('<root><ic name="AT28C256"/></root>')
        logic = self.root / "logic.xml"
        logic.write_text("<root/>")
        api = MiniproAPI
        self.assertIn("AT28C256", api.get_supported_devices(self.info, logic).eeprom_ics)
        self.assertEqual(api.get_device_details("AT28C256", self.info).name, "AT28C256")
        self.assertTrue(api.get_visual_minipro_info().details)
        self.assertTrue(api.test_logic_ic("7400", None).test_vectors)
        data = api.read("AT28C256", None, ReadOptions(), self.info)
        self.assertEqual(len(data), 32768)
        api.write("AT28C256", data, None, WriteOptions(), self.info)
        api.update_firmware("fake.dat")
