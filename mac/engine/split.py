#!/usr/bin/env python3
"""Moves the connection engine out of the program into Contents/Frameworks/libTelenokEngine.dylib.

    split.py link <checkout> <out>   before the build: the engine's static library in MTProtoEngineFFI.xcframework
                                     becomes one of small jumps; the engine itself goes to <out> as a dynamic library
    split.py put <out> <Telenok.app>  after it: the dynamic library into the program

What is built here is Telegram's own open engine; a library with the same names can take its place before signing.
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

NAME = "libTelenokEngine.dylib"
FFI = "submodules/telegram-ios/submodules/MTProtoRustEngine/MTProtoEngineFFI.xcframework"
# Ours besides upstream's: which application protocol TLS agreed on, and the consent to servers other than Telegram's
# (upstream's engine knows none of them: it has nothing to allow and never says that Telegram does not answer).
EXTRA = ("void mt_stream_opened_alpn(MTEngine *engine, uint64_t stream, MTString alpn);\n"
         "void mt_engine_set_other_routes_allowed(MTEngine *engine, uint8_t allowed);\n"
         "uint8_t mt_engine_direct_route(MTEngine *engine);\n")
SHIM = ('#include "mtproto_engine.h"\n'
        'void mt_stream_opened_alpn(MTEngine *engine, uint64_t stream, MTString alpn) { (void)alpn; mt_stream_opened(engine, stream); }\n'
        'void mt_engine_set_other_routes_allowed(MTEngine *engine, uint8_t allowed) { (void)engine; (void)allowed; }\n'
        'uint8_t mt_engine_direct_route(MTEngine *engine) { (void)engine; return 0; }\n')

LOADER = r'''
#include <dlfcn.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long telenok_engine_none(void) { return 0; }
void *telenok_engine_slots[COUNT] = { [0 ... COUNT - 1] = (void *)telenok_engine_none };
static const char *const names[COUNT] = { NAMES };

/* "Share" takes the library of the program it is in; the services do not run the engine, there every call answers 0. */
__attribute__((constructor)) static void telenok_engine_load(void) {
    char raw[PATH_MAX], path[PATH_MAX + 64];
    uint32_t size = sizeof(raw);
    if (_NSGetExecutablePath(raw, &size) != 0 || realpath(raw, path) == NULL || strstr(path, ".xpc/")) return;
    char *end = strstr(path, "/Contents/PlugIns/TelegramShare.appex/");
    if (end != NULL) strcpy(end, "/Contents/Frameworks/libTelenokEngine.dylib");
    else if (strstr(path, ".appex/") || (end = strrchr(path, '/')) == NULL) return;
    else strcpy(end, "/../Frameworks/libTelenokEngine.dylib");
    void *library = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (library == NULL) { fprintf(stderr, "engine: %s\n", dlerror()); abort(); }
    for (int i = 0; i < COUNT; i++) {
        void *found = dlsym(library, names[i]);
        if (found == NULL) { fprintf(stderr, "engine: no %s\n", names[i]); abort(); }
        telenok_engine_slots[i] = found;
    }
}
'''


def run(*command):
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    if done.returncode:
        sys.exit("%s\n%s" % (" ".join(map(str, command))[:300], (done.stdout + done.stderr)[-3000:]))
    return done.stdout


def functions(header):
    text = re.sub(r"/\*.*?\*/", "", header, flags=re.S)
    return sorted(set(re.findall(r"^[\w\s\*]*?\b(mt_\w+)\(", text, flags=re.M)))


def jumps(names, arch):
    lines = [".text"]
    for i, name in enumerate(names):
        lines += [".globl _" + name, ".p2align 2", "_%s:" % name]
        lines += (["adrp x16, _telenok_engine_slots@PAGE", "add x16, x16, _telenok_engine_slots@PAGEOFF",
                   "ldr x16, [x16, #%d]" % (8 * i), "br x16"] if arch == "arm64"
                  else ["jmpq *_telenok_engine_slots+%d(%%rip)" % (8 * i)])
    return "\n".join(lines + [".subsections_via_symbols", ""])


def link(source, out):
    framework = source / FFI
    archive, = framework.rglob("*.a")
    header, = framework.rglob("mtproto_engine.h")
    out.mkdir(parents=True, exist_ok=True)
    text = header.read_text()
    if EXTRA not in text:
        mark = "uint8_t mt_stream_received("
        if text.count(mark) != 1:
            sys.exit("the header is not what is expected")
        text = text.replace(mark, EXTRA + mark)
    names = functions(text)
    if len(names) != 46:
        sys.exit("expected 46 functions, found %d" % len(names))
    with tempfile.TemporaryDirectory() as directory:
        work = pathlib.Path(directory)
        archs = run("lipo", "-archs", archive).split()
        thin = archive
        if len(archs) > 1:
            thin = work / "engine.a"
            run("lipo", archive, "-thin", "arm64", "-output", thin)
        header.write_text(text)
        (work / "shim.c").write_text(SHIM)
        (work / "names").write_text("".join("_%s\n" % n for n in names))
        run("clang", "-arch", "arm64", "-mmacosx-version-min=11.0", "-dynamiclib", "-O2", "-I", header.parent, work / "shim.c",
            "-Wl,-force_load," + str(thin), "-exported_symbols_list", work / "names", "-Wl,-dead_strip",
            "-install_name", "@rpath/" + NAME, "-framework", "Security", "-framework", "CoreFoundation",
            "-framework", "SystemConfiguration", "-liconv", "-o", out / NAME)
        (work / "loader.c").write_text(LOADER.replace("NAMES", ", ".join('"%s"' % n for n in names)).replace("COUNT", str(len(names))))
        made = []
        for arch in archs:
            (work / (arch + ".s")).write_text(jumps(names, arch))
            flags = ("-arch", arch, "-mmacosx-version-min=11.0", "-O2", "-c")
            run("clang", *flags, work / "loader.c", "-o", work / (arch + "-loader.o"))
            run("clang", *flags, work / (arch + ".s"), "-o", work / (arch + "-jumps.o"))
            made.append(work / (arch + ".a"))
            run("libtool", "-static", "-o", made[-1], work / (arch + "-loader.o"), work / (arch + "-jumps.o"))
        archive.unlink()
        run("lipo", "-create", *made, "-output", archive)
    given = set(re.findall(r" T _(mt_\w+)", run("nm", "-gU", out / NAME)))
    if given != set(names):
        sys.exit("the library lacks %s" % sorted(set(names) - given))
    print("engine apart: %d functions, %s, library %d bytes" % (len(names), "+".join(archs), (out / NAME).stat().st_size))


def put(out, app):
    shutil.copy2(out / NAME, app / "Contents/Frameworks" / NAME)
    for one in ("Contents/MacOS/Telenok", "Contents/PlugIns/TelegramShare.appex/Contents/MacOS/TelegramShare"):
        if NAME.encode() not in (app / one).read_bytes():
            sys.exit("%s does not look for %s" % (one, NAME))
    print("engine in", app)


if __name__ == "__main__":
    {"link": link, "put": put}[sys.argv[1]](pathlib.Path(sys.argv[2]).resolve(), pathlib.Path(sys.argv[3]).resolve())
