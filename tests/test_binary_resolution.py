"""Tests for picking the right `minipro` binary.

Several unrelated tools install an executable named `minipro` — minipro-rs, for
one — with different option names and output. Taking the first match on PATH
silently breaks every response processor, so resolution probes a candidate
before committing to it. These tests pin that behaviour.
"""

from __future__ import annotations

import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from visualminipro.minipro import invoker  # noqa: E402
from visualminipro.utils.settings import settings  # noqa: E402

# What the C minipro prints on --version, with or without hardware attached.
COMPATIBLE = """#!/bin/sh
echo "Supported programmers: TL866A/CS, TL866II+, T48, T56, T76" >&2
echo "No programmer found." >&2
echo "minipro version 0.7.4     A free and open TL866 series programmer" >&2
"""

# What minipro-rs prints: a bare version line and nothing else.
INCOMPATIBLE = """#!/bin/sh
echo "minipro 0.8.1"
"""


def make_binary(directory: Path, script: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "minipro"
    path.write_text(script)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


class BinaryResolutionTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        self._path = os.environ.get("PATH", "")
        self._override = settings.minipro_path
        settings.minipro_path = ""
        invoker.reset_minipro_cache()

    def tearDown(self):
        os.environ["PATH"] = self._path
        settings.minipro_path = self._override
        invoker.reset_minipro_cache()
        self._temp.cleanup()

    def test_an_incompatible_binary_earlier_on_path_is_skipped(self):
        """The regression: minipro-rs in ~/.local/bin shadowing the real one."""
        first = self.root / "first"
        second = self.root / "second"
        make_binary(first, INCOMPATIBLE)
        good = make_binary(second, COMPATIBLE)

        os.environ["PATH"] = f"{first}{os.pathsep}{second}"
        invoker.reset_minipro_cache()

        self.assertEqual(invoker.find_minipro(), str(good))
        self.assertEqual(
            invoker.incompatible_candidates(), (str(first / "minipro"),)
        )

    def test_a_compatible_binary_is_accepted(self):
        good = make_binary(self.root / "only", COMPATIBLE)
        os.environ["PATH"] = str(self.root / "only")
        invoker.reset_minipro_cache()

        self.assertEqual(invoker.find_minipro(), str(good))
        self.assertEqual(invoker.incompatible_candidates(), ())

    def test_no_compatible_binary_reports_the_rejects(self):
        # The /usr/local/bin fallback holds a working minipro on a real
        # machine, so it is suppressed here to isolate the PATH-only case.
        make_binary(self.root / "only", INCOMPATIBLE)
        os.environ["PATH"] = str(self.root / "only")

        with mock.patch.object(invoker, "_MINIPRO_FALLBACKS", ()):
            invoker.reset_minipro_cache()
            self.assertIsNone(invoker.find_minipro())
            self.assertEqual(len(invoker.incompatible_candidates()), 1)

    def test_the_install_fallback_rescues_an_unusable_path(self):
        """A good binary outside PATH is still found."""
        good = make_binary(self.root / "fallback", COMPATIBLE)
        make_binary(self.root / "shadow", INCOMPATIBLE)
        os.environ["PATH"] = str(self.root / "shadow")

        with mock.patch.object(invoker, "_MINIPRO_FALLBACKS", (str(good),)):
            invoker.reset_minipro_cache()
            self.assertEqual(invoker.find_minipro(), str(good))

    def test_nothing_named_minipro_yields_no_rejects(self):
        os.environ["PATH"] = str(self.root / "empty")

        with mock.patch.object(invoker, "_MINIPRO_FALLBACKS", ()):
            invoker.reset_minipro_cache()
            self.assertIsNone(invoker.find_minipro())
            self.assertEqual(invoker.incompatible_candidates(), ())

    def test_an_explicit_override_wins_without_probing(self):
        """A pinned path is trusted even if its dialect cannot be sniffed."""
        odd = make_binary(self.root / "pinned", INCOMPATIBLE)
        settings.minipro_path = str(odd)
        invoker.reset_minipro_cache()

        self.assertEqual(invoker.find_minipro(), str(odd))

    def test_an_override_pointing_nowhere_resolves_to_nothing(self):
        settings.minipro_path = str(self.root / "absent" / "minipro")
        invoker.reset_minipro_cache()

        self.assertIsNone(invoker.find_minipro())

    def test_resolution_is_cached_then_re_probed_after_reset(self):
        good = make_binary(self.root / "a", COMPATIBLE)
        os.environ["PATH"] = str(self.root / "a")
        invoker.reset_minipro_cache()
        self.assertEqual(invoker.find_minipro(), str(good))

        # Changing PATH alone must not move the resolved binary...
        other = make_binary(self.root / "b", COMPATIBLE)
        os.environ["PATH"] = str(self.root / "b")
        self.assertEqual(invoker.find_minipro(), str(good))

        # ...until the cache is dropped, which is what the refresh button does.
        invoker.reset_minipro_cache()
        self.assertEqual(invoker.find_minipro(), str(other))


if __name__ == "__main__":
    unittest.main()
