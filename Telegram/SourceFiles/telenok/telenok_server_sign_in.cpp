/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_server_sign_in.h"

#include "data/data_session.h"
#include "data/data_user.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_link.h"

#include <QtCore/QDateTime>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok {
namespace {

constexpr auto kTokenPref = "telenok_calls_token";

} // namespace

ServerSignIn::ServerSignIn(not_null<Main::Session*> session)
: _session(session)
, _api(&session->mtp()) {
}

ServerSignIn &ServerSignIn::For(not_null<Main::Session*> session) {
	static auto Map = base::flat_map<
		not_null<Main::Session*>,
		std::unique_ptr<ServerSignIn>>();
	const auto i = Map.find(session);
	if (i != end(Map)) {
		return *i->second;
	}
	session->lifetime().add([=] {
		Map.remove(session);
	});
	return *Map.emplace(
		session,
		std::make_unique<ServerSignIn>(session)).first->second;
}

void ServerSignIn::token(
		Fn<void(std::optional<Feed::Token>, bool fresh)> done) {
	const auto stored = _session->local().readPref<QByteArray>(kTokenPref);
	const auto current = stored.isEmpty()
		? std::nullopt
		: Feed::Token::FromSerialized(stored);
	if (current && current->usable(QDateTime::currentMSecsSinceEpoch())) {
		done(current, false);
		return;
	}
	_waiting.push_back(std::move(done));
	if (_waiting.size() == 1) {
		signIn();
	}
}

void ServerSignIn::forget() {
	_session->local().clearPref(kTokenPref);
}

void ServerSignIn::signIn() {
	requestInitData([=](std::optional<QString> initData) {
		const auto server = Feed::ServerUrl();
		if (!initData || !server) {
			finish(std::nullopt);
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
			finish(token);
		});
	});
}

void ServerSignIn::finish(std::optional<Feed::Token> token) {
	for (const auto &done : base::take(_waiting)) {
		done(token, true);
	}
}

void ServerSignIn::requestInitData(Fn<void(std::optional<QString>)> done) {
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

void ServerSignIn::post(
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

} // namespace Telenok
