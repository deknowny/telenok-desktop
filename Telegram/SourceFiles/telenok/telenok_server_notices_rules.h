/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>

#include <cstdint>
#include <map>
#include <optional>
#include <set>
#include <vector>

// The notices above the chats that our server publishes (garvis
// docs/telenok/chat-list-notices.md), as iOS's TelenokChatListNotices and
// Android's ChatListNotices. Pure rules, no network.
namespace Telenok {

struct ServerNotice {
	enum class Style {
		Info,
		Important,
		Critical,
	};

	struct Copy {
		QString title;
		QString text;

		friend inline bool operator==(
			const Copy &,
			const Copy &) = default;
	};

	// What the build and the person are, for the targeting.
	struct Target {
		QString language; // "ru", not "ru-RU".
		QString version;
		int64_t build = 0;
		QString seed; // Of this installation, never sent.
	};

	QString id;
	Copy ru;
	Copy en;
	QString buttonRu; // Both empty without a button.
	QString buttonEn;
	QString emoji; // Empty when the icon is a symbol.
	QString symbol;
	QString url; // tg://settings… or https://…, empty: not for this app.
	Style style = Style::Info;
	bool dismissible = false;
	bool dismissPerVersion = false;
	int64_t startsAt = 0;
	int64_t endsAt = 0;
	int64_t priority = 0;
	std::vector<QString> platforms;
	std::vector<QString> languages;
	std::optional<QString> minVersion;
	std::optional<QString> maxVersion;
	std::optional<int64_t> minBuild;
	std::optional<int64_t> maxBuild;
	int64_t audiencePercent = 0;

	[[nodiscard]] const Copy &copy(const QString &language) const;
	[[nodiscard]] const QString &button(const QString &language) const;

	// The id, or with `dismiss_scope: version` the id with its bounds, so
	// that the notice of the next release shows again.
	[[nodiscard]] QString dismissKey() const;
	[[nodiscard]] bool fits(const Target &target) const;

	friend inline bool operator==(
		const ServerNotice &,
		const ServerNotice &) = default;
};

class ServerNoticesPackage final {
public:
	static constexpr auto kMaxBytes = 32 * 1024;
	using Keys = std::map<QString, QByteArray>; // Raw Ed25519 public keys.

	struct Selection {
		std::optional<ServerNotice> notice;
		std::optional<int64_t> nextBoundary; // When it can change, unixtime.
	};

	[[nodiscard]] static const Keys &PinnedKeys();
	[[nodiscard]] static std::optional<ServerNoticesPackage> Verify(
		const QByteArray &signedJson,
		const Keys &keys = PinnedKeys());

	// The signed text itself: only for tests and the local fixture.
	[[nodiscard]] static std::optional<ServerNoticesPackage> Parse(
		const QByteArray &payload);

	[[nodiscard]] int64_t version() const {
		return _version;
	}
	[[nodiscard]] int pollSeconds() const {
		return _pollSeconds;
	}
	[[nodiscard]] int timeoutSeconds() const {
		return _timeoutSeconds;
	}

	// The fitting notice of the highest priority, then of the smallest id.
	[[nodiscard]] Selection select(
		int64_t now,
		const ServerNotice::Target &target,
		const std::set<QString> &dismissed) const;

private:
	int64_t _version = 0;
	int _pollSeconds = 60;
	int _timeoutSeconds = 15;
	std::vector<ServerNotice> _notices;

};

[[nodiscard]] QString NoticeLanguage(const QString &code);

} // namespace Telenok
