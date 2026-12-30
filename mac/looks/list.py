#!/usr/bin/env python3
"""Every kind of row the list of chats has, the bar under it and the mark in the menu bar: list.py <app> <api.tl> <prime.cpp> <ru.strings> <out> <ru|en> [film].

The archive with stories in it, bots with the button of their app (pinned, not pinned, unread, chosen), a mention, a reaction,
a draft, somebody typing, a group with topics, a picture in the text, no sound; the row under the pointer, a narrow and a wide
column, both themes. Every person is invented. The stand is mac/stand/run.py's. Only on a runner of CI.
"""
import asyncio
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "stand")]
import run as stand  # noqa: E402
import scenes  # noqa: E402
from telenok_stand_server import DC  # noqa: E402

X, Y, WIDE, HIGH = 180, 45, 1180, 880
if os.environ.get("STORE_SCREEN"):  # 1152x720: nearly all of it, the Dock is hidden.
    X, Y, WIDE, HIGH = 26, 36, 1100, 604
# The cards of whole windows: the window as it is taken, and how old a chat may be to be in the list, so that no row is under the bar.
WINDOWS = {"six": ((126, 60, 900, 604), 34), "full": ((126, 60, 900, 604), 999), "about": ((126, 60, 900, 604), 999), "many": ((126, 60, 900, 604), 999), "laptop": ((0, 30, 960, 570), 47)}
WINDOWS["screens"] = ((26, 36, 1100, 684), 999)
WINDOWS["button"] = ((126, 60, 900, 604), 999)
WINDOWS["feed"] = ((126, 60, 900, 604), 999)
WINDOWS["appear"] = ((26, 32, 1100, 660), 999)
WINDOWS["pins"] = ((26, 32, 1000, 676), 999)
WINDOWS["fresh"] = WINDOWS["upgrade"] = WINDOWS["over"] = ((26, 32, 1000, 676), 999)
APPS = {"stand_cafe": ("Durger King", "https://webappcontent.telegram.org/cafe/")}  # Telegram's own example of a mini app; one more from outside: "<name>|<address>".
if os.environ.get("STAND_APP"):
    APPS["stand_own"] = tuple(os.environ["STAND_APP"].split("|", 1))
STORES = ("store", "cards", *WINDOWS)
# Every screen of the settings by its own link, to be looked at: is there anything of somebody else's. "+" stands over the window and is closed with Escape.
SCREENS = """edit edit/username +change-number devices folders folders/new privacy privacy/phone privacy/calls privacy/p2p privacy/forwards privacy/profile-photos privacy/bio privacy/birthday privacy/gifts
privacy/blocked privacy/passcode privacy/two-step privacy/email privacy/auto-delete privacy/data-settings privacy/saved-music +privacy-policy chat language translation/do-not-translate appearance appearance/text-size
appearance/wallpapers appearance/color-theme appearance/stickers-and-emoji appearance/stickers-and-emoji/emoji data data/storage data/network data/auto-download data/proxy +data/proxy/add notifications
notifications/private-chats notifications/groups notifications/channels notifications/stories notifications/reactions notifications/sound calls my-stories search +premium +stars +ton +send-gift +business ask-question +faq +../plugins""".split()
USER, GROUP = 3000001, 4000001
WORDS = {
    "ru": {"Лена": "Лена", "bots": ("Погода", "Кино рядом", "Такси"), "news": "Каток на Патриках", "draft": "Марина", "typing": "Игорь",
           "topics": "Дачный посёлок", "picture": "Костя", "quiet": "Книжный клуб", "archive": ("Старый двор", "Домовой чат", "Подписки"),
           "said": ("Завтра ясно, минус четыре. Возьмите шапку и перчатки, к вечеру ветер", "Вечером три новых фильма, начало в семь и в девять",
                    "Машина приедет через шесть минут"), "group": "Приходите все, лёд уже залили, коньки можно взять на месте",
           "wrote": "Я думаю, лучше поехать в субботу утром, пока дороги свободны", "last": "Хорошо, до завтра", "threads": ("Дороги", "Свет и вода", "Праздники"),
           "thread": "Снег уберут до обеда, проезд откроют с двух сторон", "photo": "Вот что получилось с катка", "book": "Встречаемся в четверг, читаем третью главу",
           "folders": ("Работа", "Друзья"), "side": ("Личное", "Работа", "Каналы", "Боты")},
    "en": {"Лена": "Lena", "bots": ("Weather", "Cinema Nearby", "Taxi"), "news": "Skating on Sunday", "draft": "Marina", "typing": "Igor",
           "topics": "Lake Village", "picture": "Kostya", "quiet": "Book Club", "archive": ("Old Yard", "House Chat", "Subscriptions"),
           "said": ("Clear tomorrow, four below. Take a hat and gloves, it gets windy by the evening", "Three new films tonight, at seven and at nine",
                    "Your car will be here in six minutes"), "group": "Come all of you, the ice is ready and skates can be hired there",
           "wrote": "I think we should leave on Saturday morning while the roads are free", "last": "Good, see you tomorrow", "threads": ("Roads", "Light and Water", "Holidays"),
           "thread": "The snow will be cleared before noon, both ways will be open", "photo": "Here is what came out of the rink", "book": "We meet on Thursday and read chapter three",
           "folders": ("Work", "Friends"), "side": ("Personal", "Work", "Channels", "Bots")}}


# The App Store's cards: the people, channels and pictures of the iPhone's own cards (looks/people).
# (id, name, picture, what they wrote last, minutes ago, more); ids from 100 are groups, from 110 channels.
PEOPLE = {
    "ru": {"lena": "Ника Разметкина", "me": "Вадим", "rows": (
        (100, "Друзья с универа", "coffee", "Приходите все, места хватит", 12, {}),
        (1, "Ольга Воробьёва", "fox", "Спасибо большое!", 6, {}),
        (110, "Путешествия налегке", "travel", "Город на воде: вместо улиц — каналы, вместо такси — лодки. Лучшее время для прогулки — раннее утро, пока не проснулись туристы.", 21, {}),
        (0, "Артём Смирнов", None, "Звучит здорово", 34, {}),
        (3, "Тимур Михайлов", "kitten", "Захватишь колонку в субботу?", 47, {"unread_count": 1, "read_inbox_max_id": 0}),
        (2, "Роман Волков", "bike", "Сейчас не могу, наберу позже", 58, {}),
        (111, "Наука простыми словами", "science", "Чашка Петри через три дня: каждая белая точка это колония бактерий", 73, {"unread_count": 4, "read_inbox_max_id": 0}),
        (4, "Иван Высоцкий", "sunset", "Как дети?", 88, {}),
        (112, "Рецепты за 15 минут", "recipes", "Тёплый салат со шпинатом и фетой: пять минут на всё", 104, {}),
        (5, "Дарья Соколова", "leaves", "Билеты у меня, до воскресенья", 126, {})),
        "folders": ("Личное", "Друзья", "Каналы", "Работа"),
        "talk": ((52, False, "Привет! Отпуск дали с шестого 🎉"), (47, False, "Смотри, какой вид нашла", "venice"), (44, True, "Красота. А жить где?"),
                 (41, False, "Уже нашла, с балконом, пять минут до воды"), (38, True, "Тогда беру билеты на седьмое"), (4, False, "Всё, пакую чемодан")),
        "olga": ((64, False, "Как съездили?"), (61, True, "Сказка! Вот наша улица", "street"), (57, False, "Ого! А кафе внизу то самое?"),
                 (54, True, "Да, завтракали там каждый день"), (12, True, "Отправил тебе весь список мест"), (6, False, "Спасибо большое!")),
        "lake": ((139, False, "Нашла озеро в двух часах от города", "clouds"), (137, True, "Ничего себе! Поехали в воскресенье?"), (134, False, "Давай, на утренней электричке"),
                 (130, True, "Я тогда беру термос и бутерброды"), (126, False, "Билеты у меня, до воскресенья")),
        "post": "Утро в горах. Ради такого вида стоит вставать в пять. Дальше поезд вдоль озера и замок у самой воды", "accounts": ("Вадим, работа", "Мастерская", "Клуб походов", "Фотопроект", "Дача"),
        "group": ((3, 58, "Всем привет! В субботу собираемся?"), (4, 55, "Я за, только не раньше одиннадцати"), (0, 52, "Мы с Никой точно будем"), (5, 47, "Возьму настолки и гитару"),
                  (3, 41, "Со мной двое друзей, можно?"), (0, 38, "Конечно! Чем больше, тем лучше"), (2, 30, "Пирог с меня, яблочный"), (1, 12, "Приходите все, места хватит"))},
    "en": {"lena": "Nika Marks", "me": "Vadim", "rows": (
        (100, "College Friends", "coffee", "There's room for everyone", 12, {}),
        (1, "Lily Baker", "fox", "Thank you so much!", 6, {}),
        (110, "Travel Light", "travel", "A city on the water: canals for streets, boats for taxis. The best time for a walk is early morning, before the tourists wake up.", 21, {}),
        (0, "Sam Smith", None, "Sounds great", 34, {}),
        (3, "Grace Cooper", "kitten", "Can you bring the speaker?", 47, {"unread_count": 1, "read_inbox_max_id": 0}),
        (2, "Kate Evans", "bike", "Can't talk now, I'll call you later", 58, {}),
        (111, "Science Made Simple", "science", "A Petri dish after three days: every white dot is a colony of bacteria", 73, {"unread_count": 4, "read_inbox_max_id": 0}),
        (4, "Nora Miller", "sunset", "How are the kids?", 88, {}),
        (112, "15-Minute Recipes", "recipes", "A warm salad with spinach and feta: five minutes for everything", 104, {}),
        (5, "Sophia Clark", "leaves", "I have the tickets, see you Sunday", 126, {})),
        "folders": ("Personal", "Friends", "Channels", "Work"),
        "talk": ((52, False, "Hi! I got my days off from the sixth 🎉"), (47, False, "Look at the view I found", "venice"), (44, True, "Beautiful. And where do we stay?"),
                 (41, False, "Found a place too, five minutes from the water"), (38, True, "Then I'm getting tickets for the seventh"), (4, False, "OK, I'm packing")),
        "olga": ((64, False, "How was the trip?"), (61, True, "A fairy tale! This is our street", "street"), (57, False, "Wow! Is that the café downstairs?"),
                 (54, True, "Yes, we had breakfast there every day"), (12, True, "I've sent you the whole list of places"), (6, False, "Thank you so much!")),
        "lake": ((139, False, "Found a lake two hours from the city", "clouds"), (137, True, "Wow! Shall we go on Sunday?"), (134, False, "Yes, let's take the morning train"),
                 (130, True, "Then I'll bring a thermos and sandwiches"), (126, False, "I have the tickets, see you Sunday")),
        "post": "Morning in the mountains. This view is worth getting up at five. Then a train along the lake and a castle by the water", "accounts": ("Vadim, work", "Workshop", "Hiking Club", "Photo Project", "Summer House"),
        "group": ((3, 58, "Hi everyone! Are we meeting on Saturday?"), (4, 55, "I'm in, just not before eleven"), (0, 52, "Nika and I will be there"), (5, 47, "I'll bring board games and a guitar"),
                  (3, 41, "Two friends are with me, is that OK?"), (0, 38, "Of course! The more the merrier"), (2, 30, "I'm baking a pie, an apple one"), (1, 12, "There's room for everyone"))}}
