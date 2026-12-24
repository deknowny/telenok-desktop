/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_standalone.h"

#include <QtCore/QRegularExpression>
#include <QtCore/QStringList>

namespace Telenok::Feed {
namespace {

constexpr auto kWirePostsPerDay = 30.;
constexpr auto kWireMaxChars = 160;
constexpr auto kShortText = 40;
constexpr auto kBareLinkChars = 25;
constexpr auto kReplyMaxChars = 140;
constexpr auto kTailGap = 3600;
constexpr auto kBoilerplateShare = 0.4;
constexpr auto kAutopostShare = 0.6;

// An autoposter is told by its posts of the last 30 days before the newest
// one, when there are at least 8 of them: a channel silent for years that
// came back as an autoposter kept its old posts' share.
constexpr auto kAutopostSeconds = 30 * 86400;
constexpr auto kAutopostRecentPosts = 8;

constexpr auto kRunLimit = 3;

// <w>, <W>, <d>, <s>, <S> and <e> (the end of a word) are spelled out, as in
// Android's filter: what \w takes in differs between the regexp libraries.
[[nodiscard]] QRegularExpression Pattern(const char *text) {
	auto pattern = QString::fromUtf8(text);
	pattern.replace(u"<w>"_q, u"[\\p{L}\\p{N}_]"_q);
	pattern.replace(u"<W>"_q, u"[^\\p{L}\\p{N}_]"_q);
	pattern.replace(u"<d>"_q, u"\\p{Nd}"_q);
	pattern.replace(u"<s>"_q, u"[\\s\\x{85}\\p{Z}]"_q);
	pattern.replace(u"<S>"_q, u"[^\\s\\x{85}\\p{Z}]"_q);
	pattern.replace(u"<e>"_q, u"(?![\\p{L}\\p{N}_])"_q);
	auto result = QRegularExpression(
		pattern,
		QRegularExpression::CaseInsensitiveOption);
	Assert(result.isValid());
	return result;
}

[[nodiscard]] bool Has(const QRegularExpression &pattern, const QString &text) {
	return pattern.match(text).hasMatch();
}

const QRegularExpression &UrlPattern() {
	static const auto result = Pattern(
		"(https?://<S>+|t\\.me/<S>+|www\\.<S>+)");
	return result;
}

[[nodiscard]] bool IsContinuation(const QString &line) {
	static const auto pattern = Pattern(
		"^(продолжение|окончание|часть<s>*<d>|ч\\.<s>*<d>|part<s>*<d>"
		"|continued)<e>");
	return Has(pattern, line);
}

[[nodiscard]] bool IsLinkLabel(const QString &line) {
	static const auto pattern = Pattern(
		"^<W>*(источник|source|подробнее|читать (далее|полностью)"
		"|read more|ссылка|link)<W>*$");
	return Has(pattern, line);
}

[[nodiscard]] bool IsDeictic(const QString &line) {
	static const auto pattern = Pattern(
		"^(выше|см\\.? выше|начало|upd|апд|update|\\+1|\\+\\+|👆|☝|⬆|↑"
		"|а теперь|вот (тут|здесь|он|она|оно|они|это|эта|этот)<e>"
		"|кстати,? (вот|тут)|ответ<e>|ответы<e>|итоги опроса"
		"|результаты опроса|above|continued|part<s>*<d>|see above)");
	return Has(pattern, line);
}

[[nodiscard]] bool IsDigestHead(const QString &line) {
	static const auto pattern = Pattern(
		"(главн<w>* (новост|за)|новости к этому часу|дайджест|digest"
		"|самые интересные|публикации за|в (утреннем|вечернем) выпуске"
		"|итоги (дня|недели)|что (произошло|случилось) за|коротко о)");
	return Has(pattern, line);
}

[[nodiscard]] bool IsBullet(const QString &line) {
	static const auto pattern = Pattern(
		"^(<W>{1,3}<s>?|<d>+[.)]<s>|[-–—•▪◻·›]<s>?)");
	return Has(pattern, line);
}

// In code points, as the reference counts.
[[nodiscard]] int Length(const QString &text) {
	return int(ranges::count_if(text, [](QChar ch) {
		return !ch.isLowSurrogate();
	}));
}

[[nodiscard]] QStringList Lines(const QString &text) {
	auto result = QStringList();
	for (const auto &line : text.split('\n')) {
		if (!line.trimmed().isEmpty()) {
			result.push_back(line);
		}
	}
	return result;
}

// A line as the channel's repeats are counted: links and numbers do not tell
// two signatures apart.
[[nodiscard]] QString Normalized(const QString &line) {
	static const auto digits = Pattern("<d>+");
	static const auto spaces = Pattern("<s>+");
	return line.trimmed().toLower().replace(
		UrlPattern(),
		u"U"_q
	).replace(digits, u"0"_q).replace(spaces, u" "_q);
}

// A post as the feed shows it: an album is one, its text the captioned
// message's.
struct Card {
	std::vector<int64> ids;
	StandalonePost first;
	QString text;
	bool linkEntity = false;
};

[[nodiscard]] std::vector<Card> Cards(std::vector<StandalonePost> posts) {
	ranges::sort(posts, ranges::less(), &StandalonePost::id);
	auto result = std::vector<Card>();
	auto albums = std::map<uint64, int>();
	for (const auto &post : posts) {
		if (post.text.isEmpty() && post.media == StandaloneMedia::None) {
			continue;
		}
		const auto album = post.groupedId
			? albums.find(post.groupedId)
			: end(albums);
		if (album != end(albums)) {
			auto &card = result[album->second];
			card.ids.push_back(post.id);
			if (card.text.isEmpty() && !post.text.isEmpty()) {
				card.text = post.text;
				card.linkEntity = post.linkEntity;
			}
			continue;
		}
		if (post.groupedId) {
			albums.emplace(post.groupedId, int(result.size()));
		}
		result.push_back({
			.ids = { post.id },
			.first = post,
			.text = post.text,
			.linkEntity = post.linkEntity,
		});
	}
	return result;
}

// What a channel's newest posts say about it.
struct Profile {
	std::set<QString> boilerplate;
	bool wire = false;
	bool autoposter = false;
};

[[nodiscard]] Profile ProfileOf(const std::vector<Card> &cards) {
	auto result = Profile();
	const auto n = int(cards.size());
	auto counts = std::map<QString, int>();
	auto first = std::numeric_limits<int64>::max();
	auto last = std::numeric_limits<int64>::min();
	for (const auto &card : cards) {
		auto own = std::set<QString>();
		for (const auto &line : Lines(card.text)) {
			own.insert(Normalized(line));
		}
		for (const auto &line : own) {
			++counts[line];
		}
		first = std::min(first, card.first.date);
		last = std::max(last, card.first.date);
	}
	if (n >= 5) {
		const auto threshold = std::max(3., kBoilerplateShare * n);
		for (const auto &[line, count] : counts) {
			if (count >= threshold) {
				result.boilerplate.insert(line);
			}
		}
		const auto autoposts = [&](int64 since) {
			auto judged = 0;
			auto buttons = 0;
			auto viaBot = 0;
			for (const auto &card : cards) {
				if (card.first.date >= since) {
					++judged;
					buttons += card.first.buttons ? 1 : 0;
					viaBot += card.first.viaBot ? 1 : 0;
				}
			}
			const auto share = double(std::max(buttons, viaBot)) / judged;
			return std::pair(judged, share >= kAutopostShare);
		};
		const auto recent = autoposts(last - kAutopostSeconds);
		result.autoposter = (recent.first >= kAutopostRecentPosts)
			? recent.second
			: autoposts(first).second;
	}
	const auto days = (n > 1) ? ((last - first) / 86400.) : 0.;
	result.wire = (n >= 10)
		&& (days > 0.)
		&& ((n - 1) / days >= kWirePostsPerDay);
	return result;
}

// The post's own words: without the channel's repeated lines (signatures,
// «подписаться») and links out.
[[nodiscard]] QString AuthorText(const Profile &profile, const QString &text) {
	auto own = QStringList();
	for (const auto &line : Lines(text)) {
		if (!profile.boilerplate.contains(Normalized(line))
			&& !IsLinkLabel(line.trimmed())) {
			own.push_back(line);
		}
	}
	return own.join('\n').replace(UrlPattern(), QString()).trimmed();
}

[[nodiscard]] bool IsDigest(const QString &text) {
	const auto lines = Lines(text);
	if (lines.size() < 5) {
		return false;
	}
	auto bullets = 0;
	auto brief = 0;
	for (auto i = 1; i != int(lines.size()); ++i) {
		const auto line = lines[i].trimmed();
		bullets += IsBullet(line) ? 1 : 0;
		brief += (Length(line) <= 120) ? 1 : 0;
	}
	return (bullets >= 4)
		&& (brief >= 0.7 * (int(lines.size()) - 1))
		&& IsDigestHead(lines.front().trimmed());
}

[[nodiscard]] std::optional<StandaloneReason> Verdict(
		const Card &card,
		const Card *previous,
		const Profile &profile) {
	using Media = StandaloneMedia;
	using Reason = StandaloneReason;

	if (profile.autoposter) {
		return Reason::Autoposter;
	}
	const auto own = AuthorText(profile, card.text);
	const auto length = Length(own);
	const auto media = card.first.media;
	const auto album = (card.ids.size() > 1);
	const auto rich = album
		|| (media == Media::Video)
		|| (media == Media::Round)
		|| (media == Media::Poll)
		|| (media == Media::Audio)
		|| (media == Media::Voice);
	if (own.isEmpty()) {
		const auto tail = (media == Media::Photo)
			|| (media == Media::File)
			|| (media == Media::Gif)
			|| (media == Media::Sticker)
			|| (media == Media::Poll);
		if (tail
			&& !album
			&& previous
			&& (card.first.date - previous->first.date <= kTailGap)) {
			return Reason::Fragment;
		} else if (media == Media::WebPage || media == Media::None) {
			return Reason::Fragment;
		}
	} else {
		const auto line = own.section('\n', 0, 0);
		if (IsContinuation(line) || (length < 400 && IsDeictic(line))) {
			return Reason::Fragment;
		}
	}
	if (card.first.replyInChannel && length < kReplyMaxChars && !rich) {
		return Reason::Fragment;
	} else if (media == Media::None && !own.isEmpty() && length < kShortText) {
		return Reason::Fragment;
	} else if (length < kBareLinkChars
		&& (card.linkEntity || Has(UrlPattern(), card.text))
		&& (media == Media::None || media == Media::WebPage)) {
		return Reason::Link;
	} else if (IsDigest(card.text)) {
		return Reason::Digest;
	} else if (profile.wire
		&& length < kWireMaxChars
		&& !album
		&& media != Media::Video
		&& media != Media::Round) {
		return Reason::Wire;
	}
	return std::nullopt;
}

} // namespace

std::map<int64, StandaloneReason> StandaloneHidden(
		std::vector<StandalonePost> posts,
		int judged) {
	ranges::sort(posts, ranges::greater(), &StandalonePost::id);
	const auto profile = ProfileOf(Cards(std::vector<StandalonePost>(
		posts.begin(),
		posts.begin() + std::clamp(judged, 0, int(posts.size())))));
	auto cards = Cards(std::move(posts));
	ranges::stable_sort(cards, ranges::less(), [](const Card &card) {
		return card.first.date;
	});
	auto result = std::map<int64, StandaloneReason>();
	const Card *previous = nullptr;
	for (const auto &card : cards) {
		if (const auto reason = Verdict(card, previous, profile)) {
			for (const auto id : card.ids) {
				result.emplace(id, *reason);
			}
		}
		previous = &card;
	}
	return result;
}

std::vector<FeedRun> FeedRuns(
		const std::vector<uint64> &channels,
		const std::function<bool(int)> &opened) {
	auto result = std::vector<FeedRun>();
	const auto count = int(channels.size());
	for (auto from = 0; from != count;) {
		auto end = from + 1;
		while (end != count && channels[end] == channels[from]) {
			++end;
		}
		auto fold = (end - from > kRunLimit);
		for (auto i = from; fold && i != end; ++i) {
			fold = !opened(i);
		}
		const auto till = fold ? (from + kRunLimit) : end;
		result.push_back({ from, till, end - till });
		from = end;
	}
	return result;
}

HistoryPage ReadHistoryPage(
		int64 offset,
		const std::vector<int64> &ids,
		bool last) {
	auto result = HistoryPage{ .offset = offset };
	for (const auto id : ids) {
		if (id > 0 && (!result.offset || id < result.offset)) {
			result.offset = id;
			result.ids.push_back(id);
		}
	}
	result.exhausted = last || result.ids.empty();
	return result;
}

} // namespace Telenok::Feed
