"""The portal of the desktop with one setting, day or night. usage: telenok_stand_portal.py <file with 0 or 1>

0 is light, 1 is dark; a change of the file is told to the apps at once.
"""
import sys
from pathlib import Path

from gi.repository import Gio, GLib

SPACE, KEY = "org.freedesktop.appearance", "color-scheme"
XML = """<node><interface name="org.freedesktop.portal.Settings">
<method name="Read"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
<method name="ReadOne"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
<method name="ReadAll"><arg type="as" direction="in"/><arg type="a{sa{sv}}" direction="out"/></method>
<signal name="SettingChanged"><arg type="s"/><arg type="s"/><arg type="v"/></signal>
<property name="version" type="u" access="read"/></interface></node>"""
file = Path(sys.argv[1])
value = lambda: GLib.Variant("u", 1 if file.read_text().strip() == "1" else 2)


def call(bus, sender, path, interface, method, arguments, invocation):
    print(method, arguments.unpack(), flush=True)
    if method == "ReadAll":
        invocation.return_value(GLib.Variant("(a{sa{sv}})", ({SPACE: {KEY: value()}},)))
    elif arguments.unpack() != (SPACE, KEY):
        invocation.return_dbus_error("org.freedesktop.portal.Error.NotFound", "no such setting")
    else:
        one = GLib.Variant("v", value()) if method == "Read" else value()
        invocation.return_value(GLib.Variant("(v)", (one,)))


def start(bus, name):
    bus.register_object("/org/freedesktop/portal/desktop", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call,
                        lambda *_: GLib.Variant("u", 2), None)
    last = [file.read_text()]

    def look():
        if file.read_text() != last[0]:
            last[0] = file.read_text()
            bus.emit_signal(None, "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings", "SettingChanged",
                            GLib.Variant("(ssv)", (SPACE, KEY, value())))
            print("told", last[0], flush=True)
        return True
    GLib.timeout_add(200, look)


Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.portal.Desktop", Gio.BusNameOwnerFlags.NONE, start, None, None)
GLib.MainLoop().run()