PICTURES = {one.stem: one.read_bytes() for one in sorted((Path(__file__).resolve().parent / "people").glob("*.jpg"))}
MOVIE = (Path(__file__).resolve().parent / "people" / "castle.mp4").read_bytes()
DOODLE = (Path(__file__).resolve().parent / "doodle.png").read_bytes()  # The pattern of the iPhone's own dark chat.
FEELINGS, PATTERN, TALKS = ("🎉", "❤️", "🔥"), 9400, 50  # What a post is answered with; the pattern's file; the channel's discussion.
FILM, FACE, SENT = 790000, 800000, 810000  # A picture's number: of a person or a channel, inside a message.


def picture(side=320):
    """A picture of the runner's own for the messages and the stories."""
    small = Path(os.environ["RUNNER_TEMP"]) / "small.jpg"
    subprocess.run(["sips", "-Z", str(side), "-s", "format", "jpeg", str(Path.home() / "wallpaper.jpg"), "--out", str(small)], check=False, capture_output=True)
    return small.read_bytes() if small.exists() else b""


# The feed's own trial: channel -> older posts (minutes before the newest one, words, picture). What must not be in the feed says so in capitals.
FEED = {
    "ru": {110: ((34, "Плот из тростника держится на воде без единого гвоздя: стебли вяжут слоями, а верхний меняют каждые три месяца.", "canal"),
                 (260, "Ночной поезд дешевле гостиницы: ложишься в одном городе, просыпаешься в другом, и целый день впереди.", "train")),
           111: ((4, "Лёд скользкий не из-за давления конька: на его поверхности всегда есть тонкий подвижный слой, даже на морозе.", None),
                 (9, "Осьминог пробует мир на вкус щупальцами: в каждой присоске тысячи рецепторов, и мозг узнаёт о находке последним.", "pond"),
                 (13, "выше ссылка на статью, ФРАГМЕНТ", None),
                 (17, "Молния нагревает воздух до тридцати тысяч градусов. Это в пять раз горячее поверхности Солнца, но длится меньше мгновения.", None),
                 (22, "Самое старое дерево на Земле проросло раньше, чем построили пирамиды. Его точное место держат в секрете.", "leaves"),
                 (26, "Голуби различают картины Моне и Пикассо. Их этому научили за несколько недель, угощая зерном за верный ответ.", None),
                 (1500, "Вода из крана в среднем проходит путь от озера до стакана за двое суток, большую часть времени она стоит в резервуаре.", None)),
           112: ((90, "Хлеб на сковороде: стакан кефира, два стакана муки, соль и сода. По семь минут с каждой стороны под крышкой.", "recipes"),)},
    "en": {110: ((34, "A reed raft floats without a single nail: the stems are tied in layers, and the top one is changed every three months.", "canal"),
                 (260, "A night train is cheaper than a hotel: you fall asleep in one city, wake up in another, and the whole day is ahead.", "train")),
           111: ((4, "Ice is not slippery because of the skate's pressure: its surface always has a thin moving layer, even in hard frost.", None),
                 (9, "An octopus tastes the world with its arms: every sucker has thousands of receptors, and the brain is the last to know.", "pond"),
                 (13, "update: the link is above, FRAGMENT", None),
                 (17, "Lightning heats the air to thirty thousand degrees. That is five times hotter than the surface of the Sun, for less than a blink.", None),
                 (22, "The oldest tree on Earth sprouted before the pyramids were built. Its exact place is kept secret.", "leaves"),
                 (26, "Pigeons can tell Monet from Picasso. They learned it in a few weeks, with grain for every right answer.", None),
                 (1500, "Tap water takes two days on average from the lake to the glass, and most of that time it stands in a reservoir.", None)),
           112: ((90, "Bread in a pan: a glass of kefir, two of flour, salt and soda. Seven minutes on each side under a lid.", "recipes"),)}}


def stripped(jpeg):
    """The tiny picture that comes inside a message, as Telegram packs it: its height, its width and the scan of a usual JPEG."""
    import io
    from PIL import Image
    if not jpeg:
        return b""
    one = Image.open(io.BytesIO(jpeg)).convert("RGB")
    one.thumbnail((40, 40))
    packed = io.BytesIO()
    one.save(packed, "JPEG", quality=20, subsampling=2)
    data = packed.getvalue()
    scan = data.index(b"\xff\xda")
    return bytes((1, one.height, one.width)) + data[scan + 2 + int.from_bytes(data[scan + 2:scan + 4], "big"):-2]


