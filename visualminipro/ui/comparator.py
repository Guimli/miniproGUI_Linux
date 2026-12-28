"""Comparación y adquisición independientes del búfer de programación."""

from __future__ import annotations

import re
from itertools import combinations
from pathlib import Path
from threading import Event

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk, Pango

from ..acquisition import acquire
from ..comparator import compare
from ..i18n import _
from ..minipro.processors.app_info import APP_VERSION
from ..utils import algorithm_xml_path_if_needed
from .hex_view import BYTES_PER_ROW
from .tasks import on_main_thread, run_async
from .widgets import TabHeader

_ROWS = 16


def hex_columns(left: bytes, right: bytes, base: int, selected: int | None) -> list[str]:
    """Ambos lados comparten filas. El subrayado distingue cambios sin color."""
    columns = [[], [], []]
    for start in range(0, max(len(left), len(right)), BYTES_PER_ROW):
        columns[0].append(f"{base + start:08X}")
        a, b = left[start:start + BYTES_PER_ROW], right[start:start + BYTES_PER_ROW]
        for col, data in enumerate((a, b), 1):
            cells = []
            for i in range(max(len(a), len(b))):
                value = f"{data[i]:02X}" if i < len(data) else "--"
                if a[i:i+1] != b[i:i+1]:
                    color = "#1557a0" if base + start + i == selected else "#923518"
                    value = f'<span background="{color}" foreground="white"><u>{value}</u></span>'
                cells.append(value)
            columns[col].append(" ".join(cells))
    return ["\n".join(lines) for lines in columns]


def _button(box, label, action):
    button = Gtk.Button(label=label)
    button.connect("clicked", lambda _button: action())
    box.append(button)
    return button


