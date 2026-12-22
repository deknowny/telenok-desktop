/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QString>
#include <QtCore/QUrl>

class ChannelData;

namespace Main {
class Session;
} // namespace Main

// With an account the feed is the person's own channels read from Telegram
// (OD-340): nothing about the reader goes to our server — no sign-in, no
// profile, no signals, no impressions. Only the guest's screen asks the
// server for posts, without a token.
namespace Telenok::Feed {

// The feed server's address: not set or a legacy default — production;
// set to an empty string — no server.
[[nodiscard]] std::optional<QUrl> ServerUrl();
[[nodiscard]] QString ServerAddress();
void SetServerAddress(const QString &address);

// Broadcast channels the person is in, the most recently active first.
[[nodiscard]] std::vector<not_null<ChannelData*>> FollowedChannels(
	not_null<Main::Session*> session,
	int limit);

// Drops what earlier builds kept for the server in the account's storage.
void ForgetServerData(not_null<Main::Session*> session);

} // namespace Telenok::Feed
