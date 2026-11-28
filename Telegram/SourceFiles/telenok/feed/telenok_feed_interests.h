/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/feed/telenok_feed_api.h"

#include <QtCore/QByteArray>
#include <QtCore/QString>
#include <QtCore/QStringList>

#include <cstdint>
#include <map>
#include <optional>
#include <set>
#include <vector>

// The cold start of «Новое»: the person's own channels are scored here
// against the server's topic keyword table (GET /v1/topics), only
// {topic id: weight} leaves (POST /v1/profile). The subscription list,
// titles and texts never do. Also the measures of comments and the mixing
// of the server's posts into the subscriptions' feed.
namespace Telenok::Feed {

// The server's term rules (server/src/terms.rs) over code points:
// lowercase, ё → е, split on anything but letters, digits, _ and #;
// #tag kept whole; other tokens need minWordChars and a letter, stop words
// go, words are cut to stemChars.
struct TopicTerms {
	int stemChars = 6;
	int minWordChars = 3;
	std::set<QString> stopWords;

	[[nodiscard]] QStringList terms(const QString &text) const;
};

struct TopicVocabulary {
	struct Keyword {
		QString term;
		double weight = 0.;
	};
	struct Topic {
		int id = 0;
		QString label;
		int size = 0;
		std::vector<Keyword> keywords;
	};
	int version = 0;
	std::vector<Topic> topics;
	TopicTerms terms;

	[[nodiscard]] bool usable() const;
};
[[nodiscard]] std::optional<TopicVocabulary> ParseTopicVocabulary(
	const QByteArray &json);

struct ChannelText {
	QString title;
	QString about;
	QStringList posts;
};

struct InterestProfile {
	static constexpr auto kMaxTopics = 20;
	static constexpr auto kMinWeight = 0.05;
	static constexpr auto kMinChannelEvidence = 0.5;
	static constexpr auto kTitleWeight = 2.;
	static constexpr auto kMaxChannels = 40;
	static constexpr auto kPostsPerChannel = 20;
	static constexpr auto kRefreshMs = int64_t(24) * 60 * 60 * 1000;

	// Topic id → weight in (0, 1], the top one 1, two decimals; every
	// channel with enough evidence counts equally.
	[[nodiscard]] static std::map<int, double> Compute(
		const std::vector<ChannelText> &channels,
		const TopicVocabulary &vocabulary);
	// Stays on the device, only to notice a change.
	[[nodiscard]] static QString Fingerprint(std::vector<int64_t> channelIds);

	struct Last {
		QString fingerprint;
		int version = 0;
		int64_t at = 0;
	};
	[[nodiscard]] static bool Due(
		const std::optional<Last> &last,
		const QString &fingerprint,
		int version,
		int64_t nowMs);
	[[nodiscard]] static QByteArray SerializeLast(const Last &last);
	[[nodiscard]] static std::optional<Last> DeserializeLast(
		const QByteArray &data);
};

// Whether a comment is worth showing under its post: people answered it,
// reacted to it, a little for substance, the server's quality.rs weights.
struct CommentInterest {
	static constexpr auto kThreshold = 0.40;
	static constexpr auto kReactionsFull = 10;
	static constexpr auto kRepliesFull = 5;

	struct Signals {
		int repliesFromOthers = 0;
		int reactions = 0;
		int textChars = 0;
		int links = 0;
		int mentions = 0;
		bool fromChannel = false;
	};
	[[nodiscard]] static double Score(const Signals &signals);
	[[nodiscard]] static bool Interesting(
		const Signals &signals,
		bool folded);
};

// «Интересные» by the server: the scored comments best first, then the
// ones it has not seen in their own order.
template <typename T, typename IdOf>
[[nodiscard]] std::vector<T> OrderByServer(
		const std::vector<T> &items,
		IdOf &&idOf,
		const std::map<int32_t, CommentScore> &scores) {
	struct Entry {
		int offset = 0;
		std::optional<double> score;
	};
	auto entries = std::vector<Entry>();
	for (auto i = 0; i != int(items.size()); ++i) {
		const auto found = scores.find(idOf(items[i]));
		entries.push_back({
			i,
			(found != end(scores))
				? std::make_optional(found->second.score)
				: std::nullopt,
		});
	}
	std::stable_sort(entries.begin(), entries.end(), [](
			const Entry &a,
			const Entry &b) {
		if (a.score && b.score) {
			return *a.score > *b.score;
		}
		return a.score.has_value() && !b.score.has_value();
	});
	auto result = std::vector<T>();
	result.reserve(items.size());
	for (const auto &entry : entries) {
		result.push_back(items[entry.offset]);
	}
	return result;
}

[[nodiscard]] bool FoldedByServer(
	int32_t id,
	const std::map<int32_t, CommentScore> &scores);

// The server's posts mixed into the local feed one by one, a server post
// first; a post both have shows once, where it comes first.
template <typename T, typename KeysOf>
[[nodiscard]] std::vector<T> Interleave(
		const std::vector<T> &server,
		const std::vector<T> &local,
		KeysOf &&keysOf) {
	auto result = std::vector<T>();
	result.reserve(server.size() + local.size());
	auto seen = std::set<std::decay_t<decltype(*keysOf(server.front()).begin())>>();
	const auto add = [&](const T &item) {
		const auto keys = keysOf(item);
		for (const auto &key : keys) {
			if (seen.contains(key)) {
				return;
			}
		}
		for (const auto &key : keys) {
			seen.emplace(key);
		}
		result.push_back(item);
	};
	auto s = size_t(0);
	auto l = size_t(0);
	while (s < server.size() || l < local.size()) {
		if (s < server.size()) {
			add(server[s++]);
		}
		if (l < local.size()) {
			add(local[l++]);
		}
	}
	return result;
}

} // namespace Telenok::Feed
