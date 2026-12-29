"""Banco manual de GTK para PA-11. Ejecutar con python3 -m tests.benchmark_comparator."""

import math
import resource
import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from visualminipro.ui.comparator import ComparatorPage, GLib, Gtk
from visualminipro.ui.model import MiniproModel
from visualminipro.minipro import DeviceDetails, MiniproAPI
from visualminipro.minipro.processors.utils import KeyValuePair
from gi.repository import Adw
from tests.test_acquisition import FAKE


def measure(page, title, action):
    start = time.monotonic()
    ticks = [start]

    def tick():
        ticks.append(time.monotonic())
        return True

    timer = GLib.timeout_add(50, tick)
    try:
        action()
        while page.cancel is not None:
            GLib.MainContext.default().iteration(True)
    finally:
        GLib.source_remove(timer)
    end = time.monotonic()
    ticks.append(end)
    lag = sorted(max(0, (b - a) * 1000 - 50) for a, b in zip(ticks, ticks[1:]))
    p95 = lag[math.ceil(.95 * len(lag)) - 1]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(f"{title} seconds={end-start:.2f} p95_ms={p95:.2f} max_ms={max(lag):.2f} "
          f"peak_KiB={rss}", flush=True)
    assert p95 <= 100 and max(lag) <= 500


def run(root):
    Adw.init()
    window = Gtk.Window(default_width=1100, default_height=760)
    window.set_programmer_busy = lambda busy: None
    model = MiniproModel()
    page = ComparatorPage(model, window)
    window.set_child(page)
    window.present()
    base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(f"baseline_KiB={base}", flush=True)
    a, b = root / "a.bin", root / "b.bin"
    for repeat in range(3):
        for kind, size, count in (("equal", 1 << 30, 0), ("last", 1 << 30, 1),
                                  ("alternating", 1 << 26, 1 << 25)):
            with a.open("wb") as left, b.open("wb") as right:
                left.truncate(size)
                right.truncate(size)
                if kind == "last":
                    right.seek(size - 1)
                    right.write(b"X")
                elif kind == "alternating":
                    for _ in range(64):
                        right.write(b"\0X" * (1 << 19))
            page._select(0, a)
            page._select(1, b)
            measure(page, kind, page._compare_files)
            assert page.diff.count == page.diff.blocks == count
            if count:
                page._jump(count - 1)
                assert page.selected == size - 1
            report = root / "result.json"
            with patch.object(page, "_choose", lambda action, callback: callback(report)):
                measure(page, "export-" + kind, page._save)
            assert report.stat().st_size > 0
            report.unlink()
            page._clear()

        binary = root / "minipro"
        binary.write_text(FAKE.replace("printf 'private-marker'", "head -c 67108864 /dev/zero"))
        binary.chmod(0o700)
        (root / "model").write_text("T48")
        with patch("visualminipro.minipro.invoker._resolved", (str(binary), ())), \
                patch.object(model, "infoic_path", return_value=a), \
                patch.object(page, "_choose", lambda action, callback: callback(root)):
            model.programmer_info = MiniproAPI.get_programmer_info()
            model.device_details = DeviceDetails("Test", [KeyValuePair("Memory", "67108864 Bytes")])
            for n in (2, 10):
                page.count.set_selected(n - 2)
                measure(page, f"capture-{n}", page._read)
                assert len(page.result.sources) == n and page.diff.count == 0
                folder = page.capture.folder
                page._clear()
                shutil.rmtree(folder)
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - base <= 256 * 1024
    window.destroy()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory))
