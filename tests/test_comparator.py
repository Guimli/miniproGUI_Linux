"""Verificación aislada del comparador y sus informes."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from visualminipro.comparator import compare


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / "report.json"
        self.stop = Event()
        self.progress = []

    def files(self, *values):
        paths = []
        for i, value in enumerate(values):
            path = self.root / f"lectura número {i}.bin"
            path.write_bytes(value)
            paths.append(path)
        return paths

    def run_compare(self, *values):
        result = compare(self.files(*values), self.stop, self.progress.append)
        self.addCleanup(result.close)
        return result

    def test_equal_and_empty(self):
        result = self.run_compare(b"abc", b"abc", b"")
        self.assertEqual(result.sources[0].sha256,
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(result.sources[0].read(3, 5), b"")
        self.assertEqual(result.pairs[0].count, 0)
        self.assertEqual(result.pairs[1].count, 3)
        self.assertEqual(self.progress, [100])
        empty = self.run_compare(b"", b"")
        self.assertEqual(empty.variable_count, 0)
        empty.export(self.report, {}, self.stop)
        self.assertEqual(json.loads(self.report.read_text())["verdict"], "empty")
        for args in [(), (b"\x00",)]:
            partial = self.run_compare(*args)
            self.report = self.root / f"{len(args)}.json"
            partial.export(self.report, {"state": "failed"}, self.stop)
            self.assertEqual(json.loads(self.report.read_text())["comparisons"], [])

    def test_positions_and_report(self):
        expected = [0, 15, 16, 17, 65535, 65536, 65537, 131073]
        data = bytearray(131074)
        for pos in expected[:-1]:
            data[pos] = 255
        result = self.run_compare(bytes(data), bytes(len(data)-1), bytes(data))
        diff = result.pair(1, 0, self.stop)
        self.assertEqual([diff.offset(i) for i in range(diff.count)], expected)
        self.assertEqual([diff.offset(i, True) for i in range(diff.blocks)],
                         [0, 15, 65535, 131073])
        result.export(self.report, {}, self.stop)
        report = json.loads(self.report.read_text())
        self.assertEqual(report["comparisons"][0]["ranges_inclusive"],
                         [[0, 0], [15, 17], [65535, 65537], [131073, 131073]])
        self.assertEqual(report["comparisons"][1]["ranges_inclusive"], [])
        self.assertEqual(self.report.stat().st_mode & 0o077, 0)
        self.assertNotIn(str(self.root), self.report.read_text())
        self.assertEqual(result.sources[0].path.read_bytes(), bytes(data))
        with self.assertRaises(IndexError):
            diff.offset(diff.count)
        with self.assertRaises(IndexError):
            result.pair(0, 0, self.stop)

    def test_variable_union(self):
        result = self.run_compare(bytes(2), b"\x01\x00", b"\x01\xff")
        self.assertEqual(result.variable_count, 2)
        self.assertEqual([diff.count for diff in result.pairs], [1, 2])
        self.assertEqual(result.pair(2, 1, self.stop).offset(0), 1)

    def test_different_sizes_and_empty_tails(self):
        result = self.run_compare(b"", b"\x00", bytes(131073))
        self.assertEqual(result.pairs[0].blocks, 1)
        self.assertEqual(result.pairs[1].blocks, 1)
        self.assertEqual(result.pairs[1].offset(131072), 131072)
        self.assertEqual(result.variable_count, 131073)

    def test_constant_digest(self):
        with patch("visualminipro.comparator.hashlib.sha256") as sha:
            sha.return_value.hexdigest.return_value = "0"*64
            result = self.run_compare(b"A", b"B")
            self.assertEqual(result.variable_count, 1)
            self.assertTrue(result.hash_conflict)
            result.export(self.report, {}, self.stop)
            self.assertTrue(json.loads(self.report.read_text())["hash_conflict"])

    def test_invalid_inputs(self):
        for inputs in [[self.root], [self.report], [self.root]*11]:
            with self.assertRaises((OSError, ValueError)):
                compare(inputs, self.stop, self.progress.append)
        with patch("visualminipro.comparator.os.pread", return_value=b""):
            with self.assertRaises(OSError):
                self.run_compare(b"abc", b"xyz")

    def test_alias_and_existing_destination(self):
        a, b = self.files(b"abc", b"xyz")
        alias = self.root / "link"
        os.link(a, alias)
        self.report.symlink_to(b)
        result = compare([a, b], self.stop, self.progress.append)
        self.addCleanup(result.close)
        for path in [a, alias, self.report]:
            with self.assertRaises(FileExistsError):
                result.export(path, {}, self.stop)
        self.assertEqual((a.read_bytes(), b.read_bytes()), (b"abc", b"xyz"))

    def test_changed_source(self):
        result = self.run_compare(b"abc", b"xyz")
        source = result.sources[0]
        with patch("visualminipro.comparator.os.pread", return_value=b"def"):
            with self.assertRaises(OSError):
                source.read(0, 3)
        source.path.write_bytes(b"defg")
        with self.assertRaises(OSError):
            result.export(self.report, {}, self.stop)
        with self.assertRaises(OSError):
            source.read(0, 1)
        self.assertFalse(self.report.exists())

    def test_cancel_and_disk_failure(self):
        result = self.run_compare(b"abc", b"xyz")
        with patch("visualminipro.comparator.os.fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                result.export(self.report, {}, self.stop)
        with self.assertRaises(InterruptedError):
            compare(self.files(bytes(300000)), self.stop, lambda pct: self.stop.set())
        with self.assertRaises(InterruptedError):
            result.export(self.report, {}, self.stop)
        self.assertFalse(self.report.exists())

    def test_deterministic_reports_and_mid_export_stop(self):
        data = bytes(range(128))
        reports = []
        for step in (16, 31):
            with patch("visualminipro.comparator._CHUNK", step):
                result = self.run_compare(data, data[::-1], data[:80])
                dest = self.root / str(step)
                result.export(dest, {}, self.stop)
                reports.append(dest.read_bytes())
        self.assertEqual(*reports)
        self.assertEqual(json.loads(reports[0])["verdict"], "different")
        result = self.run_compare(data, bytes(128))
        with patch("visualminipro.comparator.os.fsync", side_effect=lambda fd: self.stop.set()):
            with self.assertRaises(InterruptedError):
                result.export(self.report, {}, self.stop)
        self.assertFalse(self.report.exists())
