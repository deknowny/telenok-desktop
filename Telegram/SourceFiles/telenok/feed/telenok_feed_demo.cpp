/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_demo.h"

#include <QtCore/QDateTime>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtGui/QLinearGradient>
#include <QtGui/QPainter>
#include <QtGui/QPainterPath>

namespace Telenok::Feed::Demo {
namespace {

constexpr auto kRed = 0;
constexpr auto kOrange = 1;
constexpr auto kViolet = 2;
constexpr auto kGreen = 3;
constexpr auto kBlue = 5;

const auto kPicturePrefix = u"demo:"_q;

[[nodiscard]] int64 Now() {
	return QDateTime::currentSecsSinceEpoch();
}

[[nodiscard]] QString Iso(int64 seconds) {
	return FormatDate(seconds * 1000);
}

// The iOS debug account's pictures (telenokDebugAccountPhotos), drawn the
// same: a misty forest, an evening park, sea hills, a bowl of soup.
[[nodiscard]] QImage Picture(int index) {
	static const uint32 palettes[4][3] = {
		{ 0xC9D6CF, 0x5E7F6E, 0x23382E },
		{ 0xF4C27A, 0xC0607A, 0x2E2850 },
		{ 0xF7B267, 0x7FB0C0, 0x2A4A55 },
		{ 0xF3E3C3, 0xE39B4B, 0x8A3B12 },
	};
	index = std::clamp(index, 0, 3);
	const auto w = 1280;
	const auto h = (index == 3) ? 1280 : 860;
	auto result = QImage(w, h, QImage::Format_ARGB32_Premultiplied);
	auto p = QPainter(&result);
	p.setRenderHint(QPainter::Antialiasing);
	auto gradient = QLinearGradient(0, 0, 0, h);
	gradient.setColorAt(0., QColor::fromRgb(palettes[index][0]));
	gradient.setColorAt(0.55, QColor::fromRgb(palettes[index][1]));
	gradient.setColorAt(1., QColor::fromRgb(palettes[index][2]));
	p.fillRect(0, 0, w, h, gradient);
	p.setPen(Qt::NoPen);
	p.setBrush(QColor(0x10, 0x14, 0x0F, 0x59));
	if (index == 0) {
		const int trunks[6][2] = {
			{ 120, 70 }, { 330, 46 }, { 520, 90 },
			{ 760, 38 }, { 930, 110 }, { 1150, 60 },
		};
		for (const auto &trunk : trunks) {
			p.drawRect(trunk[0], 0, trunk[1], h);
		}
	} else if (index == 3) {
		p.setBrush(QColor(255, 255, 255, 0xD9));
		p.drawEllipse(240, 240, 800, 800);
		p.setBrush(QColor(0xE0, 0x8A, 0x2E));
		p.drawEllipse(300, 300, 680, 680);
	} else {
		auto hill = QPainterPath(QPointF(0, h * 0.7));
		hill.cubicTo(w * 0.3, h * 0.45, w * 0.6, h * 0.85, w, h * 0.6);
		hill.lineTo(w, h);
		hill.lineTo(0, h);
		hill.closeSubpath();
		p.drawPath(hill);
	}
	return result;
}

[[nodiscard]] QJsonObject Person(
		int64 id,
		const QString &name,
		int color,
		const QString &username = QString()) {
	auto result = QJsonObject{
		{ u"id"_q, double(id) },
		{ u"kind"_q, u"user"_q },
		{ u"name"_q, name },
		{ u"hue"_q, (color + 0.5) / 7. },
	};
	if (!username.isEmpty()) {
		result.insert(u"username"_q, username);
	}
	return result;
}

[[nodiscard]] QJsonObject Stats(int likes, int comments, int views) {
	return QJsonObject{
		{ u"likes"_q, likes },
		{ u"comments"_q, comments },
		{ u"shares"_q, 0 },
		{ u"views"_q, views },
	};
}

struct ChannelPost {
	int64 channelId = 0;
	QString title;
	int color = 0;
	bool discussion = true;
	int index = 0;
	int64 minutesAgo = 0;
	QString text;
	int photo = -1;
	int views = 0;
};

[[nodiscard]] QJsonObject Channel(
		const ChannelPost &data,
		QJsonObject reactions = {},
		int comments = -1) {
	const auto messageId = 100 - data.index;
	if (reactions.isEmpty()) {
		const auto base = std::max(3, data.views / 400);
		reactions.insert(u"👍"_q, base);
		reactions.insert(u"❤"_q, std::max(1, base / 3));
		if (!data.index) {
			reactions.insert(u"🔥"_q, std::max(1, base / 7));
		}
	}
	if (comments < 0) {
		comments = data.discussion ? std::max(2, data.views / 1700) : 0;
	}
	auto result = QJsonObject{
		{ u"id"_q, u"c%1-%2"_q.arg(data.channelId).arg(messageId) },
		{ u"author"_q, QJsonObject{
			{ u"id"_q, QString::number(data.channelId) },
			{ u"account"_q, u"channel"_q },
			{ u"tg_id"_q, double(data.channelId) },
			{ u"handle"_q, QString() },
			{ u"name"_q, data.title },
			{ u"peer_color"_q, QJsonObject{ { u"id"_q, data.color } } },
		} },
		{ u"channel_message_id"_q, messageId },
		{ u"published_at"_q, Iso(Now() - data.minutesAgo * 60) },
		{ u"text"_q, data.text },
		{ u"entities"_q, QJsonArray() },
		{ u"stats"_q, Stats(0, comments, data.views) },
		{ u"score"_q, 0.5 },
		{ u"liked"_q, false },
		{ u"reaction_counts"_q, reactions },
	};
	if (data.photo >= 0) {
		result.insert(u"media"_q, QJsonObject{
			{ u"photo"_q, QJsonObject{ { u"_0"_q, QJsonObject{
				{ u"url"_q, kPicturePrefix + QString::number(data.photo) },
				{ u"width"_q, 1280 },
				{ u"height"_q, (data.photo == 3) ? 1280 : 860 },
			} } } },
		});
	}
	if (data.discussion) {
		result.insert(u"discussion"_q, QJsonObject{
			{ u"group_id"_q, 900000001. },
			{ u"top_message_id"_q, 1 },
		});
		result.insert(u"top_commenters"_q, QJsonArray{
			Person(9600001, u"Анна Соколова"_q, 5),
			Person(9600002, u"Борис"_q, 6),
			Person(9600003, u"Вера Лес"_q, 0),
		});
	}
	return result;
}

// The owner's «привет!!» and Telenok's welcome post (telenokDebugStandPeople).
[[nodiscard]] QJsonArray People() {
	const auto welcome = u"Что такое Телёнок\nПосты всех ваших каналов "
		"в одной ленте, новые сверху. Листайте, реагируйте, обсуждайте."_q;
	return QJsonArray{
		QJsonObject{
			{ u"id"_q, u"1"_q },
			{ u"author"_q, QJsonObject{
				{ u"id"_q, u"1"_q },
				{ u"account"_q, u"user"_q },
				{ u"tg_id"_q, 5441187193. },
				{ u"handle"_q, u"deknw"_q },
				{ u"name"_q, u"Ян"_q },
				{ u"hue"_q, 0.28 },
			} },
			{ u"channel_message_id"_q, 0 },
			{ u"published_at"_q, Iso(1795730548) },
			{ u"text"_q, u"привет!!"_q },
			{ u"stats"_q, Stats(2, 3, 37) },
			{ u"app_thread"_q, true },
			{ u"top_commenters"_q, QJsonArray{
				Person(9600011, u"Мария Соколова"_q, 2, u"maria_s"_q),
				Person(777001, u"Вы"_q, 0),
			} },
			{ u"score"_q, 0.05 },
			{ u"liked"_q, false },
			{ u"reaction_counts"_q, QJsonObject() },
		},
		QJsonObject{
			{ u"id"_q, u"welcome-1"_q },
			{ u"author"_q, QJsonObject{
				{ u"id"_q, u"telenok"_q },
				{ u"account"_q, u"editorial"_q },
				{ u"handle"_q, u"telenokapp"_q },
				{ u"name"_q, u"Телёнок"_q },
				{ u"hue"_q, 0.5 },
				{ u"verified"_q, true },
			} },
			{ u"channel_message_id"_q, 0 },
			{ u"published_at"_q, Iso(1795770000) },
			{ u"text"_q, welcome },
			{ u"entities"_q, QJsonArray{ QJsonObject{
				{ u"kind"_q, u"bold"_q },
				{ u"offset"_q, 0 },
				{ u"length"_q, 17 },
			} } },
			{ u"stats"_q, Stats(0, 0, 0) },
			{ u"score"_q, 0. },
			{ u"liked"_q, false },
			{ u"reaction_counts"_q, QJsonObject() },
		},
	};
}

// The channels' posts, newest first (TelenokDebugFeedAccount).
[[nodiscard]] QJsonArray Channels() {
	const auto giveaway = u"Дарим 3 консоли и 30 игр — чтобы вы могли "
		"бесплатно залететь в самую ожидаемую игру года!\n\nУсловия: быть "
		"подписанным на канал и нажать «Участвую!» под этим постом. "
		"Победителей выберем 8 декабря, первых троих ждёт сюрприз."_q;
	auto club = Channel({
		.channelId = 9500008,
		.title = u"Игровой клуб"_q,
		.color = kViolet,
		.index = 0,
		.minutesAgo = 2,
		.text = giveaway,
		.photo = 0,
		.views = 84100,
	}, QJsonObject{
		{ u"👍"_q, 1219 },
		{ u"❤"_q, 257 },
		{ u"🔥"_q, 73 },
		{ u"😂"_q, 21 },
		{ u"🤔"_q, 20 },
		{ u"🎉"_q, 8 },
		{ u"🤯"_q, 6 },
	}, 42);
	club.insert(u"entities"_q, QJsonArray{ QJsonObject{
		{ u"kind"_q, u"spoiler"_q },
		{ u"offset"_q, int(giveaway.indexOf(u"сюрприз"_q)) },
		{ u"length"_q, 7 },
	} });
	club.insert(u"forward"_q, QJsonObject{ { u"name"_q, u"Jet Feed"_q } });
	club.insert(u"edited_at"_q, Iso(Now() - 60));
	club.insert(u"buttons"_q, QJsonArray{
		QJsonArray{ QJsonObject{
			{ u"text"_q, u"Участвую! (1 219)"_q },
			{ u"kind"_q, u"callback"_q },
			{ u"data"_q, u"am9pbg=="_q },
		} },
		QJsonArray{ QJsonObject{
			{ u"text"_q, u"Правила"_q },
			{ u"kind"_q, u"url"_q },
			{ u"url"_q, u"https://telenok.me"_q },
		} },
	});
	const auto post = [](
			int64 id,
			const QString &title,
			int color,
			bool discussion,
			int index,
			int64 minutes,
			const QString &text,
			int photo,
			int views) {
		return Channel({
			.channelId = id,
			.title = title,
			.color = color,
			.discussion = discussion,
			.index = index,
			.minutesAgo = minutes,
			.text = text,
			.photo = photo,
			.views = views,
		});
	};
	return QJsonArray{
		club,
		post(9500001, u"Кино и горы"_q, kViolet, true, 0, 42, u"Утро в секвойном лесу: туман ещё держится между стволами."_q, 0, 12400),
		post(9500002, u"Код по утрам"_q, kRed, true, 0, 95, u"Сегодня разбираем, почему простые вещи работают дольше сложных. Вход в курс: https://example.com/login#signin"_q, -1, 2300),
		post(9500003, u"Город"_q, kBlue, true, 0, 130, u"С понедельника на Садовом новые выделенки. Схема — в комментариях."_q, -1, 48000),
		post(9500004, u"Морская станция"_q, kGreen, true, 0, 180, u"Два кадра с одной прогулки: холмы на закате и волны у берега."_q, 2, 5400),
		post(9500005, u"Кухня без спешки"_q, kOrange, false, 0, 240, u"Суп на выходные: тыква, имбирь и немного кокосового молока."_q, 3, 3900),
		post(9500006, u"Наука просто"_q, kBlue, true, 0, 300, u"Почему небо голубое, а закат красный — коротко и без формул."_q, -1, 31000),
		post(9500007, u"Пустыня и люди"_q, kOrange, true, 0, 360, u"Ночь в пустыне: минус пять, и звёзд столько, что видно Млечный Путь."_q, 0, 9700),
		post(9500003, u"Город"_q, kBlue, true, 1, 420, u"Вечером в парке включат фонтаны — последний раз в этом сезоне."_q, 1, 21000),
		post(9500001, u"Кино и горы"_q, kViolet, true, 1, 600, u"Маршрут выходного дня: три озера и перевал. Карта — в комментариях."_q, -1, 8100),
		post(9500002, u"Код по утрам"_q, kRed, true, 1, 900, u"Пять привычек, которые экономят час в день. Первая — закрывать вкладки."_q, -1, 4100),
	};
}

// What the debug account has none of, for this card's own parts
// (TELENOK_FEED_DEMO_EXTRA): an album, a long text, a link preview.
const auto kLinkPostId = u"c9500002-97"_q;

[[nodiscard]] QJsonArray Extras() {
	auto album = Channel({
		.channelId = 9500004,
		.title = u"Морская станция"_q,
		.color = kGreen,
		.index = 2,
		.minutesAgo = 20,
		.text = u"Пять кадров с одной прогулки: холмы на закате, "
			"волны у берега и туман в лесу."_q,
		.views = 6100,
	});
	auto images = QJsonArray();
	for (const auto index : { 2, 1, 0, 3, 2 }) {
		images.push_back(QJsonObject{
			{ u"url"_q, kPicturePrefix + QString::number(index) },
			{ u"width"_q, 1280 },
			{ u"height"_q, (index == 3) ? 1280 : 860 },
		});
	}
	album.insert(u"media"_q, QJsonObject{
		{ u"album"_q, QJsonObject{ { u"_0"_q, images } } },
	});
	const auto paragraph = u"Небо голубое, потому что воздух рассеивает "
		"синий свет сильнее красного: короткие волны отскакивают от молекул "
		"чаще длинных. Днём солнце высоко, и до нас доходит рассеянный "
		"синий со всех сторон. "_q;
	const auto sunset = u"Вечером свет идёт к нам через толщу воздуха в "
		"десятки раз больше. Синий по дороге рассеивается в стороны, и "
		"остаются жёлтый, оранжевый и красный. Поэтому закат тёплый, а в "
		"горах, где воздух чище, небо темнее и глубже. "_q;
	auto science = Channel({
		.channelId = 9500006,
		.title = u"Наука просто"_q,
		.color = kBlue,
		.index = 2,
		.minutesAgo = 35,
		.text = paragraph + paragraph + u"\n\n"_q
			+ sunset + sunset + u"\n\n"_q
			+ paragraph + sunset,
		.views = 27000,
	});
	auto code = Channel({
		.channelId = 9500002,
		.title = u"Код по утрам"_q,
		.color = kRed,
		.index = 3,
		.minutesAgo = 50,
		.text = u"Новый выпуск: почему простые вещи работают дольше "
			"сложных. telenok.me"_q,
		.views = 3100,
	});
	return QJsonArray{ album, code, science };
}

[[nodiscard]] std::vector<PersonPost> Parse(const QJsonArray &items) {
	const auto json = QJsonDocument(
		QJsonObject{ { u"items"_q, items } }).toJson(QJsonDocument::Compact);
	auto result = std::vector<PersonPost>();
	if (const auto page = ParseFeedPage(json)) {
		for (const auto &post : page->items) {
			result.push_back(PersonPost::FromAny(post));
		}
	}
	return result;
}

} // namespace

bool Enabled() {
	return qEnvironmentVariableIsSet("TELENOK_FEED_DEMO");
}

int StartTab() {
	return std::clamp(qEnvironmentVariableIntValue("TELENOK_FEED_DEMO_TAB"), 0, 2);
}

bool StartThread() {
	return qEnvironmentVariableIsSet("TELENOK_FEED_DEMO_THREAD");
}

bool Extra() {
	return qEnvironmentVariableIsSet("TELENOK_FEED_DEMO_EXTRA");
}

bool CallInvite() {
	return qEnvironmentVariableIsSet("TELENOK_FEED_DEMO_INVITE");
}

std::optional<QString> Licenses() {
	return qEnvironmentVariableIsSet("TELENOK_FEED_DEMO_LICENSES")
		? std::make_optional(qEnvironmentVariable("TELENOK_FEED_DEMO_LICENSES"))
		: std::nullopt;
}

std::vector<PersonPost> New() {
	auto all = Extra() ? Extras() : QJsonArray();
	for (const auto &post : People()) {
		all.push_back(post);
	}
	for (const auto &post : Channels()) {
		all.push_back(post);
	}
	return Parse(all);
}

std::vector<PersonPost> Following() {
	return Parse(Channels());
}

std::vector<PersonPost> Mine() {
	auto result = std::vector<PersonPost>();
	for (auto &post : New()) {
		if (post.id == u"1"_q
			|| post.authorId == u"9500001"_q
			|| post.authorId == u"9500004"_q) {
			result.push_back(std::move(post));
		}
	}
	return result;
}

std::optional<CommentsPage> Thread(const QString &postId) {
	if (postId != u"1"_q) {
		return std::nullopt;
	}
	const QString texts[] = {
		u"Привет! Рада, что ты тут 🙂"_q,
		u"Поддерживаю, ждём первых постов"_q,
		u"Спасибо! Скоро будут"_q,
	};
	auto comments = QJsonArray();
	for (auto i = 0; i != 3; ++i) {
		const auto me = (i % 2 == 1);
		auto comment = QJsonObject{
			{ u"message_id"_q, i + 1 },
			{ u"score"_q, 0.5 },
			{ u"folded"_q, false },
			{ u"text"_q, texts[i] },
			{ u"date"_q, Iso(1795731000 + i * 600) },
			{ u"reactions"_q, i ? 0 : 2 },
			{ u"own"_q, me },
			{ u"author"_q, me
				? Person(777001, u"Вы"_q, 0)
				: Person(9600011, u"Мария Соколова"_q, 2, u"maria_s"_q) },
		};
		if (i > 0) {
			comment.insert(u"reply_to"_q, i);
		}
		comments.push_back(comment);
	}
	const auto page = QJsonObject{
		{ u"post_id"_q, u"1"_q },
		{ u"count"_q, 3 },
		{ u"thread"_q, u"telenok"_q },
		{ u"can_comment"_q, true },
		{ u"can_hide"_q, false },
		{ u"comments"_q, comments },
	};
	return ParseCommentsPage(
		QJsonDocument(page).toJson(QJsonDocument::Compact));
}

CardData Card(const PersonPost &post) {
	auto result = CardFromServer(post);
	if (post.id == kLinkPostId) {
		result.link = CardLink{
			.site = u"Телёнок"_q,
			.title = u"Простые вещи работают дольше"_q,
			.text = u"Пять привычек, которые экономят час в день, и одна, "
				"которая его отнимает."_q,
			.url = u"https://telenok.me"_q,
			.picture = { .image = Picture(3), .width = 1280, .height = 1280 },
		};
	}
	for (auto &picture : result.pictures) {
		if (picture.url.startsWith(kPicturePrefix)) {
			picture.image = Picture(
				picture.url.mid(kPicturePrefix.size()).toInt());
			picture.url = QString();
		}
	}
	return result;
}

} // namespace Telenok::Feed::Demo
