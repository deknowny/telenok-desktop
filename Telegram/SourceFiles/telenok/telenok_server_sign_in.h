/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/weak_ptr.h"
#include "mtproto/sender.h"
#include "telenok/feed/telenok_feed_api.h"

#include <QtNetwork/QNetworkAccessManager>

namespace Main {
class Session;
} // namespace Main

namespace Telenok {

// The account's token of Telenok's server, for its calls only (the relay and
// the invitation's rules): the feed never signs in (OD-340).
class ServerSignIn final : public base::has_weak_ptr {
public:
	explicit ServerSignIn(not_null<Main::Session*> session);

	[[nodiscard]] static ServerSignIn &For(
		not_null<Main::Session*> session);

	// The kept token at once, else `fresh` one after signing in, else none.
	void token(Fn<void(std::optional<Feed::Token>, bool fresh)> done);
	void forget(); // The server refused it.

	// Status 0: no answer.
	void post(
		const Feed::HttpRequest &request,
		Fn<void(int status, QByteArray body)> done);

private:
	void signIn();
	void requestInitData(Fn<void(std::optional<QString>)> done);
	void finish(std::optional<Feed::Token> token);

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	QNetworkAccessManager _network;
	std::vector<Fn<void(std::optional<Feed::Token>, bool)>> _waiting;

};

} // namespace Telenok
