"""A walk over the app's screens, one picture and the names on it for each. What does not open is told, the walk goes on.

The platform gives `ui`: press(*texts), shot(name), keys(*names), typed(text), wheel(times), again(), placed(),
size(width, height), point(right, up): a press at the words «О программе» in the menu's last line.
"""
import asyncio
import os
import time

import telenok_stand_server

NUMBER, RIGHT, HASH = "70001234567", "24680", "stand-code"
FAILED = telenok_stand_server.RpcError


def prepare(telegram):
    """The entrance by a number with a code and a password, an unknown message, an advertisement."""
    telegram.waiting = []
    telegram.refused_number = True

    def send_code(session, query):
        if telegram.refused_number:
            telegram.refused_number = False
            raise FAILED("PHONE_NUMBER_INVALID")
        return {"_": "auth.sentCode", "type": {"_": "auth.sentCodeTypeApp", "length": len(RIGHT)},
                "phone_code_hash": HASH}

    def sign_in(session, query):
        raise FAILED("SESSION_PASSWORD_NEEDED" if query.get("phone_code") == RIGHT else "PHONE_CODE_INVALID")

    def algo():
        return {"_": "passwordKdfAlgoSHA256SHA256PBKDF2HMACSHA512iter100000SHA256ModPow", "salt1": os.urandom(8),
                "salt2": os.urandom(8), "g": 3, "p": telegram.prime.to_bytes(256, "big")}

    def password(session, query):
        entered = session.key.permanent.person is not None
        return {"_": "account.password", "new_algo": algo(), "secure_random": os.urandom(32),
                "new_secure_algo": {"_": "securePasswordKdfAlgoUnknown"}, **({} if entered else {
                    "has_password": True, "current_algo": algo(), "srp_id": 1,
                    "srp_B": pow(3, 12345678901234567890, telegram.prime).to_bytes(256, "big")})}

    telegram.on_auth_sendCode, telegram.on_auth_signIn = send_code, sign_in
    telegram.on_auth_cancelCode = lambda session, query: True
    telegram.on_account_getPassword = password
    telegram.on_account_getPrivacy = lambda session, query: {
        "_": "account.privacyRules", "rules": [{"_": "privacyValueAllowAll"}]}
    now = int(time.time())
    telegram.on_account_getAuthorizations = lambda session, query: {
        "_": "account.authorizations", "authorization_ttl_days": 180, "authorizations": [{
            "_": "authorization", "current": True, "hash": 0, "device_model": "Stand", "platform": "Desktop",
            "system_version": "1", "api_id": 1, "app_name": "Telenok", "app_version": "0.1.3", "date_created": now,
            "date_active": now, "ip": "127.0.0.1", "country": "Spain", "region": ""}]}
    # A free search: with nothing typed the app must still show no news of Telegram.
    def flood(session, query):
        if os.environ.get("POSTS_FAIL") == "1":
            raise FAILED("STAND_NOT_SUPPORTED")
        return {"_": "searchPostsFlood", "query_is_free": True, "total_daily": 10, "remains": 10, "stars_amount": 10}

    telegram.on_channels_checkSearchPostsFlood = flood
    telegram.on_channels_searchPosts = lambda session, query: (
        telegram.event("posts asked", query=query.get("query")), {"_": "messages.messages"})[1]
    talk = telegram.talk
    telegram.talk = lambda person: [{**one, "message": "", "media": {"_": "messageMediaUnsupported"}} if i == 0 else one
                                    for i, one in enumerate(talk(person))]


