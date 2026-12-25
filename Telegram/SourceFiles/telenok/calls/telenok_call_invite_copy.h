/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonValue>
#include <QtCore/QString>

#include <cstdint>
#include <map>
#include <optional>
#include <vector>

// The texts of the sheet after a call the other side's app could not take
// (garvis docs/telenok/call-invite-copy.md, `drawer`), as iOS's
// TelenokCallInviteCopy and Android's CallInviteCopy. Pure rules, no network.
namespace Telenok::Calls {

// Not blank, at most `limit` UTF-16 units, no control or format characters.
[[nodiscard]] bool InvitePlain(const QString &text, int limit);
// A whole number, zero or more.
[[nodiscard]] std::optional<int64_t> InviteInteger(const QJsonValue &value);

struct InviteCopy {
	QString title;
	QString description;
	std::vector<QString> facts;
	QString primaryButton;
	QString secondaryButton;

	[[nodiscard]] bool valid() const;
	[[nodiscard]] QString body() const; // The description and the facts.
	[[nodiscard]] static InviteCopy Bundled(bool russian);
};

// How often the chat gets the line of telenok_chat_invite_line.h.
struct ChatLineRules {
	int everyMessages = 50; // Zero turns it off.
	int minSeconds = 24 * 3600;

	// `previous`: when the last line was added, zero for never.
	[[nodiscard]] bool due(int64_t now, int64_t previous, int after) const;

	friend inline bool operator==(
		const ChatLineRules &,
		const ChatLineRules &) = default;
};

// `GET /v1/call-invite-copy/drawer`. Anything unknown or out of the limits
// makes the whole answer invalid.
class InviteCopies final {
public:
	static constexpr auto kMaxBytes = 64 * 1024;

	[[nodiscard]] static std::optional<InviteCopies> Parse(
		const QByteArray &json);

	[[nodiscard]] int64_t version() const {
		return _version;
	}

	// The account's variant in its language: the same choice on all platforms.
	[[nodiscard]] std::optional<InviteCopy> copy(
		uint64_t accountId,
		const QString &language) const;
	[[nodiscard]] ChatLineRules chatLine(uint64_t accountId) const;

private:
	struct Variant {
		QString id;
		int weight = 0;
		ChatLineRules line;
		std::map<QString, InviteCopy> languages;
	};
	[[nodiscard]] const Variant *variant(uint64_t accountId) const;

	int64_t _version = 0;
	std::vector<Variant> _variants;

};

// The built-in texts and the invitation: as on iOS, Russian for the Russian,
// Ukrainian, Belarusian and Kazakh interfaces, English for the others.
[[nodiscard]] bool InviteInRussian(const QString &language);
[[nodiscard]] QString InviteFailed(bool russian);
[[nodiscard]] QString ChatLineText(bool russian, const QString &name);
[[nodiscard]] QString ChatLineButton(bool russian);

// @telenokapp's inline query of the invitation; `start` of an experiment's
// assignment goes into the link.
[[nodiscard]] QString InviteQuery(
	bool russian,
	const QString &start = QString());

// Whether the other side's app could not take the call: `error` is the one of
// phone.requestCall or of the engine.
[[nodiscard]] bool InviteFitsError(const QString &error);

} // namespace Telenok::Calls
