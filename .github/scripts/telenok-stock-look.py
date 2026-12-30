#!/usr/bin/env python3
"""Writes the stock measures of Telegram Desktop for the setting «Look: as in Telegram».

usage: telenok-stock-look.py <commit of Telegram Desktop under ours>

Everything in .style that differs from that commit, and everything that is made of it, gets a copy with Telegram's
values: telenok/telenok_stock_look.style, and telenok_stock_look_values.cpp puts them in place at the start. Run it
after a change of a measure or a merge of Telegram Desktop.
"""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCES = "Telegram/SourceFiles/"
OUT = SOURCES + "telenok/telenok_stock_look"
WHOLE = {  # No such measure in Telegram.
    "dialogsRowBgMargins": "margins(0px, 0px, 0px, 0px)",
    "dialogsRowBgRadius": "0px",
}
# An unnamed icon comes only from a parent in the same file, so the parent is copied too.
COPIED = {"infoLayerMediaSearch"}
OF_OURS = {"telenokFeedRefresh": (("point(14px, 11px)", "point(14px, 15px)"), ("point(5px, 2px)", "point(5px, 6px)"))}
WORD = re.compile(r"(?<![\w.])[A-Za-z_]\w*(?!\w)(?!\s*:)")


def git(*arguments):
    return subprocess.run(["git", "-C", str(ROOT), *arguments], check=True, capture_output=True, text=True).stdout


def read(text):
    """All the top-level `name: value` and the `using` lines."""
    text = re.sub(r'"[^"\n]*"|//[^\n]*|/\*.*?\*/', lambda m: m[0] if m[0][0] == '"' else " ", text, flags=re.S)
    values, position = {}, 0
    using = re.findall(r'^using\s+"([^"]+)";', text, re.M)
    text = re.sub(r'^using\s+"[^"]+";', "", text, flags=re.M)
    while True:
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text):
            return values, using
        head = re.compile(r"(\w+)\s*(:?)\s*").match(text, position)
        if not head:
            sys.exit("cannot read: " + text[position:position + 60])
        depth, i = 0, head.end()
        while True:
            char = text[i]
            if char == '"':
                i = text.index('"', i + 1)
            elif char in "{(":
                depth += 1
            elif char in "})":
                depth -= 1
                if char == "}" and not depth:
                    rest = re.compile(r"\s*;").match(text, i + 1)
                    end = rest.end() if rest else i + 1
                    break
            elif char == ";" and not depth:
                end = i + 1
                break
            i += 1
        if head[2]:
            values[head[1]] = text[head.end():end]
        position = end


def words(value):
    return set(WORD.findall(re.sub(r'"[^"]*"', "", value)))


def main(base, revision):
    show = (lambda path: git("show", revision + ":" + path)) if revision else (
        lambda path: (ROOT / path).read_text(encoding="utf-8"))
    names = [name for name in git("ls-tree", "-r", "--name-only", revision or "HEAD", SOURCES).split("\n")
             if name.endswith(".style") and name != OUT + ".style"]
    before = set(git("ls-tree", "-r", "--name-only", base, SOURCES).split("\n"))
    ours, where, using, stock = {}, {}, {}, {}
    for name in names:
        values, using[name] = read(show(name))
        old = read(git("show", base + ":" + name))[0] if name in before else {}
        for key, value in values.items():
            ours[key], where[key] = value, name
            if key in WHOLE:
                stock[key] = WHOLE[key] + ";"
            elif key in old and old[key].split() != value.split():
                stock[key] = old[key]
            elif key in COPIED:
                stock[key] = value
    uses = {key: words(value) for key, value in ours.items()}
    while True:
        more = [key for key in ours if key not in stock and uses[key] & stock.keys()]
        if not more:
            break
        for key in more:
            stock[key] = ours[key]
    for key, changes in OF_OURS.items():
        for one, other in changes:
            if stock[key].count(one) != 1:
                sys.exit("%s has no %s" % (key, one))
            stock[key] = stock[key].replace(one, other)
    for key, value in stock.items():
        if re.fullmatch(r"-?[\d.]+;", value.strip()):
            sys.exit("%s is a number, the code has it built in" % key)

    order, seen = [], set()

    def add(key):
        if key in seen:
            return
        seen.add(key)
        for one in sorted(words(stock[key]) & stock.keys()):
            add(one)
        order.append(key)

    for key in stock:
        add(key)
    new = lambda key: "stock" + key[0].upper() + key[1:]
    files = sorted({where[key] for key in order})
    head = """/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
// Written by .github/scripts/telenok-stock-look.py, not by hand.
"""
    wanted = {one for name in files for one in using[name]} | {name.removeprefix(SOURCES) for name in files}
    style = head + "\n".join('using "%s";' % one for one in sorted(wanted)) + "\n\n"
    for key in order:
        value = WORD.sub(lambda m: new(m[0]) if m[0] in stock else m[0], stock[key])
        style += "%s: %s\n" % (new(key), "\n".join(line.rstrip() for line in value.split("\n") if line.strip()))
    code = head + '#include "telenok/telenok_look.h"\n\n'
    includes = {"style_" + Path(name).stem for name in files} | {"style_telenok_stock_look"}
    code += "\n".join('#include "styles/%s.h"' % one for one in sorted(includes))
    code += """

#include <memory>

namespace Telenok {
namespace {

// An icon that owns its data can't be assigned, so the copy is made in its
// place. The old one stays undestroyed: other styles look at its data.
template <typename Type>
void Put(const Type &to, const Type &from) {
	std::construct_at(const_cast<Type*>(&to), from);
}

} // namespace

void PutStockMeasures() {
"""
    code += "".join("\tPut(st::%s, st::%s);\n" % (key, new(key)) for key in order)
    code += "}\n\n} // namespace Telenok\n"
    return style, code, order, files


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    texts = main(sys.argv[1], None)
    for ending, text in zip((".style", "_values.cpp"), texts):
        (ROOT / (OUT + ending)).write_text(text, encoding="utf-8")
