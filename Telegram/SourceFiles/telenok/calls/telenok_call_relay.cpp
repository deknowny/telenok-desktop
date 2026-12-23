/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_relay.h"

#include "base/call_delayed.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "main/main_session.h"
#include "mtproto/sender.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_link.h"

#include <tgcalls/Instance.h>

#include <QtCore/QDateTime>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Calls {
namespace {

constexpr auto kModePref = "telenok_calls_relay_mode";
constexpr auto kTokenPref = "telenok_calls_token";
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
	[[nodiscard]] std::optional<Feed::Token> token() const;
	void ask();
	void askWith(const QString &token, bool mayRenew);
	void signIn(Fn<void(std::optional<Feed::Token>)> done);
	void requestInitData(Fn<void(std::optional<QString>)> done);
	void post(
		const Feed::HttpRequest &request,
		Fn<void(int status, QByteArray body)> done);
	void finish(std::optional<RelayGrant> grant, const QString &reason);

	const not_null<Main::Session*> _session;
	MTP::Sender _api;
	QNetworkAccessManager _network;
	std::optional<RelayGrant> _grant;
	crl::time _grantAt = 0;
	std::vector<Waiter> _waiters;
	int _lastWaiter = 0;
	bool _asking = false;

};

Grants::Grants(not_null<Main::Session*> session)
: _session(session)
, _api(&session->mtp()) {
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

std::optional<Feed::Token> Grants::token() const {
	const auto stored = _session->local().readPref<QByteArray>(kTokenPref);
	return stored.isEmpty()
		? std::nullopt
		: Feed::Token::FromSerialized(stored);
}

void Grants::ask() {
	if (_asking) {
		return;
	}
	_asking = true;
	const auto current = token();
	if (current && current->usable(WallNow())) {
		askWith(current->token, true);
		return;
	}
	signIn([=](std::optional<Feed::Token> token) {
		if (token) {
			askWith(token->token, false);
		} else {
			finish(std::nullopt, u"sign-in failed"_q);
		}
	});
}

void Grants::askWith(const QString &token, bool mayRenew) {
	const auto server = Feed::ServerUrl();
	if (!server) {
		finish(std::nullopt, u"no server"_q);
		return;
	}
	post({
		.url = server->resolved(QUrl(u"v1/calls/relay"_q)),
		.method = "POST",
		.body = "{}",
		.token = token,
	}, [=](int status, QByteArray body) {
		if (status == 401 && mayRenew) {
			_session->local().clearPref(kTokenPref);
			_asking = false;
			ask();
			return;
		}
		finish(
			(status == 200) ? RelayGrant::Parse(body) : std::nullopt,
			u"HTTP %1"_q.arg(status));
	});
}

void Grants::signIn(Fn<void(std::optional<Feed::Token>)> done) {
	requestInitData([=](std::optional<QString> initData) {
		const auto server = Feed::ServerUrl();
		if (!initData || !server) {
			done(std::nullopt);
			return;
		}
		const auto request = Feed::AuthRequest(*server, *initData);
		post(request, [=](int status, QByteArray body) {
			const auto token = (status == 200)
				? Feed::ParseAuthResponse(body)
				: std::nullopt;
			if (token) {
				_session->local().writePref<QByteArray>(
					kTokenPref,
					token->serialize());
			}
			done(token);
		});
	});
}

void Grants::requestInitData(Fn<void(std::optional<QString>)> done) {
	const auto server = Feed::ServerUrl();
	if (!server) {
		done(std::nullopt);
		return;
	}
	const auto url = server->toString();
	const auto fail = [=] {
		done(std::nullopt);
	};
	_api.request(MTPcontacts_ResolveUsername(
		MTP_flags(0),
		MTP_string(Feed::DefaultBotUsername()),
		MTP_string()
	)).done([=](const MTPcontacts_ResolvedPeer &result) {
		const auto &data = result.data();
		_session->data().processUsers(data.vusers());
		_session->data().processChats(data.vchats());
		const auto peer = _session->data().peerLoaded(
			peerFromMTP(data.vpeer()));
		const auto bot = peer ? peer->asUser() : nullptr;
		if (!bot || !bot->isBot()) {
			fail();
			return;
		}
		const auto simple = [=] {
			using Flag = MTPmessages_RequestSimpleWebView::Flag;
			_api.request(MTPmessages_RequestSimpleWebView(
				MTP_flags(Flag::f_url),
				bot->inputUser(),
				MTP_string(url),
				MTP_string(),
				MTPDataJSON(),
				MTP_string("tdesktop")
			)).done([=](const MTPWebViewResult &result) {
				done(Feed::InitDataFromWebViewUrl(
					qs(result.data().vurl())));
			}).fail(fail).send();
		};
		using Flag = MTPmessages_RequestWebView::Flag;
		_api.request(MTPmessages_RequestWebView(
			MTP_flags(Flag::f_from_bot_menu | Flag::f_url),
			bot->input(),
			bot->inputUser(),
			MTP_string(url),
			MTP_string(),
			MTPDataJSON(),
			MTP_string("tdesktop"),
			MTPInputReplyTo(),
			MTPInputPeer()
		)).done([=](const MTPWebViewResult &result) {
			auto initData = Feed::InitDataFromWebViewUrl(
				qs(result.data().vurl()));
			if (initData) {
				done(std::move(initData));
			} else {
				simple();
			}
		}).fail(simple).send();
	}).fail(fail).send();
}

void Grants::post(
		const Feed::HttpRequest &request,
		Fn<void(int status, QByteArray body)> done) {
	auto network = QNetworkRequest(request.url);
	network.setTransferTimeout(Feed::kRequestTimeoutMs);
	network.setRawHeader("Accept", "application/json");
	network.setHeader(
		QNetworkRequest::ContentTypeHeader,
		u"application/json"_q);
	if (!request.token.isEmpty()) {
		network.setRawHeader(
			"Authorization",
			"Bearer " + request.token.toUtf8());
	}
	const auto reply = _network.post(network, request.body);
	QObject::connect(
		reply,
		&QNetworkReply::finished,
		&_network,
		crl::guard(this, [=] {
			reply->deleteLater();
			const auto status = reply->attribute(
				QNetworkRequest::HttpStatusCodeAttribute).toInt();
			done(status, reply->readAll());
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
			const QString &reason) {
		const auto mode = RelayAllowed()
			? CurrentRelayMode()
			: RelayMode::Never;
		const auto outcome = ChooseRelayOutcome(mode, tunnel != nullptr);
		LOG(("Telenok Call: mode %1, path %2, %3.").arg(
			QString::fromLatin1(RelayModeKey(mode)),
			((outcome == RelayOutcome::Relay)
				? u"relay"_q
				: (outcome == RelayOutcome::Blocked)
				? u"blocked"_q
				: u"direct"_q),
			reason));
		done({ outcome, std::move(tunnel) });
	};
	if (!RelayAllowed()) {
		finish(nullptr, u"relay is not used"_q);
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
		finish(nullptr, u"no servers to relay"_q);
		return;
	}
	RequestRelayGrant(session, [=](std::optional<RelayGrant> grant) {
		if (!grant) {
			finish(nullptr, u"no token"_q);
			return;
		}
		const auto weak = base::make_weak(session);
		auto tunnel = std::make_unique<RelayTunnel>(
			list,
			std::move(*grant),
			[=](RelayTunnel::GrantCallback callback) {
				if (const auto strong = weak.get()) {
					RequestRelayGrant(strong, std::move(callback));
				} else {
					callback(std::nullopt);
				}
			});
		if (tunnel->locals().empty()) {
			finish(nullptr, u"local ports did not open"_q);
		} else {
			finish(
				std::move(tunnel),
				u"%1 servers"_q.arg(list.size()));
		}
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
