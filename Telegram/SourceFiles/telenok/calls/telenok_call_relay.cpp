/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_relay.h"

#include "base/call_delayed.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/telenok_server_sign_in.h"

#include <tgcalls/Instance.h>

#include <QtCore/QDateTime>

namespace Telenok::Calls {
namespace {

constexpr auto kModePref = "telenok_calls_relay_mode";
constexpr auto kGrantLifetime = crl::time(300'000);
constexpr auto kGrantTimeout = crl::time(15'000);

[[nodiscard]] int64_t WallNow() {
	return QDateTime::currentMSecsSinceEpoch();
}

[[nodiscard]] bool IsReflector(const tgcalls::RtcServer &server) {
	return (server.login == "reflector");
}

// A reflector's stand-in has to name the reflector's own port to the other
// side: tgcalls with .github/patches/tgcalls-public-port.patch.
template <typename Server>
constexpr auto kReflectorsRelayed = requires(Server server) {
	server.publicPort;
};

template <typename Server>
void SetPublicPort(Server &server, uint16_t port) {
	if constexpr (kReflectorsRelayed<Server>) {
		server.publicPort = port;
	}
}

[[nodiscard]] std::optional<RelayServer> Relayable(
		const tgcalls::RtcServer &server) {
	if (!server.isTurn
		|| server.isTcp
		|| server.login.empty()
		|| (IsReflector(server) && !kReflectorsRelayed<tgcalls::RtcServer>)) {
		return std::nullopt;
	}
	return RelayServer::From(server.host, server.port);
}

class Grants final : public base::has_weak_ptr {
public:
	explicit Grants(not_null<Main::Session*> session);

	[[nodiscard]] static Grants &For(not_null<Main::Session*> session);

	void warm();
	void request(RelayTunnel::GrantCallback done);
	void keep(RelayGrant grant);

private:
	struct Waiter {
		int id = 0;
		RelayTunnel::GrantCallback done;
	};

	[[nodiscard]] bool fresh() const;
	void ask();
	void askWith(const QString &token, bool mayRenew);
	void finish(std::optional<RelayGrant> grant, const QString &reason);

	const not_null<Main::Session*> _session;
	std::optional<RelayGrant> _grant;
	crl::time _grantAt = 0;
	std::vector<Waiter> _waiters;
	int _lastWaiter = 0;
	bool _asking = false;

};

Grants::Grants(not_null<Main::Session*> session)
: _session(session) {
}

Grants &Grants::For(not_null<Main::Session*> session) {
	static auto Map = base::flat_map<
		not_null<Main::Session*>,
		std::unique_ptr<Grants>>();
	const auto i = Map.find(session);
	if (i != end(Map)) {
		return *i->second;
	}
	session->lifetime().add([=] {
		Map.remove(session);
	});
	return *Map.emplace(
		session,
		std::make_unique<Grants>(session)).first->second;
}

bool Grants::fresh() const {
	return _grant
		&& (crl::now() - _grantAt < kGrantLifetime)
		&& _grant->opens(WallNow());
}

void Grants::warm() {
	if (!fresh()) {
		ask();
	}
}

void Grants::request(RelayTunnel::GrantCallback done) {
	if (fresh()) {
		// One token for one call.
		done(base::take(_grant));
		return;
	}
	const auto id = ++_lastWaiter;
	_waiters.push_back({ id, std::move(done) });
	base::call_delayed(kGrantTimeout, this, [=] {
		const auto i = ranges::find(_waiters, id, &Waiter::id);
		if (i != end(_waiters)) {
			LOG(("Telenok Call: no relay token in time."));
			const auto callback = std::move(i->done);
			_waiters.erase(i);
			callback(std::nullopt);
		}
	});
	ask();
}

void Grants::keep(RelayGrant grant) {
	_grant = std::move(grant);
	_grantAt = crl::now();
}

void Grants::ask() {
	if (_asking) {
		return;
	}
	_asking = true;
	ServerSignIn::For(_session).token(crl::guard(this, [=](
			std::optional<Feed::Token> token,
			bool fresh) {
		if (token) {
			askWith(token->token, !fresh);
		} else {
			finish(std::nullopt, u"sign-in failed"_q);
		}
	}));
}

void Grants::askWith(const QString &token, bool mayRenew) {
	const auto server = Feed::ServerUrl();
	if (!server) {
		finish(std::nullopt, u"no server"_q);
		return;
	}
	ServerSignIn::For(_session).post({
		.url = server->resolved(QUrl(u"v1/calls/relay"_q)),
		.method = "POST",
		.body = "{}",
		.token = token,
	}, crl::guard(this, [=](int status, QByteArray body) {
		if (status == 401 && mayRenew) {
			ServerSignIn::For(_session).forget();
			_asking = false;
			ask();
			return;
		}
		finish(
			(status == 200) ? RelayGrant::Parse(body) : std::nullopt,
			u"HTTP %1"_q.arg(status));
	}));
}

void Grants::finish(
		std::optional<RelayGrant> grant,
		const QString &reason) {
	_asking = false;
	if (!grant) {
		LOG(("Telenok Call: no relay token, %1.").arg(reason));
		for (const auto &waiter : base::take(_waiters)) {
			waiter.done(std::nullopt);
		}
		return;
	} else if (_waiters.empty()) {
		keep(std::move(*grant));
		return;
	}
	const auto waiter = std::move(_waiters.front());
	_waiters.erase(begin(_waiters));
	if (!_waiters.empty()) {
		ask();
	}
	waiter.done(std::move(grant));
}

} // namespace

RelayMode CurrentRelayMode() {
	return RelayModeFromKey(
		Core::App().settings().readPref<QByteArray>(kModePref));
}

void SetRelayMode(RelayMode mode) {
	Core::App().settings().writePref<QByteArray>(
		kModePref,
		RelayModeKey(mode));
}

bool RelayAllowed() {
	const auto &proxy = Core::App().settings().proxy();
	return (CurrentRelayMode() != RelayMode::Never)
		&& !(proxy.useProxyForCalls()
			&& proxy.isEnabled()
			&& proxy.selected().supportsCalls());
}

void WarmRelayGrant(not_null<Main::Session*> session) {
	if (RelayAllowed()) {
		Grants::For(session).warm();
	}
}

void CheckRelayGrant(
		not_null<Main::Session*> session,
		Fn<void(bool has)> done) {
	const auto grants = &Grants::For(session);
	grants->request(crl::guard(grants, [=](std::optional<RelayGrant> grant) {
		const auto has = grant.has_value();
		if (has) {
			grants->keep(std::move(*grant));
		}
		done(has);
	}));
}

void RequestRelayGrant(
		not_null<Main::Session*> session,
		RelayTunnel::GrantCallback done) {
	Grants::For(session).request(std::move(done));
}

void PrepareRelay(
		not_null<Main::Session*> session,
		const std::vector<tgcalls::RtcServer> &servers,
		Fn<void(RelayPlan)> done) {
	const auto finish = [=](
			std::unique_ptr<RelayTunnel> tunnel,
			const QString &reason,
			bool later) {
		const auto mode = RelayAllowed()
			? CurrentRelayMode()
			: RelayMode::Never;
		const auto chosen = ChooseRelayOutcome(mode, tunnel != nullptr);
		const auto outcome = (later && chosen == RelayOutcome::Relay)
			? RelayOutcome::RelayLater
			: chosen;
		LOG(("Telenok Call: mode %1, path %2, %3.").arg(
			QString::fromLatin1(RelayModeKey(mode)),
			((outcome == RelayOutcome::Relay)
				? u"relay"_q
				: (outcome == RelayOutcome::RelayLater)
				? u"direct, relay later"_q
				: (outcome == RelayOutcome::Blocked)
				? u"blocked"_q
				: u"direct"_q),
			reason));
		done({ outcome, std::move(tunnel) });
	};
	if (!RelayAllowed()) {
		finish(nullptr, u"relay is not used"_q, false);
		return;
	}
	if (!kReflectorsRelayed<tgcalls::RtcServer>
		&& ranges::any_of(servers, [](const tgcalls::RtcServer &server) {
			return IsReflector(server);
		})) {
		LOG(("Telenok Call: built without tgcalls-public-port.patch, "
			"reflectors are not relayed."));
	}
	auto list = std::vector<RelayServer>();
	for (const auto &server : servers) {
		const auto value = Relayable(server);
		if (value && !ranges::contains(list, *value)) {
			list.push_back(*value);
		}
	}
	if (list.empty()) {
		finish(nullptr, u"no servers to relay"_q, false);
		return;
	}
	const auto weak = base::make_weak(session);
	const auto create = [=](std::optional<RelayGrant> grant) {
		auto tunnel = std::make_unique<RelayTunnel>(
			list,
			std::move(grant),
			[=](RelayTunnel::GrantCallback callback) {
				if (const auto strong = weak.get()) {
					RequestRelayGrant(strong, std::move(callback));
				} else {
					callback(std::nullopt);
				}
			});
		return tunnel->locals().empty() ? nullptr : std::move(tunnel);
	};
	const auto start = [=](
			std::unique_ptr<RelayTunnel> tunnel,
			bool later) {
		const auto reason = tunnel
			? u"%1 servers"_q.arg(list.size())
			: u"local ports did not open"_q;
		finish(std::move(tunnel), reason, later);
	};

	struct Late {
		bool started = false;
		base::weak_ptr<RelayTunnel> tunnel;
	};
	const auto late = std::make_shared<Late>();
	RequestRelayGrant(session, [=](std::optional<RelayGrant> grant) {
		if (!late->started) {
			late->started = true;
			if (grant) {
				start(create(std::move(grant)), false);
			} else {
				finish(nullptr, u"no token"_q, false);
			}
		} else if (const auto tunnel = late->tunnel.get()) {
			LOG(("Telenok Call: %1 after the start.").arg(
				grant ? u"the token came"_q : u"no token"_q));
			tunnel->connect(std::move(grant));
		} else if (const auto strong = weak.get(); strong && grant) {
			// The call is over already, the next one takes it.
			Grants::For(strong).keep(std::move(*grant));
		}
	});
	const auto wait = StartWithoutGrantAfter(CurrentRelayMode());
	if (late->started || !wait) {
		return;
	}
	base::call_delayed(crl::time(*wait), session, [=] {
		if (late->started) {
			return;
		}
		late->started = true;
		auto tunnel = create(std::nullopt);
		if (tunnel) {
			late->tunnel = base::make_weak(tunnel.get());
		}
		start(std::move(tunnel), true);
	});
}

std::vector<tgcalls::RtcServer> RelayedServers(
		const std::vector<tgcalls::RtcServer> &servers,
		const RelayTunnel &tunnel) {
	auto result = std::vector<tgcalls::RtcServer>();
	for (const auto &server : servers) {
		const auto value = Relayable(server);
		const auto i = value
			? tunnel.locals().find(*value)
			: end(tunnel.locals());
		if (i == end(tunnel.locals())) {
			continue;
		}
		auto local = server;
		local.host = i->second.host;
		local.port = i->second.port;
		if (IsReflector(server)) {
			SetPublicPort(local, server.port);
		}
		result.push_back(std::move(local));
	}
	return result;
}

} // namespace Telenok::Calls