class ComparatorPage(Gtk.ScrolledWindow):
    """Una sola tarea activa. El cierre espera a que el trabajador libere los recursos."""

    def __init__(self, model, window):
        super().__init__()
        self.model = model
        self.window = window
        self.cancel = None
        self.result = self.diff = None
        self.paths = [None, None]
        self.capture = None
        self.selected = None
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                           margin_start=16, margin_end=16, margin_top=12, margin_bottom=12)
        self.set_child(self.box)
        self.box.append(TabHeader(_("Firmware Comparator"), "view-dual-symbolic"))
        self.files = self._row()
        self.names = []
        for i in range(2):
            _button(self.files, _("Open A…") if i == 0 else _("Open B…"),
                    lambda i=i: self._choose("open", lambda p: self._select(i, p)))
            name = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.MIDDLE,
                             max_width_chars=24, label=_("No file"))
            self.files.append(name)
            self.names.append(name)
        self.compare_button = _button(self.files, _("Compare"), self._compare_files)
        self.compare_button.add_css_class("suggested-action")
        self.compare_button.set_sensitive(False)

        self.hardware = self._row()
        self.chip = Gtk.Label(hexpand=True, xalign=0, wrap=True)
        self.hardware.append(self.chip)
        self.hardware.append(Gtk.Label(label=_("Readings")))
        self.count = Gtk.DropDown.new_from_strings([str(n) for n in range(2, 11)])
        self.count.set_selected(1)
        self.hardware.append(self.count)
        self.read_button = _button(self.hardware, _("Read to folder…"), self._read)
        self.connect("map", self.sync_chip)
        model.connect("programmer-changed", self.sync_chip)
        model.connect("chip-changed", self.sync_chip)
        self.sync_chip()

        actions = self._row()
        self.progress = Gtk.ProgressBar(hexpand=True, show_text=True)
        actions.append(self.progress)
        self.review = _button(actions, _("Review readings"), lambda: self._compare(self.capture.paths))
        self.stop = _button(actions, _("Cancel"), self.request_stop)
        self.export = _button(actions, _("Export JSON…"), self._save)
        self.stop.set_sensitive(False)
        self.export.set_sensitive(False)
        self.status = self._label()
        self.summary = self._label()
        self.navigation = self._row()
        self.pair = Gtk.DropDown()
        self.pair_handler = self.pair.connect("notify::selected", self._change_pair)
        self.navigation.append(self.pair)
        self.blocks = Gtk.CheckButton(label=_("Blocks"))
        self.blocks.connect("toggled", lambda _b: self._jump(0))
        self.navigation.append(self.blocks)
        self.previous = _button(self.navigation, _("Previous"), lambda: self._jump(self.index - 1))
        self.next = _button(self.navigation, _("Next"), lambda: self._jump(self.index + 1))
        self.location = Gtk.Label(selectable=True)
        self.navigation.append(self.location)
        self.hashes = [self._label(), self._label()]
        self.view = self._row()
        self.columns = []
        for i in range(3):
            column = Gtk.Label(xalign=0, yalign=0, selectable=True, hexpand=i > 0)
            column.add_css_class("monospace")
            self.view.append(column)
            self.columns.append(column)
        self.scroll = Gtk.Adjustment(step_increment=1, page_increment=_ROWS, page_size=_ROWS)
        self.scroll.connect("value-changed", self._render)
        self.view.append(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.scroll))
        wheel = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        wheel.connect("scroll", self._wheel)
        self.view.add_controller(wheel)
        self.legend = self._label()
        self.legend.set_text(_("Underlined bytes differ. Blue marks the current offset. -- means absent."))
        self._clear()

    def _row(self):
        row = Gtk.Box(spacing=8)
        self.box.append(row)
        return row

    def _label(self):
        label = Gtk.Label(xalign=0, wrap=True, selectable=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.box.append(label)
        return label

    def sync_chip(self, *_args):
        device = self.model.device_details
        ready = bool(device and device.name not in ("", "(None)") and not device.is_logic_chip
                     and self.model.programmer_info)
        self.chip.set_text(_("Read only · {chip}").format(chip=device.name) if ready
                           else _("Select a memory in Chip Programming to take readings."))
        self.read_button.set_sensitive(ready)

    def _clear(self):
        if self.result:
            self.result.close()
        self.result = self.diff = None
        self.capture = None
        self.review.set_visible(False)
        self.summary.set_text("")
        self.status.set_text("")
        self.export.set_sensitive(False)
        self.navigation.set_visible(False)
        self._hide_pair()

    def _hide_pair(self):
        self.diff = None
        self.view.set_visible(False)
        self.legend.set_visible(False)
        self.location.set_text("")
        for label in self.hashes:
            label.set_text("")
        for control in (self.previous, self.next, self.blocks):
            control.set_sensitive(False)

    def _choose(self, action, callback):
        titles = {"open": _("Open binary file"), "save": _("Export JSON report"),
                  "select_folder": _("Choose a folder for the original readings")}
        dialog = Gtk.FileDialog(title=titles[action])
        if action == "save":
            dialog.set_initial_name("comparison.json")

        def done(source, result):
            try:
                path = getattr(source, action + "_finish")(result).get_path()
                if not path:
                    raise ValueError(_("Choose a local file or folder."))
                callback(Path(path))
            except GLib.Error as exc:
                if not exc.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    self.status.set_text(str(exc))
            except (OSError, ValueError) as exc:
                self.status.set_text(str(exc))

        getattr(dialog, action)(self.window, None, done)

    def _select(self, side, path):
        if not path.is_file():
            raise ValueError(_("Select a regular binary file"))
        self._clear()
        self.paths[side] = path
        self.names[side].set_text(path.name)
        self.names[side].set_tooltip_text(str(path))
        self.compare_button.set_sensitive(all(self.paths))

    def request_stop(self):
        if self.cancel is not None:
            self.cancel.set()
            self.stop.set_sensitive(False)
            self.progress.set_text(_("Stopping after the active operation…"))
            return True
        self._clear()
        return False

    def _run(self, title, worker, done, hardware=False):
        token = self.cancel = Event()
        self.progress.set_fraction(0)
        self.progress.set_text(title)
        self.review.set_sensitive(False)
        self.view.set_sensitive(False)
        self.status.set_text("")
        self.stop.set_sensitive(True)
        self.export.set_sensitive(False)
        for group in (self.files, self.hardware, self.navigation):
            group.set_sensitive(False)
        if hardware:
            self.window.set_programmer_busy(True)

        def update(pct, text):
            if self.cancel is token and not token.is_set():
                self.progress.set_fraction(pct / 100)
                self.progress.set_text(text or title)

        def progress(pct, text=None):
            on_main_thread(update, pct, text)

        def finish():
            self.cancel = None
            self.stop.set_sensitive(False)
            self.review.set_sensitive(True)
            self.view.set_sensitive(True)
            self.progress.set_text("")
            self.progress.set_fraction(0)
            for group in (self.files, self.hardware, self.navigation):
                group.set_sensitive(True)
            if hardware:
                self.window.set_programmer_busy(False)
            self.export.set_sensitive(self.result is not None)

        def failed(exc):
            finish()
            self.status.set_text(_("Cancelled") if isinstance(exc, InterruptedError) else str(exc))

        def success(value):
            finish()
            done(value)

        run_async(lambda: worker(token, progress), success, failed)

    def _compare_files(self):
        self._clear()
        self._compare(self.paths)

    def _read(self):
        details = self.model.device_details
        info = self.model.programmer_info
        infoic = self.model.infoic_path()
        algorithms = algorithm_xml_path_if_needed(info)
        if not infoic or (info.model.is_algo_based and not algorithms):
            self.status.set_text(_("Missing chip database or programming algorithms."))
            return
        expected = None
        for item in details.device_info:
            if item.key == "Memory" and (match := re.fullmatch(r"(\d+) Bytes?", item.value)):
                expected = int(match[1])
        count = self.count.get_selected() + 2

        def start(folder):
            self._clear()

            def worker(token, progress):
                def reading(i, pct):
                    progress(pct, _("Reading {i} of {n}").format(i=i, n=count))
                return acquire(folder, count, details.name, info, infoic, algorithms,
                               expected, token, reading)

            self._run(_("Reading…"), worker, self._acquired, hardware=True)

        self._choose("select_folder", start)

    def _acquired(self, capture):
        self.capture = capture
        self.summary.set_text(_("Original readings: {folder}").format(folder=capture.folder))
        self.review.set_visible(True)
        if capture.state == "cancelled":
            self.status.set_text(_("Cancelled"))
        else:
            self._compare(capture.paths)

    def _compare(self, paths):
        def work(token, progress):
            result = compare(paths, token, progress)
            if self.capture:
                hashes = [item["sha256"] for item in self.capture.metadata["readings"]]
                if [s.sha256 for s in result.sources] != hashes:
                    result.close()
                    raise OSError(_("Source changed. Compare again."))
            return result

        self._run(_("Comparing…"), work, self._show_result)

    def _show_result(self, result):
        self.review.set_visible(False)
        self.result = result
        self.export.set_sensitive(True)
        n = len(result.sources)
        lines = []
        if self.capture:
            data = self.capture.metadata
            state = {"failed": self.capture.error, "cancelled": _("Cancelled"),
                     "complete": _("Acquisition finished")}[self.capture.state]
            lines.append(_("{state} · {n}/{total} · {folder}").format(
                state=state, n=n, total=data["requested"], folder=self.capture.folder))
            if data["expected_bytes"] is None:
                lines.append(_("Expected length unknown."))
        if result.variable_count:
            lines.append(_("Variable offsets: {count}").format(count=result.variable_count))
        if result.hash_conflict:
            lines.append(_("Hash and byte comparison disagree. Check the sources."))
        elif n < 2 or (self.capture and self.capture.state != "complete"):
            lines.append(_("Incomplete series. Insufficient evidence for a global verdict."))
        elif not any(s.size for s in result.sources):
            lines.append(_("No data in either file."))
        elif not result.variable_count:
            lines.append(_("No differences found."))
        if self.capture:
            lines.append(_("Matching readings do not prove that the original firmware is correct."))
        self.summary.set_text("\n".join(lines))
        if n == 1:
            self._hash(0, result.sources[0])
        if n < 2:
            return
        self.indices = list(combinations(range(n), 2))
        self.navigation.set_visible(True)
        with self.pair.handler_block(self.pair_handler):
            self.pair.set_model(Gtk.StringList.new([f"{i+1} ↔ {j+1}" for i, j in self.indices]))
            self.pair.set_selected(0)
        self._change_pair(self.pair, None)

    def _hash(self, side, source):
        self.hashes[side].set_text(
            _("{name} · {size} bytes · SHA-256 {digest}").format(
                name=source.path.name, size=source.size, digest=source.sha256))

    def _change_pair(self, dropdown, _param):
        index = dropdown.get_selected()
        if index == Gtk.INVALID_LIST_POSITION or self.result is None:
            return
        self._hide_pair()
        self.status.set_text("")
        i, j = self.indices[index]
        self.sides = (self.result.sources[i], self.result.sources[j])
        for side, source in enumerate(self.sides):
            self._hash(side, source)
        if i == 0:
            self._show_pair(self.result.pairs[j - 1])
        else:
            self._run(_("Comparing…"), lambda token, progress: self.result.pair(i, j, token),
                      self._show_pair)

    def _show_pair(self, diff):
        self.diff = diff
        self.view.set_visible(True)
        self.legend.set_visible(True)
        self.blocks.set_sensitive(bool(diff.count))
        rows = (max(s.size for s in self.sides) + BYTES_PER_ROW - 1) // BYTES_PER_ROW
        self.scroll.configure(0, 0, max(_ROWS, rows), 1, _ROWS, _ROWS)
        self._jump(0)

    def _jump(self, index):
        if self.diff is None:
            return
        self.index = index
        block = self.blocks.get_active()
        total = self.diff.blocks if block else self.diff.count
        self.previous.set_sensitive(index > 0)
        self.next.set_sensitive(index + 1 < total)
        self.selected = self.diff.offset(index, block) if total else None
        position = f"{index+1}/{total} · 0x{self.selected:08X}" if total else ""
        self.location.set_text(_("{bytes} differences · {blocks} blocks · {position}").format(
            bytes=self.diff.count, blocks=self.diff.blocks, position=position))
        self.scroll.set_value((self.selected or 0) // BYTES_PER_ROW)
        self._render()

    def _wheel(self, _controller, _dx, dy):
        self.scroll.set_value(self.scroll.get_value() + dy * 3)
        return True

    def _render(self, *_args):
        if self.diff is None or self.cancel is not None:
            return
        base = int(self.scroll.get_value()) * BYTES_PER_ROW
        try:
            left, right = (s.read(base, BYTES_PER_ROW * _ROWS) for s in self.sides)
        except OSError as exc:
            self._clear()
            self.status.set_text(str(exc))
            return
        for label, markup in zip(self.columns, hex_columns(left, right, base, self.selected)):
            label.set_markup(markup)

    def _save(self):
        def save(path):
            metadata = self.capture.metadata if self.capture else {"state": "complete"}
            metadata = dict(metadata, app_version=APP_VERSION)
            selected = (*self.indices[self.pair.get_selected()], self.diff) if self.diff else None
            self._run(_("Exporting…"),
                      lambda token, progress: self.result.export(path, metadata, token, selected),
                      lambda _value: self.status.set_text(_("Report saved to {path}").format(path=path)))
        self._choose("save", save)
