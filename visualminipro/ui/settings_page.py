"""Settings page.

Port of MiniproUI/SettingsView.swift and FavoriteChipsView.swift
(Visual Minipro 1.5.8). UserDefaults is replaced by the JSON-backed Settings.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..i18n import LANGUAGES, _
from ..minipro import find_minipro, incompatible_candidates, reset_minipro_cache
from ..utils import (
    database_summary,
    find_database,
    legacy_infoic_available,
    logicic_path,
    settings,
)
from ..utils.paths import config_dir, data_dir
from .model import MiniproModel
from .widgets import TabHeader, property_row


class SettingsPage(Gtk.Box):
    def __init__(self, model: MiniproModel, window: Gtk.Window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._model = model
        self._window = window
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.append(TabHeader(_("Settings"), "preferences-system-symbolic"))

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        scroller = Gtk.ScrolledWindow(child=content, vexpand=True)
        self.append(scroller)

        language_group = Adw.PreferencesGroup()
        selector = Adw.ComboRow(
            title=_("Language"),
            subtitle=_("Changes take effect when you restart the application."),
            model=Gtk.StringList.new([_("System default"), "English", "Español"]),
            selected=LANGUAGES.index(settings.language),
        )
        selector.connect("notify::selected", self._on_language_changed)
        language_group.add(selector)
        content.append(language_group)
        content.append(self._build_favorites_group())
        content.append(self._build_minipro_group())
        content.append(self._build_mame_group())
        content.append(self._build_compatibility_group())
        content.append(self._build_diagnostics_group())
        self._locations_group = self._build_locations_group()
        content.append(self._locations_group)

    def _on_language_changed(self, row: Adw.ComboRow, _param) -> None:
        settings.language = LANGUAGES[row.get_selected()]

    def _build_minipro_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title=_("minipro binary"),
            description=(
                _("The command-line tool this application drives. Leave unset to use the "
                "first compatible 'minipro' on PATH.")
            ),
        )

        self._minipro_row = Adw.ActionRow(title=_("Resolved binary"))
        self._minipro_row.set_subtitle_lines(0)

        choose_button = Gtk.Button(label=_("Select…"), valign=Gtk.Align.CENTER)
        choose_button.connect("clicked", self._on_choose_minipro)
        self._minipro_row.add_suffix(choose_button)

        reset_button = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER)
        reset_button.set_tooltip_text(_("Clear the configured path and search PATH again"))
        reset_button.add_css_class("flat")
        reset_button.connect("clicked", self._on_reset_minipro)
        self._minipro_row.add_suffix(reset_button)
        group.add(self._minipro_row)

        # Only shown when something named minipro was found but rejected.
        self._minipro_warning_row = Adw.ActionRow(title="")
        self._minipro_warning_row.set_title_lines(0)
        warning_icon = Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
        warning_icon.add_css_class("warning")
        self._minipro_warning_row.add_prefix(warning_icon)
        group.add(self._minipro_warning_row)

        self._update_minipro_rows()
        return group

    def _update_minipro_rows(self) -> None:
        resolved = find_minipro()
        override = settings.minipro_path
        if resolved is None:
            self._minipro_row.set_subtitle(
                _("Not usable: {path}").format(path=override) if override
                else _("No compatible minipro found on PATH")
            )
        else:
            suffix = _(" (set explicitly)") if override else _(" (found on PATH)")
            self._minipro_row.set_subtitle(f"{resolved}{suffix}")

        rejected = incompatible_candidates()
        if rejected:
            self._minipro_warning_row.set_title(
                _("Ignored, incompatible command-line dialect: ") + ", ".join(rejected)
            )
            self._minipro_warning_row.set_visible(True)
        else:
            self._minipro_warning_row.set_visible(False)

    def _on_choose_minipro(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title=_("Select the minipro executable"))

        def on_open(source, result):
            try:
                gfile = source.open_finish(result)
            except GLib.Error:
                return
            settings.minipro_path = gfile.get_path()
            reset_minipro_cache()
            self._update_minipro_rows()
            self._refresh_locations()

        dialog.open(self._window, None, on_open)

    def _on_reset_minipro(self, _button: Gtk.Button) -> None:
        settings.minipro_path = ""
        reset_minipro_cache()
        self._update_minipro_rows()
        self._refresh_locations()

    def _refresh_locations(self) -> None:
        """The Locations group caches paths, so rebuild it after a change."""
        if getattr(self, "_locations_group", None) is None:
            return
        parent = self._locations_group.get_parent()
        if parent is None:
            return
        replacement = self._build_locations_group()
        parent.remove(self._locations_group)
        parent.append(replacement)
        self._locations_group = replacement

    def _build_mame_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title=_("MAME ROM Database"),
            description=(
                _("After every chip read or file open, the buffer's SHA1 is looked up in "
                "this database to identify known arcade ROMs. It comes from the "
                "MAME-Embedded-Database project.")
            ),
        )

        detected = find_database(settings.mame_database_path)
        self._mame_row = Adw.ActionRow(title=_("Database file"))
        self._mame_row.set_subtitle_lines(0)
        self._update_mame_row(detected)

        choose_button = Gtk.Button(label=_("Select…"), valign=Gtk.Align.CENTER)
        choose_button.connect("clicked", self._on_choose_mame_database)
        self._mame_row.add_suffix(choose_button)

        reset_button = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER)
        reset_button.set_tooltip_text(_("Clear the configured path and auto-detect again"))
        reset_button.add_css_class("flat")
        reset_button.connect("clicked", self._on_reset_mame_database)
        self._mame_row.add_suffix(reset_button)

        group.add(self._mame_row)
        return group

    def _update_mame_row(self, database_path) -> None:
        if database_path is None:
            configured = settings.mame_database_path
            self._mame_row.set_subtitle(
                _("Not found at {path}").format(path=configured) if configured
                else _("Not found — searched data/, ~/MAME-Embedded-Database/ and "
                     "minipro's share directory")
            )
            return
        try:
            summary = database_summary(database_path)
            self._mame_row.set_subtitle(f"{database_path}\n{summary}")
        except Exception:  # noqa: BLE001
            self._mame_row.set_subtitle(str(database_path))

    def _on_choose_mame_database(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title=_("Select the MAME ROM database"))
        file_filter = Gtk.FileFilter()
        file_filter.set_name(_("SQLite database (*.db)"))
        file_filter.add_pattern("*.db")
        dialog.set_default_filter(file_filter)

        def on_open(source, result):
            try:
                gfile = source.open_finish(result)
            except GLib.Error:
                return
            settings.mame_database_path = gfile.get_path()
            self._update_mame_row(find_database(settings.mame_database_path))

        dialog.open(self._window, None, on_open)

    def _on_reset_mame_database(self, _button: Gtk.Button) -> None:
        settings.mame_database_path = ""
        self._update_mame_row(find_database(""))

    def _build_favorites_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title=_("Favorite Chips"),
            description=(
                _("Substrings matched against chip names. When the Chip Programming list has "
                "'Favorites only' enabled, it shows just these — unless nothing matches, in "
                "which case the full list is shown.")
            ),
        )

        self._favorites_rows_container = Adw.PreferencesGroup()

        entry_row = Adw.EntryRow(title=_("Add a chip name or substring"))
        add_button = Gtk.Button(label=_("Add"), valign=Gtk.Align.CENTER)
        add_button.add_css_class("suggested-action")
        entry_row.add_suffix(add_button)

        def add_favorite(*_args):
            text = entry_row.get_text().strip()
            if not text:
                return
            favorites = settings.favorite_chips
            if text not in favorites:
                settings.favorite_chips = favorites + [text]
                self._rebuild_favorites()
            entry_row.set_text("")

        add_button.connect("clicked", add_favorite)
        entry_row.connect("entry-activated", add_favorite)
        group.add(entry_row)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(group)
        box.append(self._favorites_rows_container)
        self._rebuild_favorites()
        return box

    def _rebuild_favorites(self) -> None:
        container = self._favorites_rows_container
        child = container.get_first_child()
        # Adw.PreferencesGroup wraps its rows; rebuild by removing known rows.
        for row in getattr(self, "_favorite_rows", []):
            container.remove(row)
        self._favorite_rows = []

        for chip in settings.favorite_chips:
            row = Adw.ActionRow(title=chip)
            remove_button = Gtk.Button(
                icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER
            )
            remove_button.add_css_class("flat")
            remove_button.set_tooltip_text(_("Remove"))

            def remove(_button, value=chip):
                settings.favorite_chips = [c for c in settings.favorite_chips if c != value]
                self._rebuild_favorites()

            remove_button.connect("clicked", remove)
            row.add_suffix(remove_button)
            container.add(row)
            self._favorite_rows.append(row)

        if not settings.favorite_chips:
            row = Adw.ActionRow(title=_("No favorites yet"))
            row.set_sensitive(False)
            container.add(row)
            self._favorite_rows.append(row)

    def _build_compatibility_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title=_("Compatibility"))
        row = Adw.SwitchRow(
            title=_("Use legacy InfoIC database"),
            subtitle=_("The T76 always uses the current database."),
            active=settings.use_legacy_infoic,
        )
        if not legacy_infoic_available():
            row.set_sensitive(False)
            row.set_subtitle(
                _("No infoic_0.7.4.xml found in minipro's share directory, so the current "
                "database is always used.")
            )

        def toggled(switch_row, _param):
            settings.use_legacy_infoic = switch_row.get_active()

        row.connect("notify::active", toggled)
        group.add(row)
        return group

    def _build_diagnostics_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title=_("Diagnostics"))
        row = Adw.SwitchRow(
            title=_("Enable libusb debug logging"),
            subtitle=_("Sets LIBUSB_DEBUG=4 for minipro; output goes to the application log."),
            active=settings.libusb_debug_logging,
        )

        def toggled(switch_row, _param):
            settings.libusb_debug_logging = switch_row.get_active()

        row.connect("notify::active", toggled)
        group.add(row)
        return group

    def _build_locations_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title=_("Locations"),
            description=_("Where this build looks for its tools and data on Debian."),
        )
        group.add(property_row(_("minipro binary"), find_minipro() or _("not found")))
        group.add(property_row(_("InfoIC database"), str(self._model.infoic_path() or _("not found"))))
        group.add(property_row(_("Logic IC database"), str(logicic_path() or _("not found"))))
        group.add(property_row(_("Algorithms"), str(data_dir())))
        group.add(property_row(_("Settings file"), str(config_dir() / "settings.json")))
        group.add(
            property_row(
                _("MAME database"), str(find_database(settings.mame_database_path) or _("not found"))
            )
        )
        return group
