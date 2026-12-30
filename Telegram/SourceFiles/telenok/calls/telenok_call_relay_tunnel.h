/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/weak_ptr.h"
#include "telenok/calls/telenok_call_relay_rules.h"

#include <QtCore/QThread>

namespace Telenok::Calls {

// One call's way through the relay: a local UDP port for each of Telegram's
// call servers, whose datagrams go in one WebSocket over TLS to the relay
// and from it to the server. The call stays encrypted between the devices.
//
// Main thread; the sockets live in a thread of their own.
class RelayTunnel final : public base::has_weak_ptr {
public:
	struct Local {
		std::string host;
		uint16 port = 0;
	};
	using GrantCallback = Fn<void(std::optional<RelayGrant>)>;

	// Without a grant the local ports open at once and keep what the engine
	// sends until connect().
	RelayTunnel(
		const std::vector<RelayServer> &servers,
		std::optional<RelayGrant> grant,
		Fn<void(GrantCallback)> requestGrant);
	~RelayTunnel();

	// The token that was not there at the start; nullopt: it will not come.
	void connect(std::optional<RelayGrant> grant);

	// Empty when the local ports did not open.
	[[nodiscard]] const std::map<RelayServer, Local> &locals() const {
		return _locals;
	}

private:
	class Worker;

	const Fn<void(GrantCallback)> _requestGrant;
	std::map<RelayServer, Local> _locals;
	QThread _thread;
	Worker *_worker = nullptr;

};

} // namespace Telenok::Calls
