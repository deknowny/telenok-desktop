#!/usr/bin/env python3
"""A slow network that works: the box «Telegram isn't responding directly» must not come before its time.

usage: telenok-slow-live.py <new|again|later|shut>-<number> <app> <sources> <work folder> <out dir>

new    a clean start in a slow network, nobody signs in
again  somebody signed in with a good network, the next start is in a slow one
later  the network gets slow under the running app of the same person, all its connections break
shut   the same, and no more than 400 bytes of an answer come through in a connection: slow and closed at once

Then a minute of looking. A server of the stand in the place of Telegram answers always; WAY in the environment is what
netem does with every packet on the way to it and back. The box is a false one when it comes sooner than in ten seconds,
or though Telegram's first encrypted answer was there by then (mthell's word in the app's log). When there is no answer
in 12.5 seconds the box must be there; both are counted from the app's first connection, a machine of CI starts it for
some seconds the first time. It closes by itself when a long answer comes: a short one comes in a closed network too.
All that is wrong is told, not the first alone. Only for a runner of CI, after
`telenok-call-window.py prepare`; the user may call tc with sudo.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location("signed", HERE / "telenok-signed-in-400.py")
signed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signed)
window, SECONDS, ROUND = signed.window, 60, 2 * int(os.environ.get("DELAY") or 750) / 1000
EARLY, SOON, CLOSES = 10, signed.SOON, 2
SLOWEST = 15  # So long the app waits for a long answer, when a short one came slowly.
ANSWERED = 3


class Telegram(signed.Telegram):
    """Notes what it sends: [connection, seconds from the app's start, a step of the key exchange or encrypted, bytes].
    It is with the app later, by the way there and by every loss."""
    began = None

    def __init__(self, *args):
        super().__init__(*args)
        self.sent, self.number = [], 0

    def packet(self, data, put, state):
        if "put" not in state:
            self.number += 1
            number = self.number

            def noted(answer):
                if self.began is not None:
                    self.sent.append([number, round(time.monotonic() - self.began, 1),
                                      "key" if answer[:8] == bytes(8) else "encrypted", len(answer)])
                put(answer)
            state["put"] = noted
        super().packet(data, state["put"], state)


def slow(is_slow):
    way = os.environ["WAY"] if is_slow else "delay 0ms loss 0% rate 10gbit limit 1000"
    for band, handle in (("1:4", "40:"), ("1:5", "50:")):
        subprocess.run(["sudo", "tc", "qdisc", "change", "dev", "lo", "parent", band, "handle", handle, "netem", *way.split()],
                       check=True)


def connects():
    """The way itself, without the app: how long a TCP connection takes. Lost packets make it longer, nothing shorter."""
    began = time.monotonic()
    with socket.create_connection(("149.154.167.51", 443), 30):
        return round(time.monotonic() - began, 1)


STEPS = re.compile(r"(Connecting to \d+ with|restarting Connection|restart timeout: \d+|immediate restart"
                   r"|can't connect in \d+|bad connection, _waitForReceived: \d+)")

LONG = re.compile(r"Telenok Net: (a|no) long answer in (\d+) ms of quiet(?:, a message at (-?\d+) ms, it took (\d+) ms)?")


def journal(data, began):
    """What the app's log says of the way, of the box and of its own connections, in seconds from the start."""
    states, asked, steps, long = [], [], [], []
    for log in sorted(data.glob("DebugLogs/log_*.txt")):
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            when = re.match(r"\[(\d\d):(\d\d):(\d\d\.\d{3}) ", line)
            if not when:
                continue
            clock = int(when[1]) * 3600 + int(when[2]) * 60 + float(when[3])
            after = round((clock - began % 86400 + 43200) % 86400 - 43200, 1)
            if after < 0:
                continue  # Of the start before.
            state = re.search(r"Telenok Net: the direct way turned (\d+)\.", line)
            if state:
                states.append([after, int(state[1])])
            elif "Telenok: the second layer is asked for." in line:
                asked.append(after)
            elif LONG.search(line):
                found = LONG.search(line)
                long.append([after, "none" if found[1] == "no" else "came", *(
                    -1 if one == "-1" else round(int(one) / 1000, 1) for one in found.groups()[1:] if one)])
            elif STEPS.search(line):
                steps.append([after, STEPS.search(line)[1]])
    return states, asked, steps, long


def quiet(box, answers, steps, began=0):
    """For how long Telegram was quiet when the box came: from the first connection lost after its last answer, or from
    the question in vain, if the connection hung. With no answer yet: from `began`."""
    last = max((after for after in answers if after < box), default=0)
    lost = []
    for after, step in steps:
        hung = re.match(r"bad connection, _waitForReceived: (\d+)", step)
        if last < after < box and (hung or step == "restarting Connection"):
            lost.append(after - (int(hung[1]) / 1000 if hung else 0))
    if lost and (last or not began):
        return box - max(min(lost), last)
    return 0 if last else box - began


def judge(answered, boxes, came, gone, answers, ends, steps, began=0, long=(), is_shut=False):
    """What is wrong, or nothing. After ten seconds of quiet the box is right, though Telegram answers a moment later;
    not if any was there by then, unless the long one is late. `ends`: the answers that close the box. `is_shut`: short
    answers come and never a long one, the box must be there in time."""
    wrong = []
    for box in boxes:
        took = quiet(box, answers, steps, began)
        # The word to mthell right before the box: how long the quiet was, when in it the last message came.
        word = next((one for one in reversed(long) if one[1] == "none" and -0.5 < box - one[0] < 1 and len(one) > 3), None)
        if word:
            took = word[2]
        if took < EARLY - 0.2:
            wrong.append("FALSE BOX, after %.1f s of quiet" % took)
        elif not is_shut and word and 0 <= word[3] < EARLY and took < SLOWEST - 0.2:
            wrong.append("FALSE BOX, a message came in %.1f s" % word[3])
        after = min((after for after in ends if after > box), default=None)
        went = min((one for one in gone if one > box), default=None)
        # The log knows of a box too short for a look: that one is gone.
        seen = any(-0.5 < one - box < 3 for one in came)
        if seen and after is not None and after < SECONDS - CLOSES and (went is None or went - after > CLOSES):
            wrong.append("THE BOX STAYS")
    if (is_shut or answered is None or answered - began > SOON) and (not boxes or boxes[0] - began > SOON):
        wrong.append("NO BOX IN TIME")
    return ", ".join(wrong)


async def run(turn, binary, sources, folder, out):
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    kind, folder, out = turn.split("-")[0], folder / turn, out / turn
    folder.mkdir(parents=True)
    out.mkdir(parents=True)
    text = (sources / "Telegram/SourceFiles/mtproto/mtproto_dh_utils.cpp").read_text(encoding="utf-8")
    prime = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    telegram = Telegram((sources / "Telegram/SourceFiles/mtproto/scheme/api.tl").read_text(encoding="utf-8"), prime,
                        lambda: [], lambda line: None)
    await asyncio.start_server(telegram.serve, signed.OnLinux.host, signed.OnLinux.port)
    target = folder / "Telenok"
    window.with_key(binary, sources, telegram.pem, target)
    app = signed.OnLinux(target, folder, out)
    came, gone, way = [], [], None

    async def probe():
        took = await asyncio.to_thread(connects)
        if took < ROUND - 0.1:
            raise window.Failed("the way is not slow, a connection took %s s" % took)
        return took

    try:
        slow(kind == "new")
        if kind == "new":
            way = await probe()
            await app.start()
        else:
            await signed.signs_in(app, telegram)
            slow(True)
            if kind == "again":
                app.process.terminate()
                app.process.wait(20)
                way = await probe()
                app.again()
            else:
                telegram.is_cut = kind == "shut"
                for line in telegram.lines:
                    line.transport.abort()
        started, began = time.time(), time.monotonic()
        telegram.began = began
        while time.monotonic() - began < SECONDS:
            if app.process.poll() is not None:
                raise window.Failed("the app ended with %s" % app.process.returncode)
            names = [name.replace("\u2019", "'") for name in await asyncio.to_thread(app.names)]
            is_box = any(signed.BOX in name or name.strip().lower() == signed.BUTTON for name in names)
            now = round(time.monotonic() - began, 1)
            if is_box and len(came) == len(gone):
                came.append(now)
                await asyncio.to_thread(app.shot, "box")
            elif not is_box and len(came) > len(gone):
                gone.append(now)
            await asyncio.sleep(0.2)
        await asyncio.to_thread(app.shot, "end")
        way = way or await probe()
    except window.Failed as failure:
        await asyncio.to_thread(app.shot, "failed")
        print("FAILED %s: %s" % (turn, failure), flush=True)
        return 2
    finally:
        app.stop()
    states, asked, steps, long = journal(app.data, started)
    answered = next((after for after, state in states if state == ANSWERED), None)
    answers = [after for after, state in states if state == ANSWERED] + [after for after, what, *_ in long if what == "came"]
    if kind == "later" and not states:
        answered = 0  # mthell had no doubt: Telegram answered all the time.
    # The log knows of a box too short for a look.
    boxes = asked if len(asked) >= len(came) else came
    # An app that does not ask for a long answer closes the box after any.
    ends = [after for after, what, *_ in long if what == "came"] if long else answers
    began = next((after for after, step in steps if step.startswith("Connecting to")), 0) if kind in ("new", "again") else 0
    wrong = judge(answered, boxes, came, gone, answers, ends, steps, began, long, kind == "shut")
    print("SLOW %s: %s | %s" % (turn, wrong or "good", json.dumps(
        {"a connection took, s": way, "first encrypted answer, s": answered, "the box came, s": came, "went, s": gone,
         "asked for by the log, s": asked, "quiet by then, s": [round(quiet(box, answers, steps, began), 1) for box in boxes],
         "the first connection, s": began, "the direct way": states})), flush=True)
    print("SENT %s: %s" % (turn, json.dumps(telegram.sent[:400])), flush=True)
    # [seconds, whether the question with a long answer got it, how long Telegram was quiet for it, when in it the last
    # message came, how long the first message of a connection took]
    print("LONG %s: %s" % (turn, json.dumps(long[:60])), flush=True)
    print("STEPS %s: %s" % (turn, json.dumps(steps[:200])), flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    result = asyncio.run(run(sys.argv[1], *(Path(one).resolve() for one in sys.argv[2:])))
    sys.stdout.flush()
    os._exit(result)
