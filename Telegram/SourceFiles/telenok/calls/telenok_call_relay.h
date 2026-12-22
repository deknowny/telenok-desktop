/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/calls/telenok_call_relay_tunnel.h"

namespace Main {
class Session;
} // namespace Main

namespace tgcalls {
struct RtcServer;
} // namespace tgcalls

// «Calls through relay» (garvis telenok/docs/calls-relay.md, as on iOS and
// Android): the call's media goes to Telegram's call servers through
// Telenok's relay, where the direct way is cut.
namespace Telenok::Calls {

[[nodiscard]] RelayMode CurrentRelayMode();
void SetRelayMode(RelayMode mode);

// The user's own proxy for calls is used alone (OD-282).
[[nodiscard]] bool RelayAllowed();

// The relay's token. Our server gives it to a signed-in account, so asking
// for it signs in with the account's Telegram identity, only for calls.
void WarmRelayGrant(not_null<Main::Session*> session);

// Whether there is a token; the call that follows takes it.
void CheckRelayGrant(
	not_null<Main::Session*> session,
	Fn<void(bool has)> done);

// Calls `done` later or at once, always; nullopt: there is no token.
void RequestRelayGrant(
	not_null<Main::Session*> session,
	RelayTunnel::GrantCallback done);

struct RelayPlan {
	RelayOutcome outcome = RelayOutcome::Direct;
	std::unique_ptr<RelayTunnel> tunnel;
};
void PrepareRelay(
	not_null<Main::Session*> session,
	const std::vector<tgcalls::RtcServer> &servers,
	Fn<void(RelayPlan)> done);

// The servers' local stand-ins, nothing that goes past the relay.
[[nodiscard]] std::vector<tgcalls::RtcServer> RelayedServers(
	const std::vector<tgcalls::RtcServer> &servers,
	const RelayTunnel &tunnel);

} // namespace Telenok::Calls
