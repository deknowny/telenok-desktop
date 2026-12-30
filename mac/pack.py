#!/usr/bin/env python3
"""What we change in a finished build before it is signed for the App Store. There are no keys or profiles here.

    pack.py <Telenok.app> <number of the build> [<another libTelenokEngine.dylib>]

Then every library, service and the app are signed from the inside out, with the rights of their own .entitlements files from
the modified source (the app with Telegram-Sandbox.entitlements), and put into a package:

    codesign --force --options runtime --timestamp --entitlements <file> -s <who> <what>
    productbuild --component Telenok.app /Applications --sign <who> Telenok.pkg
"""
import pathlib
import plistlib
import re
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "engine"))
sys.dont_write_bytecode = True
import load_command  # noqa: E402

ENGINE = "Contents/Frameworks/libTelenokEngine.dylib"
SHARE = "Contents/PlugIns/TelegramShare.appex"
# The App Store takes a program for Apple silicon alone only from this version on.
MACOS = "12.0"
# Apple's own font. Telegram brings it for old versions of macOS; from 11 on the system gives the round one itself.
FONT = "SFCompactRounded-Semibold.otf"


def services(app):
    return [*app.glob("Contents/XPCServices/*.xpc/Contents/Info.plist"),
            *app.glob("Contents/PlugIns/*.appex/Contents/XPCServices/*.xpc/Contents/Info.plist")]


def change(place, how):
    info = plistlib.loads(place.read_bytes())
    how(info)
    place.write_bytes(plistlib.dumps(info))


def numbers(app, build):
    """One number for the app and "Share", the oldest macOS, nothing about updates: the App Store brings them."""
    if (app / "Contents/Frameworks/Sparkle.framework").exists():
        sys.exit("the updater is inside: this is not the App Store's variant")
    version = plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
    for place in (app / "Contents/Info.plist", *app.glob("Contents/PlugIns/*.appex/Contents/Info.plist"),
                  *app.glob("Contents/XPCServices/*.xpc/Contents/Info.plist")):
        def how(info):
            for key in ("SUFeedURL", "SUPublicDSAKeyFile", "SUPublicEDKey"):
                info.pop(key, None)
            info["LSMinimumSystemVersion"] = MACOS
            if place.parts[-3].endswith((".app", ".appex")):
                info["CFBundleVersion"], info["CFBundleShortVersionString"] = build, version
        change(place, how)
    # Puts updates together for Sparkle and has no sandbox.
    (app / "Contents/Helpers/TelegramUpdateDelta").unlink(missing_ok=True)


def names(app):
    """In the system's "Share" menu and in Activity Monitor the app is Telenok."""
    share = app / SHARE / "Contents"
    change(share / "Info.plist", lambda info: info.update(CFBundleDisplayName="Telenok", LSHasLocalizedDisplayName=True))
    for words in (app / "Contents/Resources").glob("*.lproj/InfoPlist.strings"):
        to = share / "Resources" / words.parent.name
        to.mkdir(exist_ok=True)
        shutil.copy2(words, to)

    def how(info):
        for key in ("CFBundleDisplayName", "CFBundleName"):
            if key in info:
                info[key] = info[key].replace("Telegram ", "Telenok ")
    for place in services(app):
        change(place, how)


def fonts(app):
    for one in app.rglob(FONT):
        one.unlink()
        if not any(one.parent.iterdir()):
            one.parent.rmdir()


def marks(file):
    return set(re.findall(rb"slots-[0-9a-f]{16}", file.read_bytes()))


def engine(app, library):
    """"Share" loads the library at its start, before its sandbox. Another library fits only with the same list of functions."""
    load_command.add(app / SHARE / "Contents/MacOS/TelegramShare")
    if library:
        for one in (ENGINE, "Contents/MacOS/Telenok", SHARE + "/Contents/MacOS/TelegramShare"):
            if marks(app / one) != marks(library):
                sys.exit("%s was made for another list of functions" % one)
        shutil.copy2(library, app / ENGINE)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or not sys.argv[2].isdigit():
        sys.exit(__doc__)
    program = pathlib.Path(sys.argv[1]).resolve()
    numbers(program, sys.argv[2])
    names(program)
    fonts(program)
    engine(program, pathlib.Path(sys.argv[3]) if len(sys.argv) == 4 else None)
    print("ready to be signed:", program)
