/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_interests.h"

#include <QtCore/QCryptographicHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>

#include <algorithm>
#include <cmath>

namespace Telenok::Feed {
namespace {

[[nodiscard]] bool IsLetter(char32_t c) {
	return QChar::isLetter(c);
}

[[nodiscard]] bool IsTokenChar(char32_t c) {
	return QChar::isLetter(c) || QChar::isNumber(c) || c == '_' || c == '#';
}

[[nodiscard]] QString FromCodePoints(const std::u32string &points) {
	return QString::fromUcs4(points.data(), qsizetype(points.size()));
}

[[nodiscard]] std::optional<QJsonObject> ParseObject(const QByteArray &json) {
	auto error = QJsonParseError();
	const auto document = QJsonDocument::fromJson(json, &error);
	if (error.error != QJsonParseError::NoError || !document.isObject()) {
		return std::nullopt;
	}
	return document.object();
}

[[nodiscard]] double LogShare(int value, int full) {
	if (full <= 0) {
		return 0.;
	}
	const auto v = double(std::clamp(value, 0, full));
	return std::log(1. + v) / std::log(1. + double(full));
}

} // namespace

QStringList TopicTerms::terms(const QString &text) const {
	auto lower = std::u32string();
	for (const auto c : text.toLower().toStdU32String()) {
		lower.push_back((c == U'ё') ? U'е' : c);
	}
	auto result = QStringList();
	auto token = std::u32string();
	const auto flush = [&] {
		if (token.empty()) {
			return;
		}
		if (token.front() == '#') {
			auto tag = std::u32string();
			for (auto i = size_t(1); i != token.size(); ++i) {
				if (token[i] != '#') {
					tag.push_back(token[i]);
				}
			}
			if (tag.size() >= 2 && std::any_of(tag.begin(), tag.end(), IsLetter)) {
				result.push_back('#' + FromCodePoints(tag));
			}
			token.clear();
			return;
		}
		auto word = std::u32string();
		for (const auto c : token) {
			if (c != '#') {
				word.push_back(c);
			}
		}
		token.clear();
		while (!word.empty() && word.front() == '_') {
			word.erase(word.begin());
		}
		while (!word.empty() && word.back() == '_') {
			word.pop_back();
		}
		if (int(word.size()) < minWordChars
			|| !std::any_of(word.begin(), word.end(), IsLetter)
			|| stopWords.contains(FromCodePoints(word))) {
			return;
		}
		result.push_back(FromCodePoints(word.substr(0, size_t(stemChars))));
	};
	for (const auto c : lower) {
		if (IsTokenChar(c)) {
			token.push_back(c);
		} else {
			flush();
		}
	}
	flush();
	return result;
}

bool TopicVocabulary::usable() const {
	return version > 0 && !topics.empty();
}

std::optional<TopicVocabulary> ParseTopicVocabulary(const QByteArray &json) {
	const auto object = ParseObject(json);
	if (!object) {
		return std::nullopt;
	}
	auto result = TopicVocabulary{
		.version = object->value(u"version"_q).toInt(0),
	};
	for (const auto &value : object->value(u"topics"_q).toArray()) {
		const auto topic = value.toObject();
		if (!topic.value(u"id"_q).isDouble()) {
			return std::nullopt;
		}
		auto parsed = TopicVocabulary::Topic{
			.id = topic.value(u"id"_q).toInt(),
			.label = topic.value(u"label"_q).toString(),
			.size = topic.value(u"size"_q).toInt(0),
		};
		for (const auto &keyword : topic.value(u"keywords"_q).toArray()) {
			const auto data = keyword.toObject();
			parsed.keywords.push_back({
				.term = data.value(u"term"_q).toString(),
				.weight = data.value(u"weight"_q).toDouble(0.),
			});
		}
		result.topics.push_back(std::move(parsed));
	}
	const auto terms = object->value(u"terms"_q).toObject();
	result.terms.stemChars = terms.value(u"stem_chars"_q).toInt(6);
	result.terms.minWordChars = terms.value(u"min_word_chars"_q).toInt(3);
	for (const auto &word : terms.value(u"stop_words"_q).toArray()) {
		result.terms.stopWords.emplace(word.toString());
	}
	return result;
}

std::map<int, double> InterestProfile::Compute(
		const std::vector<ChannelText> &channels,
		const TopicVocabulary &vocabulary) {
	auto index = std::map<QString, std::vector<std::pair<int, double>>>();
	for (const auto &topic : vocabulary.topics) {
		for (const auto &keyword : topic.keywords) {
			if (keyword.weight > 0.) {
				index[keyword.term].emplace_back(topic.id, keyword.weight);
			}
		}
	}
	if (index.empty()) {
		return {};
	}
	auto sum = std::map<int, double>();
	auto counted = 0;
	for (const auto &channel : channels) {
		auto scores = std::map<int, double>();
		auto texts = std::vector<std::pair<QString, double>>{
			{ channel.title, kTitleWeight },
			{ channel.about, 1. },
		};
		for (const auto &post : channel.posts) {
			texts.emplace_back(post, 1.);
		}
		for (const auto &[text, weight] : texts) {
			const auto list = vocabulary.terms.terms(text);
			const auto unique = std::set<QString>(list.begin(), list.end());
			for (const auto &term : unique) {
				const auto i = index.find(term);
				if (i == end(index)) {
					continue;
				}
				for (const auto &[topic, w] : i->second) {
					scores[topic] += w * weight;
				}
			}
		}
		auto total = 0.;
		for (const auto &[topic, score] : scores) {
			total += score;
		}
		if (total < kMinChannelEvidence) {
			continue;
		}
		++counted;
		for (const auto &[topic, score] : scores) {
			sum[topic] += score / total;
		}
	}
	if (!counted) {
		return {};
	}
	auto top = std::vector<std::pair<int, double>>(sum.begin(), sum.end());
	std::sort(top.begin(), top.end(), [](const auto &a, const auto &b) {
		return (a.second != b.second) ? (a.second > b.second) : (a.first < b.first);
	});
	if (int(top.size()) > kMaxTopics) {
		top.resize(kMaxTopics);
	}
	if (top.empty() || top.front().second <= 0.) {
		return {};
	}
	const auto best = top.front().second;
	auto result = std::map<int, double>();
	for (const auto &[topic, score] : top) {
		const auto weight = std::round(score / best * 100.) / 100.;
		if (weight >= kMinWeight) {
			result[topic] = weight;
		}
	}
	return result;
}

QString InterestProfile::Fingerprint(std::vector<int64_t> channelIds) {
	std::sort(channelIds.begin(), channelIds.end());
	auto text = QByteArray();
	for (auto i = 0; i != int(channelIds.size()); ++i) {
		if (i) {
			text.append(',');
		}
		text.append(QByteArray::number(qint64(channelIds[i])));
	}
	return QString::fromLatin1(
		QCryptographicHash::hash(text, QCryptographicHash::Sha256).toHex());
}

bool InterestProfile::Due(
		const std::optional<Last> &last,
		const QString &fingerprint,
		int version,
		int64_t nowMs) {
	return !last
		|| last->fingerprint != fingerprint
		|| last->version != version
		|| (nowMs - last->at) >= kRefreshMs;
}

QByteArray InterestProfile::SerializeLast(const Last &last) {
	return QJsonDocument(QJsonObject{
		{ u"fingerprint"_q, last.fingerprint },
		{ u"version"_q, last.version },
		{ u"at"_q, qint64(last.at) },
	}).toJson(QJsonDocument::Compact);
}

auto InterestProfile::DeserializeLast(const QByteArray &data)
-> std::optional<Last> {
	const auto object = ParseObject(data);
	if (!object || !object->value(u"fingerprint"_q).isString()) {
		return std::nullopt;
	}
	return Last{
		.fingerprint = object->value(u"fingerprint"_q).toString(),
		.version = object->value(u"version"_q).toInt(),
		.at = object->value(u"at"_q).toInteger(),
	};
}

double CommentInterest::Score(const Signals &s) {
	auto score = 0.10;
	score += 0.55 * LogShare(s.repliesFromOthers, kRepliesFull);
	score += 0.25 * LogShare(s.reactions, kReactionsFull);
	score += 0.10 * (1. - std::exp(-double(std::max(0, s.textChars)) / 80.));
	score -= 0.05 * double(std::clamp(s.links, 0, 2));
	score -= 0.03 * double(std::clamp(s.mentions, 0, 3));
	if (s.fromChannel) {
		score += 0.2;
	}
	return std::max(0., score);
}

bool CommentInterest::Interesting(const Signals &signals, bool folded) {
	return !folded && signals.textChars > 0 && Score(signals) >= kThreshold;
}

bool FoldedByServer(
		int32_t id,
		const std::map<int32_t, CommentScore> &scores) {
	const auto i = scores.find(id);
	return (i != end(scores)) && i->second.folded;
}

} // namespace Telenok::Feed