async def walk(ui, telegram, whom):
    """Returns what did not open."""
    missed = []
    say = lambda key, spare: (telegram.russian.get(key) or {}).get("value", spare)

    async def step(name, *presses, close=0, wheel=0):
        """Each press is a text or several to choose from. `wheel` more pictures, each lower than the one before."""
        try:
            for one in presses:
                if one == "wheel":
                    await ui.wheel(40)
                    continue
                await ui.press(*((one,) if isinstance(one, str) else one))
            await ui.shot(name)
        except Exception as error:  # The platforms have failures of their own.
            missed.append("%s: %s" % (name, error))
            print("MISSED", name, error, flush=True)
            await ui.shot("missed-" + name)
            wheel = 0
        for i in range(wheel):
            await ui.wheel(9)
            await ui.shot("%s-%d" % (name, i + 2))
        for _ in range(close):
            await ui.keys("Escape")

    begin = (say("lng_start_msgs", "Начать общение"), "Start Messaging")
    by_number = (say("lng_intro_qr_skip", "Войти по номеру телефона"), "Войти по номеру телефона",
                 "Вход по номеру телефона", "Log in using phone number", "Log in by phone number")
    await step("entrance-start")
    await step("entrance-qr", begin)
    await step("entrance-number", by_number)
    await ui.typed(NUMBER[1:])
    await ui.keys("Return")
    await asyncio.sleep(3)
    await step("entrance-number-wrong")
    await ui.keys("Return")
    await asyncio.sleep(3)
    await step("entrance-code")
    await ui.typed("11111")
    await asyncio.sleep(3)
    await step("entrance-code-wrong")
    await ui.typed(RIGHT)
    await asyncio.sleep(4)
    await step("entrance-password")

    telegram.waiting = list(telegram.people)
    await ui.again()
    await step("entrance-again", begin)
    end = time.monotonic() + 40
    while not any(one["event"] == "entered" for one in telegram.events):
        if time.monotonic() > end:
            return missed + ["nobody has entered"]
        await asyncio.sleep(0.3)
    await asyncio.sleep(5)
    await ui.placed()

    await step("chats")
    await step("chat", whom)
    await step("chat-attach", (say("lng_attach", "Прикрепить"), "Прикрепить файл"), close=1)
    await step("chat-menu", ("Меню чата", say("lng_chat_menu", "Меню чата"), "Chat menu", "More"), close=1)
    await step("chat-info", (say("lng_context_view_profile", "Профиль"), "Chat info", whom), close=2)
    await step("search-empty", ("Поиск", say("lng_dlg_filter", "Поиск"), "Search"))
    await ui.typed("qzxw")
    await asyncio.sleep(2)
    await step("search-nothing")
    for _ in range(3):
        await ui.keys("Escape")
    await ui.size(1500, 700)  # The tab of posts is out of a narrow list.
    await step("search-tabs", ("Поиск", "Search"))
    await ui.typed("q")  # The tabs come with the first letter.
    await asyncio.sleep(1)
    await step("search-posts-typed", ("Посты", "Публичные посты"))
    await ui.keys("BackSpace")
    await asyncio.sleep(2)
    await step("search-posts-empty")
    await ui.typed("qzxw")
    await asyncio.sleep(3)
    await step("search-posts")
    for i in range(3):
        await ui.keys("Escape")
        await ui.shot("search-escape-%d" % (i + 1))
    if any(one["event"] == "posts asked" and not one["query"] for one in telegram.events):
        missed.append("posts are asked for with nothing typed: the news of Telegram")
    await ui.size(960, 700)
    await step("calls", ("Звонки", say("lng_menu_calls", "Звонки")), close=1)
    await step("write", ("Новое сообщение", "Написать", "New Message"), close=1)

    tab = (("Профиль", "Profile"),)
    await step("settings", *tab, wheel=1, close=3)
    for name, presses in (
            ("phone", (tab[0], "Мой аккаунт", "Изменить")), ("export", (tab[0], say("lng_settings_advanced", ""), "wheel",
                                                                 say("lng_settings_export_data", "Экспорт данных из Telegram"))),
            ("shortcuts", (tab[0], say("lng_settings_section_chat_settings", ""), "wheel",
                           say("lng_settings_shortcuts", "Сочетания клавиш"))),
            ("sessions", (tab[0], say("lng_settings_section_privacy", ""), say("lng_settings_show_sessions", "Активные сеансы"))),
            ("peer-to-peer", (tab[0], say("lng_settings_section_privacy", ""), say("lng_settings_calls", "Звонки"))),
            ("connection", (tab[0], say("lng_settings_advanced", ""), say("lng_settings_connection_type", "Тип соединения")))):
        await step("inside-" + name, *presses, wheel=1)
        if name == "export":  # A panel of its own, Escape is not for it.
            await step("inside-export-closed", ("Отмена", "Cancel"))
        for _ in range(4):
            await ui.keys("Escape")
    for name, keys, wheels in (
            ("account", ("lng_settings_my_account", "lng_settings_information"), 2),
            ("notifications", ("lng_settings_section_notify",), 3),
            ("privacy", ("lng_settings_section_privacy",), 4),
            ("chats", ("lng_settings_section_chat_settings",), 5),
            ("advanced", ("lng_settings_advanced",), 4),
            ("devices", ("lng_settings_section_devices",), 1),
            ("battery", ("lng_settings_power_menu",), 0),
            ("language", ("lng_settings_language",), 0)):
        for _ in range(3):
            await ui.keys("Escape")
        await step("settings-" + name, *tab, tuple(say(key, key) for key in keys), wheel=wheels)
    for _ in range(3):
        await ui.keys("Escape")
    await step("menu", ("Главное меню", say("lng_main_menu", "Главное меню"), "Main menu"))
    await ui.point(-1, 24)  # The line of the version has no name of its own: right at the bottom of the menu.
    await step("about", wheel=1)
    await step("licenses", "Лицензии", close=3)
    return missed
