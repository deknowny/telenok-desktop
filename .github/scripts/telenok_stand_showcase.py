"""The stand's server for one large picture: Telegram's own Russian strings, or the app's English ones, and chats of
invented people."""
import os
import re
import time

import telenok_stand_server

ENTRY = re.compile(r'^"([a-z0-9_]+)(?:#([a-z]+))?" = "((?:[^"\\]|\\.)*)";$')
NAMES = {1000001: "Вадим", 1000002: "Лена"}
CHATS = (("Аня", "Встречаемся у метро в семь?"), ("Папа", "Дозвонился с первого раза, слышно отлично"),
         ("Костя", "Скинул фотографии с катка"), ("Марина", "Спасибо, получилось очень вкусно"),
         ("Игорь", "Завтра в силе, билеты у меня"), ("Соня", "Включи серию, она короткая"),
         ("Тимур", "Поставил на ноутбук, всё на месте"), ("Бабушка", "С наступающим! Ждём вас первого"),
         ("Олег", "Ключи оставил у консьержа"), ("Даша", "А ёлку уже нарядили?"),
         ("Миша", "Партию вечером?"), ("Вера", "Рецепт отправлю позже"), ("Гриша", "Доехал, всё хорошо"),
         ("Ника", "Посмотри, какой кот"))
TALK = ("Ты уже поставил Телёнок на компьютер?", "Да, только что. Все чаты на месте",
        "А позвонить с него можно?", "Можно, прямо из чата",
        "Здорово. Вечером дома?", "Да, с семи",
        "Тогда вечером созвонимся", "Давай в восемь, я наберу")
LANGUAGE = os.environ.get("SHOWCASE_LANGUAGE") or "ru"
if LANGUAGE == "en":
    NAMES = {1000001: "Victor", 1000002: "Emma"}
    CHATS = (("Alice", "Shall we meet by the station at seven?"), ("Dad", "Got through right away, I hear you well"),
             ("Kevin", "Sent you the photos from the rink"), ("Molly", "Thank you, it turned out delicious"),
             ("Isaac", "Tomorrow is on, I have the tickets"), ("Sophie", "Put the episode on, it's short"),
             ("Theo", "Installed it on my laptop, all is here"), ("Grandma", "Happy holidays! See you on the first"),
             ("Oliver", "Left the keys at the front desk"), ("Daisy", "Is your tree up already?"),
             ("Mike", "A game tonight?"), ("Vera", "I'll send the recipe later"), ("Greg", "Got home, all is well"),
             ("Nina", "Look at this cat"))
    TALK = ("Have you installed Telenok on your computer yet?", "Yes, just now. All my chats are here",
            "Can you call from it?", "Yes, right from the chat",
            "Great. Are you home tonight?", "Yes, from seven",
            "Let's talk tonight then", "I'll call you at eight")


def strings(path):
    """Key by key, the plural forms together, as Telegram sends them."""
    plain, plural = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        found = ENTRY.match(line)
        if not found:
            continue
        key, form, value = found.groups()
        value = re.sub(r"\\(.)", lambda one: "\n" if one[1] == "n" else one[1], value)
        if form:
            plural.setdefault(key, {})[form + "_value"] = value
        else:
            plain[key] = value
    result = {key: {"_": "langPackString", "key": key, "value": value} for key, value in plain.items()}
    for key, forms in plural.items():
        forms.setdefault("other_value", next(iter(forms.values())))
        result[key] = {"_": "langPackStringPluralized", "key": key, **forms}
    return result


class Telegram(telenok_stand_server.Telegram):
    def __init__(self, *more, russian=None):
        super().__init__(*more)
        self.russian = russian
        self.crowd = [name for name, _ in CHATS]

    def on_help_getConfig(self, session, query):
        return {**super().on_help_getConfig(session, query), "suggested_lang_code": LANGUAGE, "lang_pack_version": 1,
                "base_lang_pack_version": 1}

    def on_langpack_getLanguage(self, session, query):
        return next(one for one in self.on_langpack_getLanguages(session, query)
                    if one["lang_code"] == query["lang_code"])

    def on_langpack_getLangPack(self, session, query):
        russian = query["lang_code"] == "ru"
        self.event("strings asked", language=query["lang_code"])
        return {"_": "langPackDifference", "lang_code": query["lang_code"], "from_version": 0, "version": 1,
                "strings": list(self.russian.values()) if russian else []}

    def on_langpack_getStrings(self, session, query):
        return [self.russian[key] for key in query["keys"] if key in self.russian] \
            if query["lang_code"] == "ru" else []

    def user(self, person, viewer):
        result = super().user(person, viewer)
        if person in NAMES:
            result["first_name"] = NAMES[person]
            result.pop("last_name")
        return result

    def crowd_message(self, i):
        return {**super().crowd_message(i), "message": CHATS[i][1], "date": int(time.time()) - 1500 * (i + 1)}

    def talk(self, person):
        lines = super().talk(person)
        return [{**one, "message": text} for one, text in zip(lines, TALK[::-1])]
