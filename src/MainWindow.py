#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Thu Jul 25 14:53:13 2024

@author: fatihaltun
"""
import json
import os
import signal
import subprocess
import time

import gi

gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, GObject, Gio, GLib, GdkPixbuf, Gdk
from UserSettings import UserSettings
from Utils import ErrorDialog
from Utils import PowerOffDialog

import locale
from locale import gettext as _

locale.bindtextdomain('eta-menu', '/usr/share/locale')
locale.textdomain('eta-menu')


class MainWindow(object):
    def __init__(self, application):
        self.Application = application

        self.main_window_ui_filename = os.path.dirname(os.path.abspath(__file__)) + "/../ui/MainWindow.glade"
        try:
            self.GtkBuilder = Gtk.Builder.new_from_file(self.main_window_ui_filename)
            self.GtkBuilder.connect_signals(self)
        except GObject.GError:
            print("Error reading GUI file: " + self.main_window_ui_filename)
            raise

        self.define_components()
        self.define_variables()

        self.ui_main_window.set_application(application)

        self.set_css()
        self.set_desktop_apps()
        # self.focus_search()
        self.unfocus_search()
        self.set_username()

        self.user_settings()

        self.set_apps_flowbox_ui()

        # self.control_display()

        self.create_user_pinned_apps_from_file()

        self.start_monitoring()

        self.ui_about_dialog.set_program_name(_("ETA Menu"))
        if self.ui_about_dialog.get_titlebar() is None:
            about_headerbar = Gtk.HeaderBar.new()
            about_headerbar.set_show_close_button(True)
            about_headerbar.set_title(_("About ETA Menu"))
            about_headerbar.pack_start(Gtk.Image.new_from_icon_name("eta-menu", Gtk.IconSize.LARGE_TOOLBAR))
            about_headerbar.show_all()
            self.ui_about_dialog.set_titlebar(about_headerbar)

        # Set version
        # If not getted from __version__ file then accept version in MainWindow.glade file
        try:
            version = open(os.path.dirname(os.path.abspath(__file__)) + "/__version__").readline()
            self.ui_about_dialog.set_version(version)
        except:
            pass

        def sighandler(signum, frame):
            if self.ui_about_dialog.is_visible():
                self.ui_about_dialog.hide()
            self.ui_main_window.get_application().quit()

        signal.signal(signal.SIGINT, sighandler)
        signal.signal(signal.SIGTERM, sighandler)

        if "tray" in self.Application.args.keys():
            self.ui_main_window.set_visible(False)
        else:
            self.ui_main_window.set_visible(True)
            self.ui_main_window.show_all()

        self.set_initial_hide_widgets()

    def define_components(self):
        self.ui_main_window = self.GtkBuilder.get_object("ui_main_window")
        self.ui_main_window.set_skip_taskbar_hint(True)
        self.ui_about_dialog = self.GtkBuilder.get_object("ui_about_dialog")
        self.ui_about_button = self.GtkBuilder.get_object("ui_about_button")
        self.ui_remove_app_button = self.GtkBuilder.get_object("ui_remove_app_button")

        self.ui_info_revealer = self.GtkBuilder.get_object("ui_info_revealer")
        self.ui_revealerinfo_label = self.GtkBuilder.get_object("ui_revealerinfo_label")

        self.ui_apps_searchentry = self.GtkBuilder.get_object("ui_apps_searchentry")
        self.ui_apps_scrolledwindow = self.GtkBuilder.get_object("ui_apps_scrolledwindow")
        self.ui_username_label = self.GtkBuilder.get_object("ui_username_label")

        self.ui_apps_popover = self.GtkBuilder.get_object("ui_apps_popover")
        self.ui_userpins_popover = self.GtkBuilder.get_object("ui_userpins_popover")

        self.ui_apps_flowbox = self.GtkBuilder.get_object("ui_apps_flowbox")
        self.ui_userpins_flowbox = self.GtkBuilder.get_object("ui_userpins_flowbox")

        self.ui_apps_flowbox.set_filter_func(self.apps_filter_function)

        self.ui_apps_flowbox.get_style_context().add_class("eta-menu-flowbox")
        self.ui_userpins_flowbox.get_style_context().add_class("eta-menu-flowbox")

        GLib.idle_add(self.ui_userpins_popover.set_visible, False)
        GLib.idle_add(self.ui_userpins_popover.set_relative_to, self.ui_userpins_flowbox)
        GLib.idle_add(self.ui_userpins_popover.popdown)

    def define_variables(self):
        self.trigger_in_progress = False
        self.monitoring_id = None
        self.right_clicked_app = None
        self.info_revealer_id = None

    def user_settings(self):
        self.UserSettings = UserSettings()
        self.UserSettings.create_default_config()
        self.UserSettings.read_config()

    def set_initial_hide_widgets(self):
        pardus_software_app = "tr.org.pardus.software.desktop"
        found = True
        try:
            Gio.DesktopAppInfo.new(pardus_software_app)
        except Exception as e:
            found = False
            print("{} not found. {}".format(pardus_software_app, e))
        self.ui_remove_app_button.set_visible(found)

    def set_apps_flowbox_ui(self):
        if self.UserSettings.config_window_remember_size:
            self.ui_apps_flowbox.set_min_children_per_line(1)
            self.ui_apps_flowbox.set_max_children_per_line(1000)
        else:
            self.ui_apps_flowbox.set_min_children_per_line(self.UserSettings.config_apps_count)
            self.ui_apps_flowbox.set_max_children_per_line(self.UserSettings.config_apps_count)

    def control_args(self):
        if "quit" in self.Application.args.keys():
            print("args: quit app")
            if self.ui_about_dialog.is_visible():
                self.ui_about_dialog.hide()
            self.ui_main_window.get_application().quit()
        elif "defaults" in self.Application.args.keys():
            print("args: restoring default settings")
            self.UserSettings.remove_user_config_dir()
            self.user_settings()
            self.set_apps_flowbox_ui()
            for row in self.ui_userpins_flowbox:
                GLib.idle_add(self.ui_userpins_flowbox.remove, row)
            GLib.idle_add(self.create_user_pinned_apps_from_file)
        elif "refresh" in self.Application.args.keys():
            print("args: refresh")
            self.user_settings()
            self.set_apps_flowbox_ui()
            self.set_initial_hide_widgets()
            for row in self.ui_userpins_flowbox:
                GLib.idle_add(self.ui_userpins_flowbox.remove, row)
            GLib.idle_add(self.create_user_pinned_apps_from_file)
            GLib.idle_add(self.set_desktop_apps)

    def _parse_cinnamon_panel_config(self, panels_enabled, enabled_applets, applet_uuid="menu@etap.org.tr"):
        """Resolve (monitor_index, panel_position, panel_side) for the panel hosting the menu applet."""
        target_panel_id = None
        panel_side = None

        for applet in enabled_applets or []:
            parts = applet.split(":")
            if len(parts) >= 4 and parts[3] == applet_uuid:
                panel_key = parts[0].strip()
                if panel_key.startswith("panel"):
                    target_panel_id = panel_key[len("panel"):]
                side = parts[1].strip().lower()
                if side in ("left", "right"):
                    panel_side = side
                break

        if target_panel_id is None:
            for applet in enabled_applets or []:
                if applet_uuid in applet:
                    parts = applet.split(":")
                    if len(parts) >= 3:
                        panel_key = parts[0].strip()
                        if panel_key.startswith("panel"):
                            target_panel_id = panel_key[len("panel"):]
                        side = parts[1].strip().lower()
                        if side in ("left", "right"):
                            panel_side = side
                    break

        selected_panel = None
        for entry in panels_enabled or []:
            parts = entry.split(":")
            if len(parts) < 3:
                continue
            if target_panel_id is not None and parts[0].strip() == target_panel_id:
                selected_panel = parts
                break

        if selected_panel is None and panels_enabled:
            parts = panels_enabled[0].split(":")
            if len(parts) >= 3:
                selected_panel = parts

        if selected_panel is None:
            return None, None, panel_side

        try:
            monitor_num = int(selected_panel[1].strip())
        except ValueError:
            monitor_num = None

        panel_position = selected_panel[2].strip().lower()
        if panel_position not in ("top", "bottom", "left", "right"):
            panel_position = None

        return monitor_num, panel_position, panel_side

    def _compute_target_position(self, workarea, geometry, window_width, window_height,
                                 panel_position, menu_panel_side):
        """Compute (target_x, target_y, gravity) anchored to the active panel edge."""
        if panel_position not in ("top", "bottom", "left", "right"):
            if workarea.y > geometry.y:
                panel_position = "top"
            elif (workarea.y + workarea.height) < (geometry.y + geometry.height):
                panel_position = "bottom"
            elif workarea.x > geometry.x:
                panel_position = "left"
            elif (workarea.x + workarea.width) < (geometry.x + geometry.width):
                panel_position = "right"
            else:
                panel_position = "bottom"

        align_right = (panel_position == "right") or (
            panel_position in ("top", "bottom") and menu_panel_side == "right"
        )
        align_top = (panel_position == "top") or (
            panel_position in ("left", "right") and menu_panel_side == "left"
        )

        if align_right:
            target_x = workarea.x + workarea.width - window_width
        else:
            target_x = workarea.x

        if align_top:
            target_y = workarea.y
        else:
            target_y = workarea.y + workarea.height - window_height

        target_x = max(workarea.x, target_x)
        target_y = max(workarea.y, target_y)

        if align_top and align_right:
            gravity = Gdk.Gravity.NORTH_EAST
        elif align_top:
            gravity = Gdk.Gravity.NORTH_WEST
        elif align_right:
            gravity = Gdk.Gravity.SOUTH_EAST
        else:
            gravity = Gdk.Gravity.SOUTH_WEST

        return target_x, target_y, gravity

    def _reposition_after_show(self, workarea, geometry, panel_position, menu_panel_side):
        self._reposition_idle_id = None
        if not self.ui_main_window.get_visible():
            return False
        alloc = self.ui_main_window.get_allocation()
        win_w = alloc.width
        win_h = alloc.height
        if win_w <= 1 or win_h <= 1:
            win_w, win_h = self.ui_main_window.get_size()
        target_x, target_y, gravity = self._compute_target_position(
            workarea, geometry, win_w, win_h, panel_position, menu_panel_side
        )
        self.ui_main_window.set_gravity(gravity)
        self.ui_main_window.move(target_x, target_y)
        return False

    def control_display(self):
        print("in control_display")
        try:
            def get_panel_info():
                display = Gdk.Display.get_default()
                n_monitors = display.get_n_monitors()
                primary = display.get_primary_monitor()

                # Map monitors to match Cinnamon's internal indexing model:
                # Index 0: Always the primary monitor
                # Index 1..N: Secondary monitors
                cinnamon_monitors = []
                if primary:
                    cinnamon_monitors.append(primary)
                for i in range(n_monitors):
                    mon = display.get_monitor(i)
                    if mon != primary:
                        cinnamon_monitors.append(mon)

                # Strategy 1: Detect monitor, panel position, and side from Cinnamon GSettings
                try:
                    schema_source = Gio.SettingsSchemaSource.get_default()
                    schema = schema_source.lookup("org.cinnamon", True) if schema_source else None

                    if schema is None:
                        raise Exception("Cinnamon settings schema is not installed")

                    settings = Gio.Settings.new_full(schema, None, None)
                    panels = settings.get_strv("panels-enabled")
                    applets = settings.get_strv("enabled-applets")

                    if not panels:
                        raise Exception("panels-enabled GSettings entry is empty")

                    monitor_num, panel_position, panel_side = self._parse_cinnamon_panel_config(
                        panels, applets
                    )

                    if monitor_num is None or monitor_num < 0 or monitor_num >= len(cinnamon_monitors):
                        raise Exception("Panel monitor index out of bounds: {}".format(monitor_num))

                    print(
                        "Cinnamon panel monitor found via GSettings (mapped index {}), position: {}, side: {}".format(
                            monitor_num, panel_position, panel_side
                        )
                    )

                    return cinnamon_monitors[monitor_num], panel_position, panel_side

                except Exception as e:
                    print("Cinnamon panel GSettings detection failed: {}".format(e))
                    print("Falling back to workarea detection")

                # Strategy 2: Fallback to physical workarea geometry check (all 4 edges)
                for mon in cinnamon_monitors:
                    geometry = mon.get_geometry()
                    workarea = mon.get_workarea()

                    if (workarea.x != geometry.x or
                            workarea.y != geometry.y or
                            workarea.width != geometry.width or
                            workarea.height != geometry.height):

                        panel_position = None
                        if workarea.y > geometry.y:
                            panel_position = "top"
                        elif (workarea.y + workarea.height) < (geometry.y + geometry.height):
                            panel_position = "bottom"
                        elif workarea.x > geometry.x:
                            panel_position = "left"
                        elif (workarea.x + workarea.width) < (geometry.x + geometry.width):
                            panel_position = "right"

                        print("Monitor with panel found via workarea detection: {}".format(panel_position))

                        return mon, panel_position, None

                # Strategy 3: Ultimate fallback to primary or default monitor
                if primary:
                    print("Fallback to primary monitor")
                    return primary, None, None

                print("Fallback to default monitor get_monitor(0)")
                return display.get_monitor(0), None, None

            monitor, panel_position, menu_panel_side = get_panel_info()

            geometry = monitor.get_geometry()
            workarea = monitor.get_workarea()
            w = geometry.width
            h = geometry.height

            width = int(w / 3)
            height = min(int(h / 1.4), workarea.height)

            if self.UserSettings.config_window_remember_size:
                if self.UserSettings.config_window_width == 0 and self.UserSettings.config_window_height == 0:
                    print("first run without config, so setting the window size as dynamically {} {}".format(width, height))
                    target_w, target_h = width, height
                    self.ui_main_window.resize(width, height)
                    self.UserSettings.write_config(window_width=width, window_height=height)
                    self.user_settings()
                else:
                    target_w = min(self.UserSettings.config_window_width, workarea.width)
                    target_h = min(self.UserSettings.config_window_height, workarea.height)
                    self.ui_main_window.resize(target_w, target_h)
            else:
                self.ui_main_window.resize(1, height)
                natural_size = self.ui_main_window.get_preferred_size()[1]
                target_w = min(max(natural_size.width, self.ui_main_window.get_size()[0]), workarea.width)
                target_h = min(max(natural_size.height, height), workarea.height)

            target_x, target_y, gravity = self._compute_target_position(
                workarea, geometry, target_w, target_h, panel_position, menu_panel_side
            )

            self.ui_main_window.set_gravity(gravity)
            self.ui_main_window.move(target_x, target_y)

            # Re-apply once after GTK finishes sizing/mapping so dynamic width/height
            # (especially when window_remember_size is False) never shifts the menu edge.
            pending_id = getattr(self, "_reposition_idle_id", None)
            if pending_id is not None:
                GLib.source_remove(pending_id)
            self._reposition_idle_id = GLib.idle_add(
                self._reposition_after_show, workarea, geometry, panel_position, menu_panel_side
            )

        except Exception as e:
            print("control_display: {}".format(e))

    def set_css(self):
        settings = Gtk.Settings.get_default()
        theme_name = "{}".format(settings.get_property('gtk-theme-name')).lower().strip()

        cssProvider = Gtk.CssProvider()
        if theme_name.startswith("pardus") or theme_name.startswith("adwaita"):
            cssProvider.load_from_path(os.path.dirname(os.path.abspath(__file__)) + "/../data/css/all.css")
        elif theme_name.startswith("adw-gtk3") or theme_name.startswith("eta"):
            cssProvider.load_from_path(os.path.dirname(os.path.abspath(__file__)) + "/../data/css/adw.css")
        else:
            cssProvider.load_from_path(os.path.dirname(os.path.abspath(__file__)) + "/../data/css/base.css")
        screen = Gdk.Screen.get_default()
        styleContext = Gtk.StyleContext()
        styleContext.add_provider_for_screen(screen, cssProvider, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    def set_username(self):
        username = GLib.get_user_name()
        user_real_name = GLib.get_real_name()

        if user_real_name == "" or user_real_name == "Unknown":
            user_real_name = username

        self.ui_username_label.set_markup("<b>{}</b>".format(user_real_name))
        self.ui_username_label.set_tooltip_text("{}".format(username))

    def reset_scroll(self):
        v_adj = self.ui_apps_scrolledwindow.get_vadjustment()
        v_adj.set_value(v_adj.get_lower())

    def focus_search(self):
        GLib.idle_add(self.ui_about_button.grab_focus)
        GLib.idle_add(self.ui_apps_searchentry.grab_focus)

    def unfocus_search(self):
        GLib.idle_add(self.ui_about_button.grab_focus)

    def start_monitoring(self):
        data_dirs = []

        system_dirs = GLib.get_system_data_dirs()
        user_dir = GLib.get_user_data_dir()

        for sys_dir in system_dirs:
            data_dirs.append(os.path.join(sys_dir, "applications"))
        data_dirs.append((os.path.join(user_dir, "applications")))

        data_dirs_with_subs = data_dirs

        for data_dir in data_dirs:
            sub_dirs = [x[0] for x in os.walk(data_dir)]
            for sub in sub_dirs:
                if sub not in data_dirs_with_subs:
                    data_dirs_with_subs.append(sub)

        self.gdir = {}
        count = 1
        for data_dir in data_dirs_with_subs:
            self.gdir["monitor-{}".format(count)] = Gio.file_new_for_path(data_dir).monitor_directory(0, None)
            self.gdir["monitor-{}".format(count)].connect('changed', self.on_app_info_changed)
            count += 1

        print("Monitoring: {}".format(data_dirs_with_subs))

    def on_app_info_changed(self, file_monitor, file, other_file, event_type):
        print("App Info Changed: {} {}".format(file.get_path(), event_type))

        if event_type in [Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.DELETED,
                          Gio.FileMonitorEvent.ATTRIBUTE_CHANGED]:
            if "{}".format(file.get_path()).endswith(".desktop"):
                print("App Info Trigger: {} {}".format(file.get_path(), event_type))
                if not self.trigger_in_progress:
                    self.trigger_in_progress = True
                    if self.monitoring_id is not None:
                        GLib.source_remove(self.monitoring_id)
                    self.monitoring_id = GLib.timeout_add_seconds(5, self.set_desktop_apps)

    def create_user_pinned_apps_from_file(self):
        user_pins = self.UserSettings.get_user_pins()
        if not user_pins:
            print("user pins empty")
            return
        for user_app_id in user_pins["apps"]:
            try:
                app = Gio.DesktopAppInfo.new(user_app_id)
            except Exception as e:
                print("{} {}".format(user_app_id, e))
                continue
            app_id = app.get_id()
            app_name = app.get_name()
            app_icon_name = "{}".format(app.get_string('Icon'))
            app_filename = app.get_filename()

            self.add_user_pinned_app_to_ui(app_id, app_name, app_icon_name, app_filename)

    def add_user_pinned_app_to_ui(self, app_id, app_name, app_icon_name, app_filename):
        try:
            if os.path.isfile(app_icon_name):
                px = GdkPixbuf.Pixbuf.new_from_file_at_size(app_icon_name, 48, 48)
                icon = Gtk.Image.new()
                icon.set_from_pixbuf(px)
            else:
                icon = Gtk.Image.new_from_icon_name(app_icon_name, Gtk.IconSize.BUTTON)
        except Exception as e:
            icon = Gtk.Image.new_from_icon_name("image-missing-symbolic", Gtk.IconSize.BUTTON)
            print("Exception on add_user_pinned_app_to_ui: {}, app: {} {}".format(e, app_id, app_icon_name))
        icon.set_pixel_size(48)

        box = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 0)
        box.pack_start(icon, False, True, 0)

        listbox = Gtk.ListBox.new()
        listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        listbox.connect("button-release-event", self.on_userpins_listbox_released, listbox)
        listbox.name = {"id": app_id, "name": app_name, "icon_name": app_icon_name,
                        "filename": app_filename}
        listbox.get_style_context().add_class("eta-menu-listbox")
        GLib.idle_add(listbox.add, box)

        GLib.idle_add(self.ui_userpins_flowbox.insert, listbox, GLib.PRIORITY_DEFAULT_IDLE)
        GLib.idle_add(self.ui_userpins_flowbox.show_all)

    def get_desktop_apps(self):
        apps = []
        for app in Gio.DesktopAppInfo.get_all():

            app_id = app.get_id()
            app_name = app.get_name()
            executable = app.get_executable()
            # nodisplay = app.get_nodisplay()
            should_show = app.should_show()
            icon_name = "{}".format(app.get_string('Icon'))
            description = app.get_description() or app.get_generic_name() or app.get_name()
            filename = app.get_filename()
            keywords = " ".join(app.get_keywords())
            categories = app.get_categories() if app.get_categories() else ""
            if executable and should_show:
                apps.append(
                    {"id": app_id, "name": app_name, "icon_name": icon_name, "description": description,
                     "filename": filename, "keywords": keywords, "executable": executable,
                     "categories": categories})

        apps = sorted(dict((v['name'], v) for v in apps).values(), key=lambda x: locale.strxfrm(x["name"]))
        return apps

    def set_desktop_apps(self):
        print("in set_desktop_apps")
        desktop_apps = self.get_desktop_apps()
        for row in self.ui_apps_flowbox:
            GLib.idle_add(self.ui_apps_flowbox.remove, row)

        for desktop_app in desktop_apps:

            app_name = desktop_app["name"]
            try:
                if os.path.isfile(desktop_app["icon_name"]):
                    px = GdkPixbuf.Pixbuf.new_from_file_at_size(desktop_app["icon_name"], 64, 64)
                    icon = Gtk.Image.new()
                    icon.set_from_pixbuf(px)
                else:
                    icon = Gtk.Image.new_from_icon_name(desktop_app["icon_name"], Gtk.IconSize.BUTTON)
            except Exception as e:
                icon = Gtk.Image.new_from_icon_name("image-missing-symbolic", Gtk.IconSize.BUTTON)
                print("Exception on set_desktop_apps: {}, app: {}".format(e, desktop_app))
            icon.set_pixel_size(64)

            label = Gtk.Label.new()
            label.set_text(app_name)
            label.set_line_wrap(True)
            label.set_justify(Gtk.Justification.CENTER)
            label.set_max_width_chars(10)

            box = Gtk.Box.new(Gtk.Orientation.VERTICAL, 5)
            box.pack_start(icon, False, True, 0)
            box.pack_start(label, False, True, 0)

            listbox = Gtk.ListBox.new()
            listbox.set_selection_mode(Gtk.SelectionMode.NONE)
            listbox.connect("button-release-event", self.on_apps_listbox_released, listbox)
            listbox.name = {"id": desktop_app["id"], "name": desktop_app["name"], "icon_name": desktop_app["icon_name"],
                            "filename": desktop_app["filename"],
                            "description": desktop_app["description"],
                            "keywords": desktop_app["keywords"],
                            "executable": desktop_app["executable"],
                            "categories": desktop_app["categories"]}
            listbox.get_style_context().add_class("eta-menu-listbox")
            GLib.idle_add(listbox.add, box)

            GLib.idle_add(self.ui_apps_flowbox.insert, listbox, GLib.PRIORITY_DEFAULT_IDLE)

        GLib.idle_add(self.ui_apps_flowbox.show_all)

        self.trigger_in_progress = False
        if self.monitoring_id is not None:
            GLib.source_remove(self.monitoring_id)
            self.monitoring_id = None

    def on_apps_listbox_released(self, widget, event, listbox):
        # if event.button == 1:
        #     print(f"Sol tıklandı: {listbox.name}")
        #     GLib.idle_add(self.ui_apps_flowbox.unselect_all)
        #     self.ui_main_window.hide()
        #     Gio.DesktopAppInfo.new(listbox.name["id"]).launch([], None)
        if event.button == 3:
            print(f"Right clicked: {listbox.name}")
            self.right_clicked_app = listbox.name
            self.ui_apps_flowbox.select_child(listbox.get_parent())
            self.ui_apps_popover.set_relative_to(listbox)
            self.ui_apps_popover.popup()

    def on_ui_apps_flowbox_child_activated(self, flowbox, child):
        print(f"Left clicked: {child.get_children()[0].name}")
        GLib.idle_add(self.ui_apps_flowbox.unselect_all)
        self.ui_main_window.hide()
        Gio.DesktopAppInfo.new(child.get_children()[0].name["id"]).launch([], None)

    def set_autostart(self):
        self.UserSettings.set_autostart(self.UserSettings.config_autostart)

    def apps_filter_function(self, row):
        search = self.ui_apps_searchentry.get_text().lower()
        app = row.get_children()[0].name
        if (search in app["name"].lower() or search in app["description"].lower()
                or search in app["executable"].lower() or search in app["categories"].lower()
                or search in app["keywords"].lower()):
            return True

    def close_info_revealer(self):
        if self.ui_info_revealer.get_reveal_child():
            self.ui_info_revealer.set_reveal_child(False)
        if self.info_revealer_id is not None:
            GLib.source_remove(self.info_revealer_id)
            self.info_revealer_id = None

    def on_ui_add_to_userpins_button_clicked(self, button):
        for row in self.ui_userpins_flowbox:
            if self.right_clicked_app["id"] == row.get_children()[0].name["id"]:
                print("{} already in pinned apps".format(self.right_clicked_app["id"]))
                self.ui_apps_popover.popdown()
                self.ui_apps_flowbox.unselect_all()
                self.ui_info_revealer.set_reveal_child(True)
                self.ui_revealerinfo_label.set_label(_("{} already in favorite apps.").format(self.right_clicked_app["name"]))
                self.info_revealer_id = GLib.timeout_add_seconds(3, self.close_info_revealer)
                return

        self.add_user_pinned_app_to_ui(self.right_clicked_app["id"], self.right_clicked_app["name"],
                                       self.right_clicked_app["icon_name"], self.right_clicked_app["filename"])

        self.UserSettings.add_user_pinned_app(self.right_clicked_app["id"])

        self.ui_apps_popover.popdown()
        self.ui_apps_flowbox.unselect_all()

    def on_userpins_listbox_released(self, widget, event, listbox):
        # if event.button == 1:
        #     print(f"Sol tıklandı: {listbox.name}")
        #     GLib.idle_add(self.ui_userpins_flowbox.unselect_all)
        #     self.ui_main_window.hide()
        #     Gio.DesktopAppInfo.new(listbox.name["id"]).launch([], None)
        if event.button == 3:
            print(f"Right clicked: {listbox.name}")
            GLib.idle_add(self.ui_userpins_flowbox.select_child, listbox.get_parent())
            GLib.idle_add(self.ui_userpins_popover.set_visible, True)
            GLib.idle_add(self.ui_userpins_popover.set_relative_to, listbox)
            GLib.idle_add(self.ui_userpins_popover.popup)

    def on_ui_userpins_flowbox_child_activated(self, flowbox, child):
        print(f"Left clicked: {child.get_children()[0].name}")
        GLib.idle_add(self.ui_userpins_flowbox.unselect_all)
        self.ui_main_window.hide()
        Gio.DesktopAppInfo.new(child.get_children()[0].name["id"]).launch([], None)

    def on_ui_remove_from_userpins_button_clicked(self, button):
        app_id = self.ui_userpins_flowbox.get_selected_children()[0].get_children()[0].name["id"]
        self.UserSettings.remove_user_pinned_app(app_id)
        self.ui_userpins_flowbox.remove(self.ui_userpins_flowbox.get_selected_children()[0])

    def on_ui_moveup_userpin_button_clicked(self, button):
        app_id = self.ui_userpins_flowbox.get_selected_children()[0].get_children()[0].name["id"]
        print("Moving up: {}".format(app_id))

        GLib.idle_add(self.UserSettings.move_up_user_pinned_app, app_id)

        for row in self.ui_userpins_flowbox:
            GLib.idle_add(self.ui_userpins_flowbox.remove, row)

        GLib.idle_add(self.create_user_pinned_apps_from_file)

        GLib.idle_add(self.ui_userpins_popover.set_visible, False)
        GLib.idle_add(self.ui_userpins_popover.set_relative_to, self.ui_userpins_flowbox)
        GLib.idle_add(self.ui_userpins_popover.popdown)

        GLib.idle_add(self.ui_userpins_flowbox.unselect_all)


    def on_ui_movedown_userpin_button_clicked(self, button):
        app_id = self.ui_userpins_flowbox.get_selected_children()[0].get_children()[0].name["id"]
        print("Moving down: {}".format(app_id))

        self.UserSettings.move_down_user_pinned_app(app_id)

        for row in self.ui_userpins_flowbox:
            GLib.idle_add(self.ui_userpins_flowbox.remove, row)

        GLib.idle_add(self.create_user_pinned_apps_from_file)

        GLib.idle_add(self.ui_userpins_popover.set_visible, False)
        GLib.idle_add(self.ui_userpins_popover.set_relative_to, self.ui_userpins_flowbox)
        GLib.idle_add(self.ui_userpins_popover.popdown)

        GLib.idle_add(self.ui_userpins_flowbox.unselect_all)

    def on_ui_add_to_panel_button_clicked(self, button):

        config_file = "{}/cinnamon/spices/grouped-window-list@cinnamon.org/2.json".format(GLib.get_user_config_dir())

        if os.path.exists(config_file):
            cf = open(config_file, "r")
            panel = json.load(cf)

            app_id = self.ui_apps_flowbox.get_selected_children()[0].get_children()[0].name["id"]

            old_pinned_value = panel["pinned-apps"]["value"]
            new_pinned_value = old_pinned_value + [app_id]
            panel["pinned-apps"]["value"] = new_pinned_value

            new_cf = open(config_file, "w")
            new_cf.write(json.dumps(panel, indent=4))
            new_cf.flush()

            try:
                subprocess.run("dbus-send --session --dest=org.Cinnamon.LookingGlass --type=method_call"
                               " /org/Cinnamon/LookingGlass org.Cinnamon.LookingGlass.ReloadExtension"
                               " string:'grouped-window-list@cinnamon.org' string:'APPLET'", shell=True)
            except Exception as e:
                print("{}".format(e))
        else:
            print("{} not exists.".format(config_file))
            ErrorDialog(_("Error"), "{} not exists.".format(config_file))

        self.ui_apps_popover.popdown()
        self.ui_apps_flowbox.unselect_all()

    def on_ui_add_to_desktop_button_clicked(self, button):
        source = Gio.File.new_for_path(
            self.ui_apps_flowbox.get_selected_children()[0].get_children()[0].name["filename"])
        dest = Gio.File.new_for_path(
            GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DESKTOP) + "/" + source.get_basename())

        source.copy(dest, Gio.FileCopyFlags.OVERWRITE, None, None, None)

        file_info = Gio.FileInfo.new()
        file_info.set_attribute_uint32("unix::mode", 0o755)
        dest.set_attributes_from_info(file_info, Gio.FileQueryInfoFlags.NONE, None)

        if os.path.isfile(source.get_path()) and os.path.isfile(dest.get_path()):
            print("{} copied to {}".format(source.get_path(), dest.get_path()))

        self.ui_apps_popover.popdown()
        self.ui_apps_flowbox.unselect_all()

    def on_ui_main_window_key_press_event(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.ui_main_window.hide()
            return True

        if self.ui_apps_searchentry.has_focus():
            return False

        if event.string and event.string.isalnum():
            self.ui_apps_searchentry.grab_focus()
            self.ui_apps_searchentry.set_text(event.string)
            self.ui_apps_searchentry.set_position(-1)
            return True

        return False

    def on_ui_apps_flowbox_selected_children_changed(self, flowbox):
        print("on_ui_apps_flowbox_selected_children_changed")
        def scroll_to_child(flowbox, child):
            scrolled_window = flowbox.get_parent().get_parent()
            vadjustment = scrolled_window.get_vadjustment()
            x, y = child.translate_coordinates(flowbox, 0, 0)
            view_start = vadjustment.get_value()
            view_end = view_start + vadjustment.get_page_size()
            if y < view_start:
                vadjustment.set_value(y)
            elif (y + child.get_allocated_height()) > view_end:
                vadjustment.set_value(y + child.get_allocated_height() - vadjustment.get_page_size())
        selected = flowbox.get_selected_children()
        if selected:
            flowbox.select_child(selected[0])
            GLib.idle_add(scroll_to_child, flowbox, selected[0])

    def on_ui_userpins_flowbox_selected_children_changed(self, flowbox):
        print("on_ui_userpins_flowbox_selected_children_changed")
        def scroll_to_child(flowbox, child):
            scrolled_window = flowbox.get_parent().get_parent()
            vadjustment = scrolled_window.get_vadjustment()
            x, y = child.translate_coordinates(flowbox, 0, 0)
            view_start = vadjustment.get_value()
            view_end = view_start + vadjustment.get_page_size()
            if y < view_start:
                vadjustment.set_value(y)
            elif (y + child.get_allocated_height()) > view_end:
                vadjustment.set_value(y + child.get_allocated_height() - vadjustment.get_page_size())
        selected = flowbox.get_selected_children()
        if selected:
            flowbox.select_child(selected[0])
            GLib.idle_add(scroll_to_child, flowbox, selected[0])

    def on_ui_apps_searchentry_search_changed(self, search_entry):
        self.ui_apps_flowbox.invalidate_filter()

        if not search_entry.get_text():
            self.ui_apps_flowbox.unselect_all()
            return

        GLib.idle_add(self.select_first_search_result)

    def select_first_search_result(self):
        self.ui_apps_flowbox.unselect_all()

        for child in self.ui_apps_flowbox:
            if child.get_child_visible():
                self.ui_apps_flowbox.select_child(child)
                break

        return False

    def on_ui_apps_searchentry_activate(self, search_entry):
        selected = self.ui_apps_flowbox.get_selected_children()

        if not selected:
            return

        child = selected[0]
        app = child.get_children()[0].name

        self.ui_apps_flowbox.unselect_all()
        self.ui_main_window.hide()
        Gio.DesktopAppInfo.new(app["id"]).launch([], None)

    def on_ui_apps_searchentry_key_press_event(self, widget, event):
        direction = {
            Gdk.KEY_Up: -self.UserSettings.config_apps_count,
            Gdk.KEY_Down: self.UserSettings.config_apps_count,
            Gdk.KEY_Left: -1,
            Gdk.KEY_Right: 1,
        }.get(event.keyval)

        if direction is None:
            return False

        children = [
            child for child in self.ui_apps_flowbox
            if child.get_child_visible()
        ]

        selected = self.ui_apps_flowbox.get_selected_children()

        if not children:
            return True

        if not selected:
            index = 0
        else:
            index = children.index(selected[0]) + direction
            index = max(0, min(index, len(children) - 1))

        self.ui_apps_flowbox.select_child(children[index])
        return True

    def on_ui_lock_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["cinnamon-screensaver-command", "--lock"])

    def on_ui_logout_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["cinnamon-session-quit", "--logout"])

    def on_ui_poweroff_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["eta-shutdown", "--menu"])
        # PowerOffDialog(_("Session"), _("Shut down the system now?"))

    def on_ui_browser_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["xdg-open", "http:"])

    def on_ui_cinnamonsettings_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["cinnamon-settings"])

    def on_ui_terminal_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["x-terminal-emulator"])

    def on_ui_filemanager_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["xdg-open", GLib.get_home_dir()])

    def on_ui_username_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["cinnamon-settings", "user"])

    def on_ui_about_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["pardus-about"])

    def on_ui_remove_app_button_clicked(self, button):
        self.ui_main_window.hide()
        subprocess.Popen(["pardus-software", "--details", self.right_clicked_app["id"]])

    def on_ui_main_window_delete_event(self, window, event):
        if self.UserSettings.config_window_remember_size:
            current_width, current_height = window.get_size()
            try:
                self.UserSettings.write_config(window_width=current_width, window_height=current_height)
                self.user_settings()
            except Exception as e:
                print("{}".format(e))

        self.unfocus_search()

        self.ui_main_window.hide()
        return True

    def on_ui_main_window_destroy(self, widget, event):
        if self.ui_about_dialog.is_visible():
            self.ui_about_dialog.hide()
        self.ui_main_window.get_application().quit()

    def on_ui_main_window_focus_out_event(self, window, event):
        if self.UserSettings.config_window_remember_size:
            current_width, current_height = window.get_size()
            try:
                self.UserSettings.write_config(window_width=current_width, window_height=current_height)
                self.user_settings()
            except Exception as e:
                print("{}".format(e))

        self.unfocus_search()

        self.ui_main_window.hide()

        self.last_focus_out_time = time.time()

        return True

    def on_ui_main_window_show(self, window):
        self.control_display()
