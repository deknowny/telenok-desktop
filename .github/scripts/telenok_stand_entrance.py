"""The way in, by day and by night, without the bar of the screen reader. Driven by the keyboard there.

light, dark: the first screen, the QR code, the number, the code, the password, the chats.
switch: the system changes its colors while the first screen and the number are open.
theme: the same with a theme of its own instead of the look.
chosen: a day theme is chosen before the sign-in, the system turns dark, somebody enters: the theme is still there.
keep: the look of Telegram is chosen, then the account logs out and enters again: its colors stay.
"""
import asyncio
import subprocess
import time

from telenok_stand_screens import NUMBER, RIGHT


async def walk(ui, telegram, a, turn, scheme, failed):
    missed = []
    say = lambda key, spare: (telegram.russian.get(key) or {}).get("value", spare)
    begin = (say("lng_start_msgs", "Начать общение"), "Start Messaging")
    telegram.refused_number = False

    async def restart(reading):
        if a.process.poll() is None:
            a.process.kill()
            a.process.wait(20)
        subprocess.run(["pkill", "-9", "-x", "Telenok"], check=False)
        await asyncio.sleep(1)
        a.reading = reading
        a.launch()
        await asyncio.sleep(10)

    async def step(name, *presses):
        try:
            for one in presses:
                await ui.press(*((one,) if isinstance(one, str) else one))
            await ui.shot(name)
        except failed as error:
            missed.append("%s: %s" % (name, error))
            print("MISSED", name, error, flush=True)
            await ui.shot("missed-" + name)

    async def enter(name):
        telegram.waiting = list(telegram.people)
        before = sum(one["event"] == "entered" for one in telegram.events)
        await step(name + "-qr", begin)
        end = time.monotonic() + 60
        while sum(one["event"] == "entered" for one in telegram.events) == before:
            if time.monotonic() > end:
                missed.append(name + ": nobody has entered")
                return
            await asyncio.sleep(0.3)
        await asyncio.sleep(5)
        await ui.placed()
        await step(name + "-chats")

    async def turned(dark, name):
        scheme.write_text("1" if dark else "0")
        await asyncio.sleep(3)
        await ui.shot(name)

    if turn in ("keep", "theme"):
        await enter("first")
        tab = ("Профиль", "Profile")
        await step("look", tab, say("lng_settings_section_chat_settings", ""))
        wanted = ("Как в Telegram",) if turn == "keep" else (say("lng_settings_theme_classic", "Классика"), "Классика")
        for _ in range(12):
            if ui.find(wanted):
                break
            await ui.wheel(5)
        await step("look-chosen", wanted)
        if turn == "keep":
            # The app starts itself anew: another process, not the one of the stand.
            await ui.press(say("lng_settings_restart_now", "Перезапустить"), "Перезапустить")
        await asyncio.sleep(3)
        await restart(True)
        await ui.placed()
        await step("look-telegram")
        await step("second-menu", ("Главное меню", say("lng_main_menu", "Главное меню"), "Main menu"))
        # The arrow by the name has no name of its own; the window is placed, so is the arrow.
        subprocess.run(["xdotool", "mousemove", "259", "211", "sleep", "0.3", "click", "1"], check=True)
        await asyncio.sleep(1.5)
        await ui.shot("second-list")
        await step("second-account", (say("lng_menu_add_account", "Добавить аккаунт"), "Добавить аккаунт"))
        telegram.log_out()
        await restart(True)
        await asyncio.sleep(10)
        await ui.shot("logged-out")
        telegram.out = False
        await restart(True)
        await ui.shot("logged-out-restarted")
        await enter("again")
        return missed

    if turn == "chosen":
        telegram.waiting = []  # Nobody scans the code yet.
        await restart(True)
        await ui.placed()
        await step("before-qr", begin)
        await step("before-settings", (say("lng_menu_settings", "Настройки"), "Настройки", "НАСТРОЙКИ"))
        for _ in range(12):
            if ui.find((say("lng_settings_theme_classic", "Классическая"),)):
                break
            await ui.wheel(5)
        await step("before-classic", (say("lng_settings_theme_classic", "Классическая"), "Классическая"))
        await turned(True, "before-turned-dark")
        await restart(True)
        await enter("signed")
        await turned(False, "signed-system-light")  # The classic one is here again.
        await turned(True, "signed-system-dark")
        return missed

    await restart(False)
    await ui.shot("start")
    if turn == "switch":
        await turned(True, "start-turned-dark")
        await turned(False, "start-turned-light")
        await turned(True, "start-dark-again")
    await ui.keys("Return")
    await asyncio.sleep(4)
    await ui.shot("qr")
    await ui.keys("Return")
    await asyncio.sleep(2)
    await ui.typed(NUMBER[1:])
    await asyncio.sleep(1)
    await ui.shot("number")
    if turn == "switch":
        await turned(False, "number-turned-light")
        await turned(True, "number-turned-dark")
    await ui.keys("Return")
    await asyncio.sleep(4)
    await ui.shot("code")
    await ui.typed("11111")
    await asyncio.sleep(3)
    await ui.shot("code-wrong")
    await ui.typed(RIGHT)
    await asyncio.sleep(4)
    await ui.shot("password")
    await restart(True)
    await enter("signed")
    await turned(False, "signed-system-light")
    await turned(True, "signed-system-dark")
    return missed