class Telegram(scenes.Telegram):
    language = "ru"
    jpeg = tiny = b""
    typing = store = False
    size = (320, 200)

    def words(self):
        w = WORDS[self.language]
        return w

    def bounded(self, messages, query, peer):
        high, low = query["max_id"] or 1 << 31, query["min_id"]
        if query["offset_id"] and query["add_offset"] >= 0:
            high = min(high, query["offset_id"])
        inside = [one for one in messages if low < one["id"] < high]
        more = {"_": "messages.channelMessages", "pts": 1, "count": len(messages), "topics": []} if peer["_"] == "peerChannel" else {"_": "messages.messages", "topics": []}
        return {**more, "messages": inside, "users": self.users(self.people[0]), "chats": self.chats()}

    def on_channels_getFullChannel(self, session, query):
        """Without an answer the app takes the group for one that is closed to the person."""
        number = query["channel"]["channel_id"]
        return {"_": "messages.chatFull", "chats": self.chats(), "users": self.users(self.me(session)), "full_chat": {
            "_": "channelFull", "id": number, "about": "", "participants_count": 40, "can_view_participants": True, "read_inbox_max_id": 5999, "read_outbox_max_id": 5999,
            "unread_count": 0, "chat_photo": {"_": "photoEmpty", "id": 0}, "notify_settings": {"_": "peerNotifySettings"}, "bot_info": [], "pts": 1}}

    def on_channels_getParticipant(self, session, query):
        me = self.me(session)
        return {"_": "channels.channelParticipant", "chats": self.chats(), "users": self.users(me),
                "participant": {"_": "channelParticipantSelf", "user_id": me, "inviter_id": me, "date": self.began - 86400}}

    def on_messages_report(self, session, query):
        """One reason to choose from, then it is taken."""
        if not query.get("option"):
            return {"_": "reportResultChooseOption", "title": "Report", "options": [{"_": "messageReportOption", "text": "Reason one", "option": b"1"}]}
        self.reported = getattr(self, "reported", 0) + 1
        return {"_": "reportResultReported"}

    def on_messages_getReplies(self, session, query):
        last = next(one for one in self.rows()[0] if one[1]["id"] == 5005)
        messages = [last[1]] if query["msg_id"] in (11, 5005) else []
        return self.bounded(messages, query, last[0])

    def user_peer(self, i):
        return {"_": "peerUser", "user_id": USER + i}

    def group_peer(self, i):
        return {"_": "peerChannel", "channel_id": GROUP + i}

    def photo(self, number):
        return {"_": "messageMediaPhoto", "photo": {"_": "photo", "id": 700 + number, "access_hash": 1, "file_reference": b"stand", "date": self.began,
                                                   "dc_id": DC, "sizes": [{"_": "photoStrippedSize", "type": "i", "bytes": self.tiny}, {"_": "photoSize", "type": "m", "w": self.size[0], "h": self.size[1], "size": len(self.jpeg)}]}}

    def rows(self):
        """(peer, message, dialog's more), the newest first; the archive's own rows apart."""
        w, now, list_, archived = self.words(), self.began, [], []

        def add(to, peer, number, ago, text, message=None, **dialog):
            to.append((peer, {"_": "message", "id": number, "from_id": peer if peer["_"] == "peerUser" else self.user_peer(8), "peer_id": peer,
                              "date": now - 60 * ago, "message": text, **(message or {})},
                       {"_": "dialog", "peer": peer, "top_message": number, "read_inbox_max_id": number, "read_outbox_max_id": number,
                        **({"pts": 1} if peer["_"] == "peerChannel" else {}), **dialog}))
        add(list_, self.user_peer(0), 5001, 3, w["said"][0], pinned=True)
        add(list_, self.user_peer(1), 5002, 5, w["said"][1])
        add(list_, self.user_peer(2), 5003, 8, w["said"][2], unread_count=3, read_inbox_max_id=0)
        add(list_, self.group_peer(0), 5004, 12, w["group"], unread_count=12, read_inbox_max_id=0, unread_mentions_count=1, unread_reactions_count=1)
        add(list_, self.group_peer(1), 5005, 15, w["thread"], message={"reply_to": {"_": "messageReplyHeader", "forum_topic": True, "reply_to_msg_id": 11}}, unread_count=5, read_inbox_max_id=0)
        add(list_, self.user_peer(3), 5006, 21, w["wrote"], draft={"_": "draftMessage", "message": w["wrote"], "date": now - 1260})
        add(list_, self.user_peer(4), 5007, 26, w["last"])
        add(list_, self.user_peer(5), 5008, 33, w["photo"], message={"media": self.photo(1)})
        add(list_, self.group_peer(2), 5009, 45, w["book"], notify_settings={"_": "peerNotifySettings", "mute_until": 2147483647}, unread_count=128, read_inbox_max_id=0)
        for i in range(3):
            add(archived, self.group_peer(3 + i) if i else self.user_peer(6), 5100 + i, 200 + 90 * i, w["last"], folder_id=1,
                unread_count=9 * i, read_inbox_max_id=0 if i else 5100)
        return list_, archived

    def users(self, person):
        w = self.words()
        names = (*w["bots"], w["draft"], w["typing"], w["picture"], w["archive"][0], "", "Соня" if self.language == "ru" else "Sonya")
        more = [{"_": "user", "id": USER + i, "access_hash": 5, "first_name": name, "status": {"_": "userStatusRecently"},
                 **({"bot": True, "bot_info_version": 1, "bot_has_main_app": True, "username": "stand%dbot" % i} if i < 3 else {}),
                 **({"stories_max_id": {"_": "recentStory", "max_id": 1}} if i in (4, 6) else {}), **({"stories_hidden": True} if i == 6 else {})}
                for i, name in enumerate(names) if name]
        return super().users(person) + more

    def chats(self):
        w = self.words()
        names = (w["news"], w["topics"], w["quiet"], None, *w["archive"][1:])
        return [{"_": "channel", "id": GROUP + i, "access_hash": 6, "title": name, "photo": {"_": "chatPhotoEmpty"}, "date": self.began - 86400 * 30, "megagroup": True,
                 "participants_count": 40, **({"forum": True} if i == 1 else {}), **({"stories_max_id": {"_": "recentStory", "max_id": 1}, "stories_hidden": True} if i > 3 else {})}
                for i, name in enumerate(names) if name]

    def on_help_getAppConfig(self, session, query):
        """Telegram's own news is allowed, as to people with Premium: Telegram then has a fourth tab, Telenok must not."""
        answer = super().on_help_getAppConfig(session, query)
        answer["config"]["value"].append({"_": "jsonObjectValue", "key": "news_feed", "value": {"_": "jsonString", "value": "enabled"}})
        return answer

    def crowd_message(self, i):
        message = super().crowd_message(i)
        return {**message, "message": "Купил мандарины, вечером заеду" if self.language == "ru" else "Bought some tangerines, I'll drop by tonight"} if self.store else message

    def user(self, person, viewer):
        result = super().user(person, viewer)
        if self.language == "en" and person == scenes.LENA:
            result["first_name"] = "Lena"
        return result

    def on_help_getConfig(self, session, query):
        return {**super().on_help_getConfig(session, query), "suggested_lang_code": self.language}

    def packed(self, kind, session, rows, **more):
        return {"_": kind, "dialogs": [one[2] for one in rows], "messages": [one[1] for one in rows], "users": self.users(self.me(session)),
                "chats": self.chats(), **more}

    def folder(self):
        rows = self.rows()[1]
        return (rows[0][0], rows[0][1], {"_": "dialogFolder", "pinned": True, "folder": {"_": "folder", "id": 1, "title": "Archive"}, "peer": rows[0][0],
                                         "top_message": rows[0][1]["id"], "unread_unmuted_peers_count": 2, "unread_unmuted_messages_count": 27})

    def on_messages_getDialogs(self, session, query):
        rows, archived = self.rows()
        if query.get("folder_id"):
            return self.packed("messages.dialogs", session, archived)
        answer = self.packed("messages.dialogs", session, [one for one in rows if not (query.get("exclude_pinned") and one[2].get("pinned"))])
        plain = super().on_messages_getDialogs(session, query)
        return {**answer, "dialogs": answer["dialogs"] + plain["dialogs"], "messages": answer["messages"] + plain["messages"]}

    def on_messages_getPinnedDialogs(self, session, query):
        rows = [] if query["folder_id"] else [self.folder()] + [one for one in self.rows()[0] if one[2].get("pinned")]
        return self.packed("messages.peerDialogs", session, rows, state=self.state())

    def on_messages_getPeerDialogs(self, session, query):
        if all(one["_"] == "inputDialogPeerFolder" for one in query["peers"]):
            return self.packed("messages.peerDialogs", session, [self.folder()], state=self.state())
        asked = [(one["peer"].get("user_id"), one["peer"].get("channel_id")) for one in query["peers"] if one["_"] == "inputDialogPeer"]
        rows = [one for part in self.rows() for one in part if (one[0].get("user_id"), one[0].get("channel_id")) in asked]
        return self.packed("messages.peerDialogs", session, rows, state=self.state()) if rows else super().on_messages_getPeerDialogs(session, query)

    def on_messages_getHistory(self, session, query):
        whom = query["peer"].get("user_id") or query["peer"].get("channel_id")
        for part in self.rows():
            for peer, message, _ in part:
                if whom in peer.values():
                    high, low = query["max_id"] or 1 << 31, query["min_id"]
                    inside = low < message["id"] < min(high, query["offset_id"] or high) and query["add_offset"] >= 0
                    return {"_": "messages.messages", "messages": [message] if inside else [], "users": self.users(self.me(session)), "chats": self.chats()}
        return {**super().on_messages_getHistory(session, query), "chats": self.chats()}

    def on_contacts_resolveUsername(self, session, query):
        if query["username"].lower() != "suptelenokbot":
            return super().on_contacts_resolveUsername(session, query)
        return {"_": "contacts.resolvedPeer", "peer": self.user_peer(50), "chats": [], "users": [
            {"_": "user", "id": USER + 50, "access_hash": 5, "first_name": "Телёнок, поддержка" if self.language == "ru" else "Telenok Support",
             "username": "suptelenokbot", "bot": True, "bot_info_version": 1}]}

    def on_messages_getForumTopics(self, session, query):
        w, peer = self.words(), self.group_peer(1)
        topics = [{"_": "forumTopic", "id": 11 + i, "date": self.began, "peer": peer, "title": name, "icon_color": (0x6FB9F0, 0xFFD67E, 0xCB86DB)[i], "top_message": 5005 - 1000 * i,
                   "read_outbox_max_id": 5005, "unread_count": 0 if i else 5, "from_id": self.user_peer(8), "notify_settings": {"_": "peerNotifySettings"}}
                  for i, name in enumerate(w["threads"])]
        messages = [{"_": "message", "id": one["top_message"], "from_id": self.user_peer(8), "peer_id": peer, "date": self.began - 900 - 60 * i, "message": w["thread"],
                     "reply_to": {"_": "messageReplyHeader", "forum_topic": True, "reply_to_msg_id": one["id"]}} for i, one in enumerate(topics)]
        return {"_": "messages.forumTopics", "count": 3, "topics": topics, "messages": messages, "chats": self.chats(), "users": self.users(self.me(session)), "pts": 1}

    side = points = False

    def on_help_getCountriesList(self, session, query):
        """Real countries, for the number typed on the sign-in's screen."""
        answer = super().on_help_getCountriesList(session, query)
        if self.points:
            for iso2, name, code, pattern in (("RU", "Russia", "7", "XXX XXX XXXX"), ("ES", "Spain", "34", "XXX XXX XXX"), ("GB", "United Kingdom", "44", "XXXX XXXXXX")):
                answer["countries"].append({"_": "help.country", "iso2": iso2, "default_name": name, "country_codes": [
                    {"_": "help.countryCode", "country_code": code, "patterns": [pattern]}]})
        return answer

    def on_messages_getDialogFilters(self, session, query):
        if self.side:
            kinds = (("contacts", "👤"), ("groups", "💼"), ("broadcasts", "📢"), ("bots", "🤖"))
            return {"_": "messages.dialogFilters", "filters": [{"_": "dialogFilterDefault"}] + [
                {"_": "dialogFilter", "id": 2 + i, "title": {"_": "textWithEntities", "text": name}, kinds[i][0]: True, "emoticon": kinds[i][1]}
                for i, name in enumerate(self.words()["side"])]}
        return {"_": "messages.dialogFilters", "filters": [{"_": "dialogFilterDefault"}] + [
            {"_": "dialogFilter", "id": 2 + i, "title": {"_": "textWithEntities", "text": name}, **({"groups": True} if i == 0 else {"contacts": True, "bots": True})}
            for i, name in enumerate(self.words()["folders"])]}

    def on_stories_getAllStories(self, session, query):
        who = [self.user_peer(6), self.group_peer(4), self.group_peer(5)] if query.get("hidden") else [self.user_peer(4)]
        return {"_": "stories.allStories", "count": len(who), "state": "stand", "stealth_mode": {"_": "storiesStealthMode"}, "chats": self.chats(),
                "users": self.users(self.me(session)), "peer_stories": [
                    {"_": "peerStories", "peer": peer, "stories": [{"_": "storyItem", "id": 1, "public": True, "date": self.began - 3600, "expire_date": self.began + 80000,
                                                                   "media": self.photo(10 + i)}]} for i, peer in enumerate(who)]}

    def on_updates_getChannelDifference(self, session, query):
        return {"_": "updates.channelDifferenceEmpty", "final": True, "pts": 1}

    # Three presents somebody has got: the page of a person shows them.
    PRESENTS = ((229, 110, 160), (110, 140, 229), (120, 190, 120))

    def on_users_getFullUser(self, session, query):
        answer = super().on_users_getFullUser(session, query)
        if self.points and answer["full_user"]["id"] == scenes.LENA:
            answer["full_user"]["stargifts_count"] = len(self.PRESENTS)
        return answer

    def on_payments_getSavedStarGifts(self, session, query):
        self.event("presents", person=self.me(session))
        gifts = [{"_": "savedStarGift", "from_id": self.user_peer(3), "date": self.began - 86400 * (i + 1), "msg_id": 9001 + i, "gift": {
            "_": "starGift", "id": 9100 + i, "stars": 50, "convert_stars": 42, "sticker": {
                "_": "document", "id": 9200 + i, "access_hash": 1, "file_reference": b"stand", "date": self.began, "mime_type": "image/webp", "size": len(self.present(i)),
                "dc_id": DC, "attributes": [{"_": "documentAttributeImageSize", "w": 512, "h": 512},
                                            {"_": "documentAttributeSticker", "alt": "🎁", "stickerset": {"_": "inputStickerSetEmpty"}}]}}} for i in range(len(self.PRESENTS))]
        return {"_": "payments.savedStarGifts", "count": len(gifts), "gifts": gifts, "chats": [], "users": self.users(self.me(session))}

    def present(self, i):
        import io
        from PIL import Image, ImageDraw
        one = Image.new("RGBA", (512, 512))
        draw, white = ImageDraw.Draw(one), (255, 255, 255, 255)
        draw.rounded_rectangle((76, 190, 436, 460), 40, fill=(*self.PRESENTS[i], 255))
        draw.rounded_rectangle((52, 140, 460, 230), 30, fill=(*self.PRESENTS[i], 255))
        draw.rectangle((232, 140, 280, 460), fill=white)
        for box in ((130, 50, 256, 146), (256, 50, 382, 146)):
            draw.ellipse(box, outline=white, width=24)
        packed = io.BytesIO()
        one.save(packed, "WEBP", lossless=True)
        return packed.getvalue()

    def on_upload_getFile(self, session, query):
        at = query["offset"]
        number = query["location"].get("id", 0)
        if 9200 <= number < 9200 + len(self.PRESENTS):
            return {"_": "upload.file", "type": {"_": "storage.fileWebp"}, "mtime": self.began, "bytes": self.present(number - 9200)[at:at + query["limit"]]}
        return {"_": "upload.file", "type": {"_": "storage.fileJpeg"}, "mtime": self.began, "bytes": self.jpeg[at:at + query["limit"]]}


class Store(Telegram):
    """What the App Store's cards show."""
    store, oldest = True, 999

    def said(self):
        return PEOPLE[self.language]

    def words(self):
        return {**super().words(), "Лена": self.said()["lena"], "news": self.said()["rows"][0][1], "picture": self.said()["rows"][2][1]}

    def face(self, name, kind="userProfilePhoto"):
        return {"photo": {"_": kind, "photo_id": FACE + list(PICTURES).index(name), "dc_id": DC}} if name else {}

    def inside(self, name):
        import io
        from PIL import Image
        wide, high = Image.open(io.BytesIO(PICTURES[name])).size
        return {"media": {"_": "messageMediaPhoto", "photo": {"_": "photo", "id": SENT + list(PICTURES).index(name), "access_hash": 1, "file_reference": b"stand", "date": self.began, "dc_id": DC, "sizes": [
            {"_": "photoStrippedSize", "type": "i", "bytes": stripped(PICTURES[name])}, {"_": "photoSize", "type": "x", "w": wide, "h": high, "size": len(PICTURES[name])}]}}}

    def on_upload_getFile(self, session, query):
        number = query["location"].get("photo_id") or query["location"].get("id", 0)
        if number == PATTERN or 9300 <= number < 9300 + len(FEELINGS):
            whole, kind = (DOODLE, "storage.filePng") if number == PATTERN else (self.feeling(number - 9300), "storage.fileWebp")
            return {"_": "upload.file", "type": {"_": kind}, "mtime": self.began, "bytes": whole[query["offset"]:query["offset"] + query["limit"]]}
        if number == FILM:
            whole, kind = (PICTURES["castle"], "storage.fileJpeg") if query["location"].get("thumb_size") else (MOVIE, "storage.fileMp4")
            return {"_": "upload.file", "type": {"_": kind}, "mtime": self.began, "bytes": whole[query["offset"]:query["offset"] + query["limit"]]}
        for first in (SENT, FACE):
            if first <= number < first + len(PICTURES):
                return {"_": "upload.file", "type": {"_": "storage.fileJpeg"}, "mtime": self.began, "bytes": list(PICTURES.values())[number - first][query["offset"]:query["offset"] + query["limit"]]}
        return super().on_upload_getFile(session, query)

    def feeling(self, i):
        """The emoji of a reaction as a still sticker."""
        import functools
        import io
        from PIL import Image, ImageDraw, ImageFont
        if not hasattr(self, "drawn"):
            @functools.lru_cache
            def drawn(one):
                image = Image.new("RGBA", (160, 160))
                ImageDraw.Draw(image).text((0, 0), one, font=ImageFont.truetype("/System/Library/Fonts/Apple Color Emoji.ttc", 160), embedded_color=True)
                image = image.crop(image.getbbox())
                square = Image.new("RGBA", (max(image.size),) * 2)
                square.paste(image, ((square.width - image.width) // 2, (square.height - image.height) // 2))
                packed = io.BytesIO()
                square.resize((512, 512), Image.LANCZOS).save(packed, "WEBP", quality=95)
                return packed.getvalue()
            self.drawn = drawn
        return self.drawn(FEELINGS[i])

    def on_messages_getAvailableReactions(self, session, query):
        def file(i):
            return {"_": "document", "id": 9300 + i, "access_hash": 1, "file_reference": b"stand", "date": self.began, "mime_type": "image/webp", "size": len(self.feeling(i)), "dc_id": DC, "attributes": [
                {"_": "documentAttributeImageSize", "w": 512, "h": 512}, {"_": "documentAttributeSticker", "alt": FEELINGS[i], "stickerset": {"_": "inputStickerSetEmpty"}}]}
        return {"_": "messages.availableReactions", "hash": 1, "reactions": [{"_": "availableReaction", "reaction": one, "title": one, **{
            kind: file(i) for kind in ("static_icon", "appear_animation", "select_animation", "activate_animation", "effect_animation", "around_animation", "center_icon")}} for i, one in enumerate(FEELINGS)]}

    def wallpaper(self):
        """The iPhone's own dark pattern and its colours, as the picture of a chat that Telegram sends."""
        colours = dict(zip(("background_color", "second_background_color", "third_background_color", "fourth_background_color"), (0x598BF6, 0x7A5EEF, 0xD67CFF, 0xF38B58)))
        return {"wallpaper": {"_": "wallPaper", "id": 9401, "pattern": True, "dark": True, "access_hash": 1, "slug": "doodle", "settings": {"_": "wallPaperSettings", "intensity": -34, "rotation": 1, **colours}, "document": {
            "_": "document", "id": PATTERN, "access_hash": 1, "file_reference": b"stand", "date": self.began, "mime_type": "image/png", "size": len(DOODLE), "dc_id": DC,
            "attributes": [{"_": "documentAttributeImageSize", "w": 1440, "h": 2960}, {"_": "documentAttributeFilename", "file_name": "doodle.png"}]}}}

    def liked(self, first, second, replies, views):
        """A post that people have read, answered and argued about."""
        return {"post": True, "views": views, "forwards": 38, "reactions": {"_": "messageReactions", "results": [
            {"_": "reactionCount", "reaction": {"_": "reactionEmoji", "emoticon": one}, "count": count} for one, count in (first, second)]},
            "replies": {"_": "messageReplies", "comments": True, "replies": replies, "replies_pts": 1, "channel_id": GROUP + TALKS, "max_id": 9, "read_max_id": 9,
                        "recent_repliers": [self.user_peer(1), self.user_peer(4), self.user_peer(5)]}}

    def film(self):
        return {"media": {"_": "messageMediaDocument", "video": True, "document": {"_": "document", "id": FILM, "access_hash": 1, "file_reference": b"stand", "date": self.began, "mime_type": "video/mp4", "size": len(MOVIE), "dc_id": DC,
            "thumbs": [{"_": "photoStrippedSize", "type": "i", "bytes": stripped(PICTURES["castle"])}, {"_": "photoSize", "type": "m", "w": 880, "h": 880, "size": len(PICTURES["castle"])}],
            "attributes": [{"_": "documentAttributeVideo", "supports_streaming": True, "nosound": True, "duration": 24.0, "w": 880, "h": 880}, {"_": "documentAttributeFilename", "file_name": "castle.mp4"}]}}}

    def on_users_getFullUser(self, session, query):
        answer = super().on_users_getFullUser(session, query)
        if answer["full_user"]["id"] == self.people[0]:
            answer["full_user"].update(about="Снимаю города и поезда" if self.language == "ru" else "I photograph cities and trains", birthday={"_": "birthday", "day": 14, "month": 5})
        answer["full_user"].update(self.wallpaper())
        return answer

    def on_channels_getFullChannel(self, session, query):
        answer = super().on_channels_getFullChannel(session, query)
        answer["full_chat"]["participants_count"] = 24 if query["channel"]["channel_id"] == GROUP else 30879
        answer["full_chat"].update(self.wallpaper(), available_reactions={"_": "chatReactionsAll"})
        if query["channel"]["channel_id"] == GROUP + 10:
            answer["full_chat"]["linked_chat_id"] = GROUP + TALKS
        return answer

    def whom(self, number):
        return self.group_peer(number - 100) if number >= 100 else self.user_peer(number)

    def rows(self):
        rows = []
        for i, (number, _, _, text, ago, more) in enumerate(self.said()["rows"]):
            if ago > self.oldest:
                continue
            peer = self.whom(number)
            top = 7000 + i * 100
            rows.append((peer, {"_": "message", "id": top, "peer_id": peer, "date": self.began - 60 * ago, "message": text, "from_id": self.user_peer(1) if number == 100 else peer,
                                **({"post": True} if number >= 110 else {}), **({**self.liked(("🎉", 40), ("❤️", 11), 3, 6512), **self.inside("venice")} if number == 110 else {})},
                         {"_": "dialog", "peer": peer, "top_message": top, "read_inbox_max_id": top, "read_outbox_max_id": top, **({"pts": 1} if number >= 100 else {}), **more}))
        return rows, []

    def users(self, person):
        faces = {number: (name, face) for number, name, face, *_ in self.said()["rows"] if number < 100}
        return scenes.Telegram.users(self, person) + [
            {"_": "user", "id": USER + number, "access_hash": 5, "first_name": name.split()[0], "last_name": name.split()[1], "status": {"_": "userStatusOnline", "expires": self.began + 7200} if number in (1, 5) else {"_": "userStatusRecently"}, "contact": True, **self.face(face)}
            for number, (name, face) in faces.items()]

    def chats(self):
        return [{"_": "channel", "id": GROUP + number - 100, "access_hash": 6, "title": name, "date": self.began - 86400 * 30, "participants_count": 24 if number == 100 else 30879,
                 **({"megagroup": True} if number == 100 else {"broadcast": True, "has_link": number == 110}), "left": ago > self.oldest, **self.face(face, "chatPhoto")}  # A channel the app only knows of is in its list too.
                for number, name, face, _, ago, _ in self.said()["rows"] if number >= 100] + [
                    {"_": "channel", "id": GROUP + TALKS, "access_hash": 6, "title": self.said()["rows"][2][1], "date": self.began - 86400 * 30, "participants_count": 412, "megagroup": True, "left": True, "has_link": True, "photo": {"_": "chatPhotoEmpty"}}]

    def user(self, person, viewer):
        result = super().user(person, viewer)
        if person == scenes.LENA:
            first, last = self.said()["lena"].split()
            result.update(first_name=first, last_name=last, **self.face("horse"))
        elif person == self.people[0]:
            result.update(first_name=self.said()["me"], **self.face("wave"))
        elif self.known(person):
            result.update(self.face("pond"), contact=True)
        elif person in self.people[2:]:
            i = self.people.index(person) - 2
            result.update(first_name=self.said()["accounts"][min(i, 4)], **self.face(("tower", "canal", "rails", "street", "mountain")[min(i, 4)]))
        return result

    def talk(self, person):
        lines = [{**self.text(person), "id": 1 + i, "out": mine == (person == self.people[0]), "from_id": self.peer(self.people[0 if mine else 1]),
                  "date": self.began - 60 * ago, "message": text, **(self.inside(more[0]) if more else {})} for i, (ago, mine, text, *more) in enumerate(self.said()["talk"])]
        return lines[::-1]

    def packed(self, kind, session, rows, **more):
        answer = super().packed(kind, session, rows, **more)
        if self.me(session) != self.people[0]:  # One chat to read in each of the other accounts: their sum is on the tab.
            answer["dialogs"] = [{**one, "unread_count": 0, "read_inbox_max_id": one["top_message"]} for one in answer["dialogs"]]
        return answer

    def dialog(self, person):
        return {**super().dialog(person), "read_inbox_max_id": 99, "read_outbox_max_id": 99}

    def on_messages_getHistory(self, session, query):
        whom = query["peer"].get("user_id") or query["peer"].get("channel_id")
        for peer, message, _ in self.rows()[0]:
            if whom in peer.values():
                found = [message]
                if peer in (self.user_peer(1), self.user_peer(5)):
                    lines = self.said()["olga" if peer == self.user_peer(1) else "lake"]
                    found = [{"_": "message", "id": message["id"] - i, "out": mine, "from_id": self.peer(self.people[0]) if mine else peer, "peer_id": peer, "date": self.began - 60 * ago, "message": text,
                              **(self.inside(more[0]) if more else {})} for i, (ago, mine, text, *more) in enumerate(reversed(lines))]
                if peer == self.group_peer(10):
                    found = [message] + [{"_": "message", "id": message["id"] - 1 - i, "peer_id": peer, "from_id": peer, "date": message["date"] - 60 * 95, "grouped_id": 77, "message": text, "post": True, "views": 7240, "forwards": 51,
                                          **(self.liked(("❤️", 64), ("🔥", 23), 8, 7240) if text else {}), **media}
                             for i, (text, media) in enumerate(((self.said()["post"], self.film()), ("", self.inside("train")), ("", self.inside("mountain"))))]
                if getattr(self, "feed", False) and peer["_"] == "peerChannel" and peer != self.group_peer(0):
                    number = 100 + peer["channel_id"] - GROUP
                    found += [{"_": "message", "id": found[-1]["id"] - 1 - i, "peer_id": peer, "from_id": peer, "date": message["date"] - 60 * ago, "message": text, "post": True, "views": 2100 + 130 * i, "forwards": 12,
                               **(self.inside(picture) if picture else {})} for i, (ago, text, picture) in enumerate(FEED[self.language].get(number, ()))]
                    found.sort(key=lambda one: -one["id"])
                if peer == self.group_peer(0):
                    for i, (who, ago, text) in enumerate(reversed(self.said()["group"][:-1])):
                        found.append({"_": "message", "id": message["id"] - 1 - i, "out": who == 0, "from_id": self.peer(self.people[0]) if who == 0 else self.user_peer(who), "peer_id": peer,
                                      "date": self.began - 60 * ago, "message": text})
                return self.bounded(found, query, peer)
        return super().on_messages_getHistory(session, query)

    def on_messages_getPinnedDialogs(self, session, query):
        return self.packed("messages.peerDialogs", session, [], state=self.state())

    def on_messages_getDialogFilters(self, session, query):
        kinds = (("contacts", "👤", ()), ("groups", "❤️", (1, 2, 3, 4, 5)), ("broadcasts", "📢", ()), (None, "💼", (0, 3)))
        return {"_": "messages.dialogFilters", "filters": [{"_": "dialogFilterDefault"}] + [
            {"_": "dialogFilter", "id": 2 + i, "title": {"_": "textWithEntities", "text": name}, **({kind: True} if kind else {}), "emoticon": icon,
             "pinned_peers": [], "include_peers": [{"_": "inputPeerUser", "user_id": USER + one, "access_hash": 5} for one in some], "exclude_peers": []}
            for i, (name, (kind, icon, some)) in enumerate(zip(self.said()["folders"], kinds))]}

    def on_stories_getAllStories(self, session, query):
        return {"_": "stories.allStories", "count": 0, "state": "stand", "stealth_mode": {"_": "storiesStealthMode"}, "chats": [], "users": [], "peer_stories": []}


class Pins(Store):
    """The list as a person has it: the archive with stories, pinned chats, stories read, unread and in several parts; nobody has chosen a wallpaper."""
    #         who: stories, how many of them are read. The first two are of the archive.
    TALES = {112: (7, 2), 5: (1, 0), 1: (3, 1), 3: (1, 0), 4: (5, 5), 111: (4, 0)}

    def wallpaper(self):
        return {}

    def rows(self):
        rows = super().rows()[0]
        numbers = [number for number, *_ in self.said()["rows"]]
        away = [{"_": "dialog", **one[2], "folder_id": 1, "unread_count": 5, "read_inbox_max_id": 0} for one, number in zip(rows, numbers) if number in (112, 5)]
        archived = [(one[0], one[1], more) for one, more in zip([one for one, number in zip(rows, numbers) if number in (112, 5)], away)]
        kept = [(peer, message, {**more, **({"pinned": True} if i < 3 else {})}) for i, (peer, message, more) in enumerate(one for one, number in zip(rows, numbers) if number not in (112, 5))]
        return kept, archived

    def told(self, answer, first):
        for one in answer:
            number = one["id"] - first + (100 if first == GROUP else 0)
            if number in self.TALES and first <= one["id"] < first + 100:
                one.update(stories_max_id={"_": "recentStory", "max_id": self.TALES[number][0]}, **({"stories_hidden": True} if number in (112, 5) else {}))
        return answer

    def users(self, person):
        return self.told(super().users(person), USER)

    def chats(self):
        return self.told(super().chats(), GROUP)

    def on_messages_getPinnedDialogs(self, session, query):
        return Telegram.on_messages_getPinnedDialogs(self, session, query)

    def on_contacts_resolveUsername(self, session, query):
        name = query["username"].lower()
        if name not in APPS:
            return super().on_contacts_resolveUsername(session, query)
        number = USER + 60 + list(APPS).index(name)
        return {"_": "contacts.resolvedPeer", "peer": {"_": "peerUser", "user_id": number}, "chats": [], "users": [
            {"_": "user", "id": number, "access_hash": 5, "first_name": APPS[name][0], "username": name, "bot": True, "bot_info_version": 1, "bot_has_main_app": True}]}

    def on_messages_requestMainWebView(self, session, query):
        """The page of a mini app, and the colours the app tells it, written down."""
        import json, urllib.parse
        url = list(APPS.values())[query["bot"]["user_id"] - USER - 60][1]
        told = query.get("theme_params", {}).get("data", "{}")
        self.log("THEME " + json.dumps({key: "#%06x" % (value & 0xffffff) if isinstance(value, int) else value for key, value in json.loads(told).items()}))
        data = urllib.parse.urlencode({"query_id": "stand", "user": json.dumps({"id": self.me(session), "first_name": "Stand"}), "auth_date": self.began, "hash": "0" * 64})
        return {"_": "webViewResultUrl", "url": "%s#tgWebAppData=%s&tgWebAppVersion=9.0&tgWebAppPlatform=macos&tgWebAppThemeParams=%s" % (url, urllib.parse.quote(data, safe=""), urllib.parse.quote(told, safe=""))}

    def on_stories_getAllStories(self, session, query):
        who = [one for one in self.TALES if (one in (112, 5)) == bool(query.get("hidden"))]
        return {"_": "stories.allStories", "count": len(who), "state": "stand", "stealth_mode": {"_": "storiesStealthMode"}, "chats": self.chats(), "users": self.users(self.me(session)), "peer_stories": [
            {"_": "peerStories", "peer": self.whom(one), **({"max_read_id": self.TALES[one][1]} if self.TALES[one][1] else {}), "stories": [
                {"_": "storyItem", "id": 1 + i, "public": True, "date": self.began - 3600 * (len(who) - at) + i, "expire_date": self.began + 80000, "media": self.photo(10 + i)}
                for i in range(self.TALES[one][0])]} for at, one in enumerate(who)]}


async def main(app, scheme, prime, russian, out, language, what):
    film = what == "film"
    if not os.environ.get("GITHUB_ACTIONS"):
        sys.exit("only for a runner of CI")
    out.mkdir(parents=True, exist_ok=True)
    text = prime.read_text(encoding="utf-8")
    number = int("".join(re.findall(r"0x([0-9A-F]{2})\b", text.split("GoodPrime[] = {")[1].split("}")[0])), 16)
    log, app_log = (out / "server.log").open("w"), (out / "app.log").open("w")
    telegram = (Pins if what in ("pins", "fresh", "upgrade", "over") else Store if what in STORES else Telegram)(scheme.read_text(encoding="utf-8"), number, lambda: [], lambda line: print(line, file=log, flush=True), russian=stand.strings(russian))
    if telegram.store:  # With nobody there Lena has no letters.
        telegram.crowd = ["Папа" if language == "ru" else "Dad"]
    telegram.language, telegram.jpeg = language, picture()
    if telegram.jpeg:
        import io
        from PIL import Image
        telegram.size = Image.open(io.BytesIO(telegram.jpeg)).size
    telegram.tiny, telegram.side = stripped(telegram.jpeg), what in ("side", "points", *STORES)
    telegram.points = what in ("points", *STORES)
    telegram.feed = what == "feed"
    telegram.oldest = WINDOWS[what][1] if what in WINDOWS else 999
    if telegram.points:  # Four more accounts, let in one by one when the app asks for them.
        del telegram.waiting[1:]
        # The stand pairs people off, so their number is even; the sixth never enters.
        for i, name in enumerate(("Варя", "Глеб", "Нина", "Роман", "Инна", "Юрий")[:6 if what == "many" else 4] if language == "ru" else ("Varya", "Gleb", "Nina", "Roman", "Inna", "Yuri")[:6 if what == "many" else 4]):
            telegram.people.append(1000011 + i)
            stand.telenok_stand_showcase.NAMES[1000011 + i] = name
    for one in stand.ADDRESSES:
        subprocess.run(["sudo", "ifconfig", "lo0", "alias", one, "255.255.255.255"], check=True)
    server = await asyncio.start_server(telegram.serve, "0.0.0.0", 443)
    stand.fresh_mac("list-" + language)
    target = Path(os.environ["RUNNER_TEMP"]) / ("list-" + language) / app.name
    target.parent.mkdir(parents=True)
    stand.with_key(app, telegram.pem, target)
    process = None
    locale = {"ru": "ru_RU", "en": "en_US"}[language]

    def start():
        nonlocal process
        if process:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()
        extra = {"DYLD_INSERT_LIBRARIES": os.environ["PREVIEW"]} if os.environ.get("PREVIEW") else {}
        process = subprocess.Popen([str(target / "Contents/MacOS" / app.stem), "-AppleLanguages", "(%s)" % language, "-AppleLocale", locale],
                                   stdout=app_log, stderr=subprocess.STDOUT, env={**os.environ, **extra})

    wait = asyncio.sleep

    async def shot(name, park=True):
        if park:
            scenes.cliclick("m:5,600")
            await wait(1.2)
        await asyncio.to_thread(subprocess.run, ["screencapture", "-x", str(out / (name + ".png"))])
        print("shot", name, flush=True)

    async def window(what):
        return await asyncio.to_thread(stand.script, 'tell application "System Events" to tell (first process whose unix id is %d) to %s' % (process.pid, what))

    tall = HIGH

    async def ready(tips=False):
        """tips: the cards of the empty window stay."""
        nonlocal tall
        await asyncio.to_thread(start)
        await wait(10)
        for one in ("set frontmost to true", "set position of window 1 to {%d, %d}" % (X, Y), "set size of window 1 to {%d, %d}" % (WIDE, HIGH)):
            await window(one)
        await wait(3)
        size = str(await window("get (position of window 1) & (size of window 1)"))
        tall = int(re.findall(r"\d+", size)[3])  # The screen is lower than asked for.
        print("window", size, flush=True)
        if language == "ru" and await asyncio.to_thread(stand.find, "Русский"):
            await asyncio.to_thread(stand.click, "Русский")
            await wait(1)
            if not await asyncio.to_thread(stand.click, "OK", "ОК"):
                scenes.cliclick("c:%d,%d" % (X + WIDE // 2, Y + HIGH // 2 + 89))
            await wait(6)
        for attempt in range(0 if tips else 4):
            if not await asyncio.to_thread(stand.find, *stand.TIPS):
                break
            scenes.cliclick("c:%d,%d" % (X + WIDE - 32, Y + (98 if attempt % 2 else 32)))
            await wait(2)

    async def scroll(steps, over=150):
        """Over the list; down is less than nothing."""
        scenes.cliclick("m:%d,500" % (X + over))
        await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "scroll"), str(steps)], check=False)
        await wait(2)

    async def typing():
        """Somebody types all the time: the app forgets it after six seconds."""
        while True:
            telegram.push(telegram.people[0], {"_": "updateUserTyping", "user_id": USER + 4, "action": {"_": "sendMessageTypingAction"}})
            await wait(3)

    async def walk(kind):
        w = WORDS[language]
        await ready()
        await shot("list-" + kind)
        await scroll(-7)
        await shot("more-" + kind, park=False)
        await scroll(40)
        await scroll(9)
        await shot("top-" + kind, park=False)
        await scroll(-2)
        await scroll(2)
        place = await asyncio.to_thread(stand.find, w["bots"][1])
        if place:
            x, y = map(int, place)
            scenes.cliclick("m:%d,%d" % (x + 60, y + 12))
            await wait(1)
            await shot("hover-" + kind, park=False)
            scenes.cliclick("c:%d,%d" % (x, y + 12))
            await wait(4)
        else:
            print("NOT FOUND", w["bots"][1], flush=True)
        await shot("chosen-" + kind)
        await asyncio.to_thread(stand.click, w["Лена"])
        await wait(4)
        await shot("chat-" + kind)
        if film:
            recording = subprocess.Popen(["screencapture", "-v", "-V", "13", "-x", str(out / ("bar-%s.mov" % kind))], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            await wait(2)
            bar = [int(one) for one in os.environ.get("BAR", "239,334,429").split(",")]
            low = Y + tall - 40
            for x in (bar[0], bar[2], bar[-1], bar[1], bar[0], bar[2]):
                scenes.cliclick("c:%d,%d" % (x, low))
                await wait(1.1)
            await asyncio.to_thread(recording.wait)
            await shot("bar-after-" + kind)
            await ready()
        column = X + 301
        for name, wide in (("wide", X + 400), ("narrow", X + 90)):
            # The column's edge: where the open chat begins. Telegram has several steps and stops at the nearest one.
            scenes.cliclick("m:%d,600" % column, "w:400", "dd:%d,600" % column, "w:200", "dm:%d,600" % (column + (wide - column) // 2), "w:200", "dm:%d,600" % wide, "w:300", "du:%d,600" % wide)
            await wait(2)
            await shot("%s-%s" % (name, kind))
            column = wide
        # Back to the usual width for the next theme.
        scenes.cliclick("m:%d,600" % column, "w:400", "dd:%d,600" % column, "w:200", "dm:%d,600" % (X + 200), "w:200", "dm:%d,600" % (X + 301), "w:300", "du:%d,600" % (X + 301))
        await wait(2)

    async def left():
        """The folders in a column of their own, moved there in the settings as a person does it."""
        russian = language == "ru"
        await ready()
        await shot("side-before")
        await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "," using command down')
        await wait(3)
        for step in range(3):
            if await asyncio.to_thread(stand.click, "Папки с чатами" if russian else "Chat Folders"):
                break
            await scroll(-4)
        await wait(4)
        await shot("side-settings")
        for step in range(3):
            if await asyncio.to_thread(stand.click, "Панель слева" if russian else "Tabs on the left"):
                break
            scenes.cliclick("m:%d,500" % (X + 700))
            await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "scroll"), "-8"], check=False)
            await wait(2)
        await wait(3)
        await shot("side-chosen")
        for kind in ("dark", "light"):
            await dark(kind == "dark")
            await ready()
            await shot("side-" + kind)
            await asyncio.to_thread(stand.click, WORDS[language]["Лена"])
            await wait(4)
            await shot("side-chat-" + kind)
            await scroll(-7)
            await shot("side-more-" + kind, park=False)
            await scroll(40)
            await asyncio.to_thread(stand.click, WORDS[language]["side"][1])
            await wait(3)
            await shot("side-folder-" + kind)
        # A person's own choice of the top stays after a new start.
        await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "," using command down')
        await wait(3)
        await asyncio.to_thread(stand.click, "Папки с чатами" if russian else "Chat Folders")
        await wait(4)
        print("top chosen", await asyncio.to_thread(stand.click, "Панель вверху" if russian else "Tabs on the top"), flush=True)
        await wait(3)
        await ready()
        await shot("side-kept-top")

    async def points():
        """What is said about the build, seen in the app itself: the folders, five accounts, the number, nothing sold."""
        russian = language == "ru"

        def expect(what, right):
            print("ok  " if right else "FAIL", what, flush=True)
            if not right:
                print("     seen:", " ".join(stand.find("--all"))[:900], flush=True)
                failed.append(what)

        async def seen(*texts):
            return bool(await asyncio.to_thread(stand.find, *texts))

        async def digits():
            """All the digits on the screen: a number is read in two or three pieces."""
            return re.sub(r"\D", "", " ".join(await asyncio.to_thread(stand.find, "--all")))

        async def language_chosen():
            """Every new account is asked for its language; until it is answered nothing else can be pressed."""
            if await seen("Выберите язык", "Choose your language"):
                await asyncio.to_thread(stand.click, "Русский" if russian else "English")
                await wait(1)
                if not await asyncio.to_thread(stand.click, "OK", "ОК"):
                    scenes.cliclick("c:%d,%d" % (X + WIDE // 2, Y + HIGH // 2 + 89))
                await wait(6)

        async def keys(text, modifier="command down"):
            await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "%s"%s' % (text, " using " + modifier if modifier else ""))
            await wait(2)

        async def add_account():
            await keys(",")
            await scroll(40)
            for step in range(3):
                if await asyncio.to_thread(stand.click, "Добавить аккаунт" if russian else "Add Account"):
                    break
                await scroll(-3)
            await wait(6)

        side = WORDS[language]["side"]
        for kind in ("light", "dark"):
            await dark(kind == "dark")
            await ready()
            await shot("folders-" + kind)
            await asyncio.to_thread(stand.click, WORDS[language]["Лена"])
            await wait(4)
            await shot("folders-chat-" + kind)
        places = [await asyncio.to_thread(stand.find, one) for one in side]
        places = [one for one in places if one]  # The small names are not always read.
        expect("the folders are on the left by themselves", len(places) > 1 and max(int(one[0]) for one in places) < X + 100)

        # The person's page: no gift to send, neither among the buttons nor in the menu.
        scenes.cliclick("c:%d,%d" % (X + 480, Y + 32))
        await wait(4)
        await shot("person")
        await asyncio.to_thread(stand.click, "Ещё" if russian else "More")
        await wait(2)
        await shot("person-more", park=False)
        expect("the person's page is open", await seen("Звук", "Поиск", "Mute", "Search"))
        expect("no gift to send", not await seen("Отправить подарок", "Send a Gift"))
        scenes.cliclick("kp:esc")
        await wait(1)

        await asyncio.to_thread(stand.click, "Подарки" if russian else "Gifts")  # It is the only tab here and is open already.
        await wait(6)
        await shot("person-gifts")
        expect("the presents one has got are seen", any(one["event"] == "presents" for one in telegram.events))
        expect("no gift to send beside them", not await seen("Отправить подарок", "Send a Gift"))
        scenes.cliclick("c:%d,%d" % (X + 550, Y + 300))
        await wait(4)
        await shot("person-gift", park=False)
        scenes.cliclick("kp:esc")
        await wait(1)

        # The top once chosen stays the top.
        await keys(",")
        await asyncio.to_thread(stand.click, "Папки с чатами" if russian else "Chat Folders")
        await wait(4)
        chosen = await asyncio.to_thread(stand.click, "Панель вверху" if russian else "Tabs on the top")
        await wait(3)
        await ready()
        await shot("folders-kept-top")
        places = [await asyncio.to_thread(stand.find, one) for one in side[:2]]
        expect("the top stays the top after a start", chosen and any(places) and all(int(one[0]) > X + 80 and int(one[1]) < Y + 170 for one in places if one))

        # The number, in the window of one more account; nothing is sent.
        await add_account()
        await shot("sign-in")
        await asyncio.to_thread(stand.click, "Вход по номеру телефона" if russian else "Log in by phone Number")
        await wait(4)
        subprocess.run(["osascript", "-e", 'tell application "System Events"', "-e", 'repeat with one in characters of "89121234567"', "-e", "keystroke one",
                        "-e", "delay 0.15", "-e", "end repeat", "-e", "end tell"], check=False)
        await wait(2)
        await shot("number-typed")
        expect("8 912 typed after +7", "79121234567" in await digits())
        for name, number, wanted in (("pasted", "8 (912) 123-45-67", "79121234567"), ("pasted-00", "0044 7911 123456", "447911123456")):
            await keys("a")
            await asyncio.to_thread(stand.script, 'tell application "System Events" to key code 51')
            await wait(1)
            expect("the field is empty before " + name, "9121234567" not in await digits())
            subprocess.run(["pbcopy"], input=number.encode(), check=False)
            await keys("v")
            await shot("number-" + name)
            expect("the number " + name, wanted in await digits() and "0044" not in await digits())
        await keys("a")  # With a number typed there is "Next" in the place of the QR code.
        await asyncio.to_thread(stand.script, 'tell application "System Events" to key code 51')
        await wait(2)
        await asyncio.to_thread(stand.click, "Вход по QR-коду", "Быстрый вход по QR-коду", "Log in by QR Code", "Quick log in using QR code")
        await wait(3)
        await shot("sign-in-qr")

        for i, person in enumerate(telegram.people[2:]):
            if i:
                await add_account()
                await shot("account-%d-asked" % (i + 2))
            telegram.waiting.append(person)
            # A token is asked for again when the last one is over; a new start of the screen asks at once.
            for step in range(40):
                if person not in telegram.waiting:
                    break
                await wait(1)
            expect("account %d enters" % (i + 2), person not in telegram.waiting)
            await wait(8)
            await language_chosen()
        await ready()
        await wait(2)
        await shot("accounts-from-chats")  # The number on the tab that is not chosen.
        await keys(",")
        await scroll(40)
        await shot("accounts")
        expect("five accounts in the settings", sum([await seen(one) for one in ("Варя", "Глеб", "Нина", "Роман", "Varya", "Gleb", "Nina", "Roman")]) >= 4)

    async def settings():
        """What is sold is not there, help and the version are ours."""
        russian = language == "ru"
        for kind in ("light", "dark"):
            await dark(kind == "dark")
            await ready()
            await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "," using command down')
            await wait(3)
            await shot("settings-" + kind)
            await scroll(-9)
            await shot("settings-end-" + kind, park=False)
            print("about", await asyncio.to_thread(stand.click, "О программе" if russian else "About"), flush=True)
            await wait(3)
            await shot("about-" + kind)
        await ready()
        await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "," using command down')
        await wait(3)
        await scroll(-9)
        print("question", await asyncio.to_thread(stand.click, "Задать вопрос" if russian else "Ask a Question"), flush=True)
        await wait(4)
        await shot("question")
        read = " ".join(await asyncio.to_thread(stand.find, "--all")).lower()  # The small title is read with other signs in it.
        support = "поддержка" in read or "support" in read
        print("ok  " if support else "FAIL", "a question goes to our support", flush=True)
        if not support:
            print("     seen:", read[:900], flush=True)
            failed.append("a question goes to our support")
        await scroll(-9)
        print("help", await asyncio.to_thread(stand.click, "Помощь" if russian else "Help"), flush=True)
        await wait(8)
        await shot("help")

    async def appear():
        """The page of themes: in the empty window and in the settings, by day and by night, and what a press changes."""
        globals().update(zip(("X", "Y", "WIDE", "HIGH"), WINDOWS[what][0]))
        blue, rum, lines, bubbles = ("Голубая" if language == "ru" else "Light Blue"), "Rum Highlight", ("Строками" if language == "ru" else "Lines"), ("Пузырями" if language == "ru" else "Bubbles")

        green = "Зелёная" if language == "ru" else "Green"

        async def press(name, *texts):
            text = texts[0]
            row = await asyncio.to_thread(stand.find, lines) if text == bubbles else None
            if row:  # Grey letters beside a chosen row are not always read: both views stand in one line, this one to the left.
                scenes.cliclick("c:%d,%d" % (X + 500, int(row[1])))
            elif not await asyncio.to_thread(stand.click, *texts):
                failed.append("nothing to press: %s, %s" % (text, name))
            await wait(3)
            if name:
                await shot(name)

        # The tails are on from the start; a build stored before that has them off until somebody turns them on.
        await asyncio.to_thread(subprocess.run, ["defaults", "write", "me.telenok.app", "telenok.messageTails", "-bool", "true"], check=False)
        for kind in ("dark", "light"):
            await dark(kind == "dark")
            await ready(tips=True)
            if kind == "dark":
                await ready(tips=True)  # At the first start the messages of the page are made before the Russian words come.
            await shot("empty-" + kind)
            if kind == "dark":
                await press("empty-blue", blue, green)  # In one row the blue one is out of sight.
                await press("", rum)
            await press("empty-lines-" + kind, lines)
            await press("", bubbles)
            await asyncio.to_thread(subprocess.run, ["open", "-a", str(target), "tg://settings/appearance"], check=False)
            await wait(5)
            await shot("settings-" + kind)
            # The switch and the slider follow the look that is pressed on the page they stand on.
            for name, looks in (("settings-end-blue-" + kind, (blue, green)), ("settings-end-" + kind, (rum,))):
                await press("settings-blue-" + kind if looks[0] == blue else "", *looks)
                scenes.cliclick("m:%d,400" % (X + WIDE - 300))
                await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "scroll"), "-40"], check=False)
                await wait(2)
                await shot(name, park=False)
                await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "scroll"), "40"], check=False)
                await wait(2)
        # Every other tip, to see that they are of the same make: by day in ours, then two by night in another theme.
        await ready(tips=True)
        for i in range(6):
            if i == 4:
                await dark(True)
                await ready(tips=True)
                await press("", blue, green)
            # The letters are read together with the arrow, or with the other button: the height is theirs, the button is to the right of the middle.
            found = await asyncio.to_thread(stand.find, "--part", "Дальше" if language == "ru" else "Next")
            if found:
                scenes.cliclick("c:%d,%d" % (max(int(found[0]), X + 788), int(found[1])))
            else:
                failed.append("no button to the next tip, tip-%d" % (i + 1))
            await wait(3)
            await shot("tip-%d" % (i + 1))

    async def store():
        """The pictures of the App Store's page: the whole desktop, invented people."""
        w, russian = telegram.words(), language == "ru"

        async def settings_open():
            await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "," using command down')
            await wait(3)

        await ready()  # The question about the language stands over everything until it is answered.
        if what in ("store", *WINDOWS) and what not in ("about", "screens", "button", "feed", "fresh", "upgrade", "over"):
            for i, person in enumerate(telegram.people[2:7 if what == "many" else 5]):
                await settings_open()
                await scroll(40)
                print("add", await asyncio.to_thread(stand.click, "Добавить аккаунт" if russian else "Add Account"), flush=True)
                await wait(6)
                telegram.waiting.append(person)
                for step in range(60):
                    if person not in telegram.waiting:
                        break
                    await wait(1)
                if person in telegram.waiting:
                    failed.append("account %d" % (i + 2))
                await wait(8)
                if person != telegram.people[-1]:
                    await ready()
            # The last one let in is the open one; the first has the letters.
            await ready()
            await settings_open()
            await scroll(40)
            print("first", await asyncio.to_thread(stand.click, "Вадим", "Vadim"), flush=True)
            await wait(6)
        async def letters(size):
            """The slider of the settings has eight stops, from 11 to 18."""
            await ready()
            await settings_open()
            await scroll(40)
            for _ in range(8):  # The other accounts push the line under the bar.
                line = await asyncio.to_thread(stand.find, "Оформление", "Appearance")
                if line and int(line[0]) < 420 and int(line[1]) < 560:
                    break
                await scroll(-2)
            await asyncio.to_thread(stand.click, "Оформление", "Appearance")
            await wait(4)
            for _ in range(8):
                row = await asyncio.to_thread(stand.find, "Font")  # The line under the slider.
                if row and int(row[1]) < Y + HIGH - 20:
                    break
                scenes.cliclick("m:%d,400" % (X + WIDE - 300))
                await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "scroll"), "-3"], check=False)
                await wait(1)
            if not row:
                await shot("no-size", park=False)
                failed.append("no size")
                return
            scenes.cliclick("c:%d,%d" % (518 + 72 * (size - 11), int(row[1]) - 39))
            await wait(2)
            await shot("appearance-%d" % size, park=False)

        async def alone(name):
            """The window without the desktop, its corners clear."""
            number = subprocess.run([os.path.join(os.environ["RUNNER_TEMP"], "window"), str(process.pid)], capture_output=True, text=True, check=False).stdout.strip()
            subprocess.run(["screencapture", "-x", "-o", "-l" + number, str(out / ("window-%s.png" % name))], check=False)

        async def beside(kind):
            """A chat opened from the quick switcher stands beside the settings, and the accounts stay on the left."""
            friend, last, opened = telegram.said()["rows"][-1][1], telegram.said()["lake"][-1][2], None
            await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "k" using command down')
            await wait(2)
            await asyncio.to_thread(subprocess.run, ["pbcopy"], input=friend.encode(), env={**os.environ, "LC_ALL": "en_US.UTF-8"}, check=False)
            await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "v" using command down')
            await wait(3)
            for _ in range(6):  # The first search is slow, and the key is lost then.
                scenes.cliclick("kp:return")
                await wait(4)
                opened = await asyncio.to_thread(stand.find, last)
                if opened:
                    break
            await wait(3)
            await shot("store-beside-" + kind)
            await alone("beside-" + kind)
            if not opened or not await asyncio.to_thread(stand.find, "Добавить аккаунт", "Add Account"):
                failed.append("no chat beside the accounts " + kind)

        async def screens():
            """Each screen: its picture, and the lines read on it that name Telegram."""
            await ready()
            named = []

            async def look(name):
                await shot(name)
                read = await asyncio.to_thread(subprocess.run, [os.path.join(os.environ["RUNNER_TEMP"], "find-text"), "--all"], capture_output=True, text=True, check=False)
                named.extend("%s\t%s" % (name, line) for line in read.stdout.strip().split(" | ") if re.search("telegram|телеграм", line, re.I))

            for i, one in enumerate(SCREENS):
                name = "%02d-%s" % (i, re.sub(r"\W+", "-", one).strip("-"))
                link = "tg://settings/" + one.lstrip("+")
                await asyncio.to_thread(subprocess.run, ["open", "-a", str(target), link.replace("settings/../", "")], check=False)
                await wait(3.5)
                await look(name)
                scenes.cliclick("kp:esc")  # A window over the settings would stay in every next picture.
                await wait(1)
                if process.poll() is not None:
                    print("CLOSED ITSELF", name, flush=True)
                    failed.append(name)
                    await ready()
            for i in range(1, 5):  # The menus of the bar on the top.
                await asyncio.to_thread(stand.script, 'tell application "System Events" to tell (first process whose unix id is %d) to click menu bar item %d of menu bar 1' % (process.pid, i + 1))
                await wait(1)
                await look("menu-%d" % i)
                scenes.cliclick("kp:esc")
                await wait(0.5)
            (out / "named.tsv").write_text("\n".join(named) + "\n")
            print("named", len(named), flush=True)

        async def whole():
            """The dark cards of a whole window."""
            globals().update(zip(("X", "Y", "WIDE", "HIGH"), WINDOWS[what][0]))
            await dark(True)
            if what == "about":  # Where people see the version: the window from the menu, then the end of the settings.
                await ready()
                await asyncio.to_thread(stand.script, 'tell application "System Events" to tell (first process whose unix id is %d) to click menu item 1 of menu 1 of menu bar item 2 of menu bar 1' % process.pid)
                await wait(3)
                await shot("about")
                place = await asyncio.to_thread(stand.find, "Лицензии" if language == "ru" else "Licenses")
                print("licenses at", place, flush=True)
                at = ",".join(place)

                # Links in the app's screens ask for the count of the press; cliclick tells none, a mouse does.
                def press(where):
                    subprocess.run([str(Path(os.environ["RUNNER_TEMP"]) / "mouse-click"), *where.split(",")], check=True)

                subprocess.run(["pbcopy"], input="nothing yet", text=True, check=False)
                await asyncio.to_thread(press, "%s,%d" % (place[0], int(place[1]) - 124))
                await wait(2)
                print("copied", repr(subprocess.run(["pbpaste"], capture_output=True, text=True, check=False).stdout), flush=True)
                await wait(3)
                await asyncio.to_thread(press, at)
                await wait(3)
                await shot("licenses")
                scenes.cliclick("kp:esc")
                await wait(1)
                scenes.cliclick("kp:esc")
                await wait(1)
                await settings_open()
                await scroll(-120)
                await shot("settings-end")
                return
            if what == "pins":  # The same window in three layouts from the one said, each without lines and with them.
                here = Path(os.environ["TELENOK_LOOK"]).parent.parent
                kind, first = re.fullmatch(r"(t?)(\d)[ab]", Path(os.environ["TELENOK_LOOK"]).parent.name).groups()
                for one in ("%s%d%s" % (kind, int(first) + i, side) for i in range(3) for side in "ab"):
                    os.environ["TELENOK_LOOK"], os.environ["TG_LOOM_OVERRIDES"] = str(here / one / "look.json"), str(here / one / "screens")
                    if (here / one / "trial").exists():
                        os.environ["TELENOK_TRIAL"] = (here / one / "trial").read_text()
                        os.environ["TELENOK_PLATES"] = "1"  # The newer build has flat plates of its own accord.
                    await ready()
                    if not await asyncio.to_thread(stand.click, w["Лена"]):
                        failed.append("no chat " + one)
                    await wait(7)  # The last picture of a row can come some seconds after its text.
                    scenes.cliclick("m:%d,%d" % (X + 700, Y + 300))
                    await wait(1)
                    await alone("pins-" + one)
                await shot("pins", park=False)
                return
            async def pressed(name):
                """A press on the row of the archive, as a film."""
                archive = await asyncio.to_thread(stand.find, "Архив", "Архив чатов", "Архив чатов ›", "Архив чатов >", "Archived Chats") or (X + 230, Y + 130)
                recording = subprocess.Popen(["screencapture", "-v", "-V", "4", "-x", str(out / ("archive-%s.mov" % name))], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
                await wait(2.2)
                print("archive", name, archive, flush=True)
                scenes.cliclick("c:%d,%d" % (int(archive[0]), int(archive[1])))
                await asyncio.to_thread(recording.wait)
                await shot("archive-" + name)

            if what == "fresh":  # The rings close by, a press on the archive as a film, a mini app; then the same press with its row folded into one line.
                await ready()
                await alone("list")
                await shot("list")
                await asyncio.to_thread(stand.click, w["Лена"])
                await wait(3)
                await alone("chat")
                await pressed("wide")
                scenes.cliclick("kp:esc")
                await wait(2)
                for name in APPS:
                    subprocess.run(["open", "-a", str(target), "tg://resolve?domain=%s&startapp=stand" % name], check=False)
                    await wait(5)
                    await shot(name + "-asked")
                    if await asyncio.to_thread(stand.click, "Запустить", "Продолжить", "Открыть", "Launch", "Continue", "Open", "OK"):
                        print("agreed", name, flush=True)
                    await wait(12)
                    await shot(name)
                subprocess.run(["defaults", "write", "me.telenok.app", "kArchiveIsHidden", "-int", "1"], check=False)
                await ready()
                await shot("folded")
                await pressed("folded")
                return
            if what == "over":  # Windows over the page: whom to send to, a question, a poll with its fields, the way out of an account.
                async def gone():
                    for _ in range(2):
                        scenes.cliclick("kp:esc")
                        await wait(1.5)

                async def opened(name, *words):
                    if not await asyncio.to_thread(stand.click, *words):
                        failed.append("no " + name)
                        await shot("no-" + name, park=False)
                        return False
                    await wait(4)
                    await shot(name)
                    return True

                await ready()
                await shot("list")
                subprocess.run(["open", "-a", str(target), "tg://msg?text=stand"], check=False)
                await wait(6)
                await shot("share")
                await gone()
                place = await asyncio.to_thread(stand.find, w["Лена"])
                if place:
                    scenes.cliclick("rc:%d,%d" % (int(place[0]), int(place[1])))
                    await wait(2)
                    await shot("menu", park=False)
                    await opened("delete", "Удалить чат", "Удалить", "Delete Chat", "Delete")
                    await gone()
                scenes.cliclick("c:%d,%d" % (X + 240, Y + 200))  # The first pinned chat is a group: polls are made there.
                await wait(4)
                await shot("group")
                scenes.cliclick("c:%d,%d" % (X + 422, Y + 644))
                await wait(2)
                await shot("attach", park=False)
                await opened("poll", "Опрос", "Poll")
                await gone()
                await settings_open()
                if await asyncio.to_thread(stand.click, "Изм.", "Изменить", "Edit"):
                    await wait(3)
                    for _ in range(4):
                        if await asyncio.to_thread(stand.find, "Выйти", "Log Out"):
                            break
                        await scroll(-6, over=700)
                    await opened("logout", "Выйти", "Log Out")
                else:
                    failed.append("no edit")
                    await shot("no-edit")
                return
            if what == "upgrade":  # What a person's settings keep of an earlier look gives way to today's; the colour a person chose stays.
                earlier = {one: os.environ[one] for one in ("TELENOK_LOOK", "TG_LOOM_OVERRIDES")}

                async def seen(name):
                    if not await asyncio.to_thread(stand.click, w["Лена"]):
                        failed.append("no chat " + name)
                    await wait(5)
                    scenes.cliclick("m:%d,%d" % (X + 700, Y + 300))
                    await wait(1)
                    await alone(name)

                for name, over, down in (("ours", 90, -39), ("own", -28, 49)):  # From the word "Дневная": the night theme's picture, then the third colour under it.
                    os.environ.update(earlier)
                    await ready()
                    await settings_open()
                    place = None
                    for step in range(10):
                        place = await asyncio.to_thread(stand.find, "Дневная" if russian else "Day")
                        if place and int(place[1]) < Y + 560:
                            break
                        if step == 0:
                            for _ in range(6):
                                line = await asyncio.to_thread(stand.find, "Оформление" if russian else "Appearance")
                                if line and int(line[0]) < 420 and int(line[1]) < Y + 540:
                                    break
                                await scroll(-2)
                            await asyncio.to_thread(stand.click, "Оформление" if russian else "Appearance")
                            await wait(4)
                        else:
                            await scroll(-2, over=700)
                    if not place:
                        failed.append("no themes " + name)
                        await shot("no-themes-" + name)
                        continue
                    scenes.cliclick("c:%d,%d" % (int(place[0]) + over, int(place[1]) + down))
                    await wait(4)
                    await shot(name + "-chosen", park=False)
                    await ready()
                    await seen(name + "-before")
                    for one in earlier:
                        os.environ.pop(one)
                    await ready()
                    await seen(name + "-after")
                return
            if what == "button":  # The send button as it is, then with an arrow in place of the plane.
                for name in ("now", "arrow"):
                    if name == "arrow":
                        os.environ["PREVIEW"] = os.environ["ARROW"]
                    await ready()
                    if not await asyncio.to_thread(stand.click, w["Лена"]):
                        failed.append("no chat " + name)
                    await wait(4)
                    scenes.cliclick("c:%d,%d" % (X + 600, Y + tall - 27))
                    await wait(1)
                    await asyncio.to_thread(subprocess.run, ["pbcopy"], input=("Привет! Уже еду" if russian else "Hi! On my way").encode(), env={**os.environ, "LC_ALL": "en_US.UTF-8"}, check=False)
                    for key in ("a", "v"):  # The draft of the first start is still there.
                        await asyncio.to_thread(stand.script, 'tell application "System Events" to keystroke "%s" using command down' % key)
                        await wait(1)
                    await wait(2)
                    await shot("button-" + name)
                    await alone("button-" + name)
                return
            if what == "screens":
                await screens()
                return
            if what == "many":  # Five more accounts: the gap between two sections is behind the bar.
                await ready()
                await settings_open()
                await scroll(40)
                await beside("dark")
                for more in (4, 8):
                    await window("set size of window 1 to {%d, %d}" % (WIDE, HIGH + more))
                    await wait(3)
                    await alone("many-%d" % more)
                return
            if what == "full":
                await ready()
                await settings_open()
                await scroll(40)
                await beside("dark")
                await window("set size of window 1 to {%d, %d}" % (WIDE, HIGH - 28))  # The next line of the settings is then behind the bar as a whole.
                await wait(3)
                await alone("low-dark")
            await ready()
            if what == "feed":
                # In a narrow list the bar names only the open tab: the third picture of the four.
                scenes.cliclick("c:%d,%d" % (X + 312, Y + HIGH - 49))
                await wait(8)
                if not await asyncio.to_thread(stand.find, "Лента", "Новости", "Feed", "News"):
                    failed.append("no News tab")
                await shot("feed")
                await alone("feed")
                # The posts are read on the right, the channels stand on the left.
                await scroll(-12, 650)
                await alone("feed-lower")
                await scroll(-60, 650)
                await alone("feed-end")
                await scroll(200, 650)
                # The rest of a run opens from its line; a post that says nothing by itself is not there.
                if await asyncio.to_thread(stand.find, "--part", "ФРАГМЕНТ", "FRAGMENT"):
                    failed.append("a fragment is in the feed")
                for turn in range(12):
                    await alone("feed-down-%02d" % turn)
                    if await asyncio.to_thread(stand.find, "--part", "от канала", "more from this channel"):
                        await alone("feed-run")
                        await asyncio.to_thread(stand.click, "--part", "от канала", "more from this channel")
                        await wait(3)
                        await alone("feed-run-open")
                        break
                    await scroll(-6, 650)
                else:
                    failed.append("no line for the rest of a run")
                await scroll(200, 650)
                place = await asyncio.to_thread(stand.find, "--part", ("Город на воде" if language == "ru" else "A city on the water"))
                if place:
                    scenes.cliclick("rc:%s,%s" % tuple(place))
                    await wait(2)
                    await shot("feed-menu", park=False)
                    if not await asyncio.to_thread(stand.find, "--part", "Не показывать в ленте", "Show in Feed"):
                        failed.append("no menu of a post")
                    scenes.cliclick("kp:esc")
                    await wait(1)
                if not await asyncio.to_thread(stand.click, "--part", ("Город на воде" if language == "ru" else "A city on the water")):
                    failed.append("no post of the channel in the feed")
                await wait(6)
                await shot("feed-post")
                # A folder at the side leads out of the feed to its chats, and the feed is there again after it.
                scenes.cliclick("c:%d,%d" % (X + 45, Y + 126))
                await wait(3)
                await alone("feed-folder")
                if await asyncio.to_thread(stand.find, "--part", ("Город на воде" if language == "ru" else "A city on the water")):
                    failed.append("a folder does not lead out of the feed")
                scenes.cliclick("c:%d,%d" % (X + 312, Y + HIGH - 49))
                await wait(3)
                # A report that was given up keeps the post, a report that went through takes it away.
                first = "Город на воде" if language == "ru" else "A city on the water"
                for sent in (False, True):
                    place = await asyncio.to_thread(stand.find, "--part", first)
                    if not place:
                        failed.append("the post left the feed without a report")
                        break
                    scenes.cliclick("rc:%s,%s" % tuple(place))
                    await wait(2)
                    if not await asyncio.to_thread(stand.click, "--part", "Пожаловаться", "Report"):
                        failed.append("no report in the menu of a post")
                    await wait(3)
                    await shot("feed-report", park=False)
                    if sent:
                        if not await asyncio.to_thread(stand.click, "--part", "Reason one"):
                            failed.append("no reasons of a report")
                        await wait(4)
                    else:
                        scenes.cliclick("kp:esc")
                        await wait(2)
                await alone("feed-reported")
                if getattr(telegram, "reported", 0) != 1 or await asyncio.to_thread(stand.find, "--part", first):
                    failed.append("a reported post is still in the feed")
                # Closed on the feed, the app opens on the feed.
                scenes.cliclick("c:%d,%d" % (X + 312, Y + HIGH - 49))
                await wait(3)
                await alone("feed-before-again")
                kept = subprocess.run("defaults read me.telenok.app | grep telenok.feed", shell=True, capture_output=True, text=True, check=False).stdout
                print("kept", kept.strip(), flush=True)
                await ready()
                await wait(6)
                await alone("feed-again")
                if not await asyncio.to_thread(stand.find, "--part", ("Плот из тростника" if language == "ru" else "A reed raft")):
                    failed.append("the app did not open on the feed it was closed on")
                return
            if what == "six":  # The same channel in a narrower window: the better of the two is taken.
                globals().update(X=166, WIDE=820)
                await ready()
                await asyncio.to_thread(stand.click, w["picture"])
                await wait(12)
                await alone("slim-dark")
                scenes.cliclick("kp:esc")
                globals().update(X=126, WIDE=900)
                await ready()
            titles = {"chat": w["Лена"], "group": w["news"], "picture": w["picture"], "olga": telegram.said()["rows"][1][1]}
            for name in ("group",) if what == "full" else ("picture", "chat", "olga"):
                if not await asyncio.to_thread(stand.click, titles[name]):
                    failed.append(name)
                await wait(12 if name == "picture" else 5)  # The pattern and the faces of those who commented.
                if name == "group":
                    scenes.cliclick("c:%d,%d" % (X + 45, Y + 203))
                    await wait(3)
                await shot("store-%s-dark" % name)
                await alone(name + "-dark")
                scenes.cliclick("kp:esc")
                await wait(2)

        async def conversations(kind):
            """The person's letters, then a group with its folder chosen on the left."""
            await ready()
            for name, title in (("chat", w["Лена"]), ("group", w["news"]), ("picture", w["picture"]), ("olga", telegram.said()["rows"][1][1])):
                if not await asyncio.to_thread(stand.click, title):
                    failed.append("%s %s" % (name, kind))
                await wait(12 if name == "picture" else 5)  # The pattern and the faces of those who commented.
                if name == "group":
                    scenes.cliclick("c:71,239")
                    await wait(3)
                await shot("store-%s-%s" % (name, kind))
                if name == "group":
                    scenes.cliclick("c:71,103")
                    await wait(1)
                scenes.cliclick("kp:esc")
                await wait(2)

        if what not in ("about", "screens", "button", "pins", "fresh", "over"):
            await letters(16)
        if what in WINDOWS:
            await whole()
            return
        for kind in ("light", "dark") if what == "store" else ("light",):
            await dark(kind == "dark")
            await ready()
            await settings_open()
            await scroll(40)
            await shot("store-accounts-" + kind)
            await beside(kind)
            if await asyncio.to_thread(stand.click, "Мой профиль", "My Profile"):  # Prettier beside the accounts than the switches.
                await wait(5)
                await shot("store-mine-" + kind)
            await conversations(kind)
            await asyncio.to_thread(stand.click, w["Лена"])
            await wait(3)
            scenes.cliclick("rc:370,591")  # The person's picture in the bar: the other accounts.
            await wait(2)
            await shot("store-switch-" + kind, park=False)
            scenes.cliclick("kp:esc")

    async def dark(on):
        await asyncio.to_thread(stand.script, 'tell application "System Events" to tell appearance preferences to set dark mode to %s' % ("true" if on else "false"))
        await wait(4)

    entered, failed = False, []
    try:
        start()
        end = time.monotonic() + 90
        while time.monotonic() < end and process.poll() is None and not entered:
            entered = any(one["event"] == "entered" for one in telegram.events)
            await wait(1)
        print("entered" if entered else "NOT ENTERED", process.poll(), flush=True)
        await wait(12)
        await shot("start")
        if entered:
            busy = asyncio.create_task(typing())
            if what == "side":
                await left()
            elif what == "points":
                await settings()
                await points()
            elif what == "settings":
                await settings()
            elif what == "appear":
                await appear()
            elif what in STORES:
                await store()
            else:
                await dark(True)
                await walk("dark")
                await dark(False)
                await walk("light")
            busy.cancel()
    finally:
        print("unanswered", telegram.unanswered, "failed", [one for one in telegram.events if one["event"] == "method failed"][:12], flush=True)
        stand.crashes(out, 20 if process.poll() is not None else 0)
        process.kill()
        server.close()
    if failed:
        print("FAILED", failed, flush=True)
    return 0 if entered and not failed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(*map(Path, sys.argv[1:6]), sys.argv[6], (sys.argv[7:] or [""])[0])))
