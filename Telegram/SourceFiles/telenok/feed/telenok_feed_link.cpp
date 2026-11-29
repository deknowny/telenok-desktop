/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_link.h"

#include "base/call_delayed.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_channel.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "dialogs/dialogs_indexed_list.h"
#include "dialogs/dialogs_main_list.h"
#include "dialogs/dialogs_row.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/view/history_view_element.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_config.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kInlineQueryTimeout = crl::time(15000);
constexpr auto kInlineMaxPages = 24;
constexpr auto kAlbumLookahead = 9;
constexpr auto kKnownPostsLimit = 3000;
constexpr auto kCommentScoresTtl = crl::time(60000);
constexpr auto kConfigInterval = int64_t(6) * 60 * 60 * 1000;
constexpr auto kConfigRetry = int64_t(30) * 60 * 1000;

constexpr auto kServerPref = "telenok_feed_server";
constexpr auto kBotPref = "telenok_feed_bot";
constexpr auto kInstallPref = "telenok_feed_install";
constexpr auto kConfigPref = "telenok_connectivity_config";
constexpr auto kConfigNextAskPref = "telenok_feed_config_next_ask";
constexpr auto kTokenPref = "telenok_feed_token";
constexpr auto kOutboxPref = "telenok_feed_outbox";
constexpr auto kKnownPref = "telenok_feed_posts";
constexpr auto kVisualityPref = "telenok_feed_visuality";
constexpr auto kInterestsPref = "telenok_feed_interests";
constexpr auto kSeenTopPref = "telenok_feed_seen_top";

[[nodiscard]] int64_t WallNow() {
	return QDateTime::currentMSecsSinceEpoch();
}

// The network is the computer's, not an account's: one route for all.
class Fallback final {
public:
	[[nodiscard]] static Fallback &Instance() {
		static auto result = Fallback();
		return result;
	}

	[[nodiscard]] Inline::Route::Path path() {
		return _route.path(crl::now());
	}
	[[nodiscard]] bool httpsDown() const {
		return _route.httpsDown();
	}
	[[nodiscard]] bool inlineAvailable() const {
		return _route.inlineAvailable(crl::now());
	}
	[[nodiscard]] crl::time inlineDelay() const {
		return std::max(crl::time(0), _route.inlineNotBefore() - crl::now());
	}
	void httpsFinished(bool unreachable) {
		const auto wasDown = _route.httpsDown();
		if (unreachable) {
			_route.httpsUnreachable(crl::now());
		} else {
			_route.httpsAnswered();
		}
		if (unreachable && !wasDown) {
			LOG(("Telenok Feed: HTTPS does not answer, inline queries."));
		} else if (!unreachable && wasDown) {
			LOG(("Telenok Feed: HTTPS answers again."));
		}
	}
	void inlineFinished(bool answered) {
		if (answered) {
			_route.inlineAnswered();
		} else {
			_route.inlineSilent(crl::now());
		}
	}
	[[nodiscard]] bool startConfigAsk() {
		const auto next = Core::App().settings().readPref<quint64>(
			kConfigNextAskPref,
			0);
		if (!_route.httpsDown() || _askingConfig || WallNow() < int64_t(next)) {
			return false;
		}
		_askingConfig = true;
		return true;
	}
	void finishConfigAsk(bool good) {
		_askingConfig = false;
		Core::App().settings().writePref<quint64>(
			kConfigNextAskPref,
			quint64(WallNow() + (good ? kConfigInterval : kConfigRetry)));
	}

private:
	Inline::Route _route;
	bool _askingConfig = false;

};

[[nodiscard]] std::map<not_null<Main::Session*>, std::unique_ptr<Link>> &Links() {
	static auto result = std::map<
		not_null<Main::Session*>,
		std::unique_ptr<Link>>();
	return result;
}

[[nodiscard]] QString KnownKey(FullMsgId id) {
	return QString::number(id.peer.value) + ':' + QString::number(id.msg.bare);
}

[[nodiscard]] std::optional<FullMsgId> KnownId(const QString &key) {
	const auto parts = key.split(':');
	if (parts.size() != 2) {
		return std::nullopt;
	}
	return FullMsgId(
		PeerId(PeerIdHelper(parts[0].toULongLong())),
		MsgId(parts[1].toLongLong()));
}

[[nodiscard]] std::vector<QString> InlineTexts(
		const MTPmessages_BotResults &result) {
	auto texts = std::vector<QString>();
	for (const auto &item : result.data().vresults().v) {
		const auto &message = item.match([](const auto &data) {
			return data.vsend_message();
		});
		message.match([&](const MTPDbotInlineMessageText &data) {
			texts.push_back(qs(data.vmessage()));
		}, [](const auto &) {
		});
	}
	return texts;
}

} // namespace

std::vector<not_null<ChannelData*>> FollowedChannels(
		not_null<Main::Session*> session,
		int limit) {
	auto result = std::vector<not_null<ChannelData*>>();
	for (const auto &row : session->data().chatsList()->indexed()->all()) {
		const auto history = row->history();
		const auto channel = history ? history->peer->asBroadcast() : nullptr;
		if (channel && channel->amIn()) {
			result.push_back(channel);
			if (int(result.size()) >= limit) {
				break;
			}
		}
	}
	return result;
}

namespace {

[[nodiscard]] ChannelText TextOf(not_null<ChannelData*> channel) {
	auto result = ChannelText{
		.title = channel->name(),
		.about = channel->about(),
	};
	const auto history = channel->owner().history(channel);
	for (auto i = history->blocks.rbegin(); i != history->blocks.rend(); ++i) {
		const auto &messages = (*i)->messages;
		for (auto j = messages.rbegin(); j != messages.rend(); ++j) {
			const auto text = (*j)->data()->originalText().text;
			if (!text.isEmpty()) {
				result.posts.push_back(text);
			}
			if (result.posts.size() >= InterestProfile::kPostsPerChannel) {
				return result;
			}
		}
	}
	if (result.posts.isEmpty()) {
		if (const auto last = history->lastMessage()) {
			result.posts.push_back(last->originalText().text);
		}
	}
	return result;
}

} // namespace

std::optional<QUrl> ServerUrl() {
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kServerPref,
		"-"_q);
	const auto value = QString::fromUtf8(stored).trimmed();
	if (stored == "-" || LegacyServers().contains(value)) {
		return DefaultServer();
	}
	const auto url = QUrl(value);
	if (value.isEmpty()
		|| !url.isValid()
		|| (url.scheme() != u"http"_q && url.scheme() != u"https"_q)
		|| url.host().isEmpty()) {
		return std::nullopt;
	}
	return url;
}

QString ServerAddress() {
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kServerPref,
		"-"_q);
	const auto value = QString::fromUtf8(stored).trimmed();
	return (stored == "-" || LegacyServers().contains(value))
		? DefaultServer().toString()
		: value;
}

void SetServerAddress(const QString &address) {
	const auto value = address.trimmed();
	if (value == DefaultServer().toString() || LegacyServers().contains(value)) {
		Core::App().settings().clearPref(kServerPref);
	} else {
		Core::App().settings().writePref<QByteArray>(
			kServerPref,
			value.toUtf8());
	}
}

QString BotUsername() {
	const auto value = QString::fromUtf8(
		Core::App().settings().readPref<QByteArray>(kBotPref)).trimmed();
	return value.isEmpty() ? DefaultBotUsername() : value;
}

QString InstallId() {
	auto &settings = Core::App().settings();
	const auto stored = QString::fromUtf8(
		settings.readPref<QByteArray>(kInstallPref));
	if (IsValidInstall(stored)) {
		return stored;
	}
	const auto result = NewInstallId();
	settings.writePref<QByteArray>(kInstallPref, result.toUtf8());
	return result;
}

Link::Link(not_null<Main::Session*> session)
: _session(session)
, _api(&session->mtp())
, _network(std::make_unique<QNetworkAccessManager>())
, _outbox(Outbox::Deserialize(
	session->local().readPref<QByteArray>(kOutboxPref)))
, _flushTimer([=] { flush(); })
, _saveKnownTimer([=] { saveKnownPosts(); }) {
}

Link::~Link() {
	_network = nullptr;
}

not_null<Link*> Link::For(not_null<Main::Session*> session) {
	auto &links = Links();
	const auto i = links.find(session);
	if (i != end(links)) {
		return i->second.get();
	}
	const auto result = links.emplace(
		session,
		std::make_unique<Link>(session)).first->second.get();
	session->lifetime().add([=] {
		Links().erase(session);
	});
	return result;
}

not_null<Main::Session*> Link::session() const {
	return _session;
}

std::optional<Token> Link::token() const {
	const auto stored = _session->local().readPref<QByteArray>(kTokenPref);
	return stored.isEmpty() ? std::nullopt : Token::FromSerialized(stored);
}

void Link::setToken(std::optional<Token> token) {
	if (token) {
		_session->local().writePref<QByteArray>(kTokenPref, token->serialize());
	} else {
		_session->local().clearPref(kTokenPref);
	}
}

bool Link::signedIn() const {
	const auto current = token();
	return current && current->alive(WallNow());
}

void Link::start(std::optional<double> visuality) {
	if (visuality) {
		_pendingVisuality = visuality;
	}
	const auto current = token();
	if (current && current->usable(WallNow())) {
		sendVisualityIfNeeded();
		updateInterestsIfNeeded();
		flush();
	} else {
		signIn();
	}
}

void Link::http(const HttpRequest &request, Fn<void(HttpResponse)> done) {
	auto network = QNetworkRequest(request.url);
	network.setTransferTimeout(kRequestTimeoutMs);
	network.setRawHeader("Accept", "application/json");
	if (!request.token.isEmpty()) {
		network.setRawHeader(
			"Authorization",
			"Bearer " + request.token.toUtf8());
	}
	if (!request.body.isEmpty()) {
		network.setHeader(
			QNetworkRequest::ContentTypeHeader,
			u"application/json"_q);
	}
	const auto reply = (request.method == "POST")
		? _network->post(network, request.body)
		: (request.method == "DELETE")
		? _network->deleteResource(network)
		: _network->get(network);
	QObject::connect(reply, &QNetworkReply::finished, _network.get(), [=] {
		reply->deleteLater();
		const auto canceled
			= (reply->error() == QNetworkReply::OperationCanceledError);
		const auto status = reply->attribute(
			QNetworkRequest::HttpStatusCodeAttribute).toInt();
		const auto unreachable = Inline::Route::Unreachable(
			status,
			canceled);
		if (!canceled) {
			Fallback::Instance().httpsFinished(unreachable);
		}
		done({
			.status = status,
			.body = reply->readAll(),
			.unreachable = unreachable,
		});
	});
}

void Link::resolveBot(Fn<void(UserData*)> done) {
	if (_bot) {
		done(_bot);
		return;
	}
	const auto username = BotUsername();
	_api.request(MTPcontacts_ResolveUsername(
		MTP_flags(0),
		MTP_string(username),
		MTP_string()
	)).done([=](const MTPcontacts_ResolvedPeer &result) {
		const auto &data = result.data();
		_session->data().processUsers(data.vusers());
		_session->data().processChats(data.vchats());
		const auto peer = _session->data().peerLoaded(
			peerFromMTP(data.vpeer()));
		const auto user = peer ? peer->asUser() : nullptr;
		if (!user || !user->isBot()) {
			LOG(("Telenok Feed: @%1 is not a bot.").arg(username));
		}
		_bot = (user && user->isBot()) ? user : nullptr;
		done(_bot);
	}).fail([=] {
		LOG(("Telenok Feed: @%1 not found.").arg(username));
		done(nullptr);
	}).send();
}

void Link::requestInitData(Fn<void(std::optional<QString>)> done) {
	const auto server = ServerUrl();
	if (!server) {
		done(std::nullopt);
		return;
	}
	const auto url = server->toString();
	resolveBot([=](UserData *bot) {
		if (!bot) {
			done(std::nullopt);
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
				done(InitDataFromWebViewUrl(qs(result.data().vurl())));
			}).fail([=] {
				done(std::nullopt);
			}).send();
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
			const auto data = InitDataFromWebViewUrl(
				qs(result.data().vurl()));
			if (data) {
				done(data);
			} else {
				simple();
			}
		}).fail([=] {
			simple();
		}).send();
	});
}

void Link::signIn() {
	const auto server = ServerUrl();
	if (_signingIn || crl::now() < _signInNotBefore || !server) {
		return;
	}
	_signingIn = true;
	requestInitData([=](std::optional<QString> initData) {
		if (!initData) {
			_signingIn = false;
			_signInNotBefore = crl::now() + crl::time(600000);
			LOG(("Telenok Feed: sign-in failed, no initData."));
			return;
		}
		http(AuthRequest(*server, *initData), [=](HttpResponse response) {
			_signingIn = false;
			const auto token = (response.status == 200)
				? ParseAuthResponse(response.body)
				: std::nullopt;
			if (token) {
				applyToken(*token);
			} else if (response.unreachable) {
				_signInNotBefore = crl::now() + Inline::Route::kFirstRetryMs;
				LOG(("Telenok Feed: sign-in, HTTPS does not answer."));
				fallbackEngaged();
				flush();
			} else {
				_signInNotBefore = crl::now()
					+ ((response.status == 503)
						? crl::time(3600000)
						: crl::time(600000));
				LOG(("Telenok Feed: sign-in failed, HTTP %1."
					).arg(response.status));
			}
		});
	});
}

void Link::applyToken(Token token) {
	setToken(token);
	LOG(("Telenok Feed: signed in."));
	sendVisualityIfNeeded();
	updateInterestsIfNeeded();
	flush();
}

void Link::loadKnownPosts() {
	if (_knownLoaded) {
		return;
	}
	_knownLoaded = true;
	const auto stored = _session->local().readPref<QByteArray>(kKnownPref);
	for (const auto &value : QJsonDocument::fromJson(stored).array()) {
		const auto entry = value.toObject();
		const auto id = KnownId(entry.value(u"k"_q).toString());
		const auto postId = entry.value(u"p"_q).toString();
		if (!id || postId.isEmpty()) {
			continue;
		}
		if (!_known.contains(*id)) {
			_knownOrder.push_back(*id);
		}
		_known[*id] = {
			.postId = postId,
			.authorId = entry.value(u"a"_q).toString(),
			.score = entry.value(u"s"_q).toDouble(),
		};
	}
}

void Link::saveKnownPosts() {
	auto list = QJsonArray();
	for (const auto &id : _knownOrder) {
		const auto i = _known.find(id);
		if (i == end(_known)) {
			continue;
		}
		list.push_back(QJsonObject{
			{ u"k"_q, KnownKey(id) },
			{ u"p"_q, i->second.postId },
			{ u"a"_q, i->second.authorId },
			{ u"s"_q, i->second.score },
		});
	}
	_session->local().writePref<QByteArray>(
		kKnownPref,
		QJsonDocument(list).toJson(QJsonDocument::Compact));
}

void Link::remember(
		const ServerPostInfo &info,
		const std::vector<FullMsgId> &ids) {
	loadKnownPosts();
	auto changed = false;
	for (const auto &id : ids) {
		const auto i = _known.find(id);
		if (i == end(_known)) {
			_knownOrder.push_back(id);
			_known.emplace(id, info);
			changed = true;
		} else if (i->second != info) {
			i->second = info;
			changed = true;
		}
	}
	if (int(_knownOrder.size()) > kKnownPostsLimit) {
		const auto drop = int(_knownOrder.size()) - kKnownPostsLimit;
		for (auto i = 0; i != drop; ++i) {
			_known.erase(_knownOrder[i]);
		}
		_knownOrder.erase(_knownOrder.begin(), _knownOrder.begin() + drop);
	}
	if (changed && !_saveKnownTimer.isActive()) {
		_saveKnownTimer.callOnce(2000);
	}
}

std::optional<ServerPostInfo> Link::serverPost(
		const std::vector<FullMsgId> &ids) const {
	const_cast<Link*>(this)->loadKnownPosts();
	for (const auto &id : ids) {
		const auto i = _known.find(id);
		if (i != end(_known)) {
			return i->second;
		}
	}
	return std::nullopt;
}

void Link::signal(SignalKind kind, const std::vector<FullMsgId> &ids) {
	if (const auto info = serverPost(ids)) {
		signal(kind, *info);
	}
}

void Link::signal(SignalKind kind, const ServerPostInfo &info) {
	push({ SignalLine(kind, info.postId, info.authorId, WallNow()) });
}

bool Link::report(
		const std::vector<FullMsgId> &ids,
		ReportReason reason,
		const QString &comment,
		Fn<void(ReportOutcome)> done) {
	const auto info = serverPost(ids);
	const auto server = ServerUrl();
	if (!info || !server) {
		return false;
	}
	const auto current = token();
	const auto bearer = (current && current->alive(WallNow()))
		? current->token
		: QString();
	if (bearer.isEmpty()) {
		signIn();
	}
	const auto install = InstallId();
	const auto send = [=](const QString &token, Fn<void(HttpResponse)> got) {
		const auto request = ReportRequest(
			*server,
			info->postId,
			reason,
			comment,
			token,
			install);
		if (!request) {
			got({});
			return;
		}
		http(*request, std::move(got));
	};
	send(bearer, [=](HttpResponse response) {
		if (response.status == 401 && !bearer.isEmpty()) {
			setToken(std::nullopt);
			send(QString(), [=](HttpResponse response) {
				done(ReportOutcomeFor(response.status, response.body));
			});
			return;
		}
		done(ReportOutcomeFor(response.status, response.body));
	});
	return true;
}

void Link::requestThread(
		const QString &postId,
		Fn<void(std::optional<CommentsPage>)> done) {
	const auto server = ServerUrl();
	const auto current = token();
	const auto bearer = (current && current->alive(WallNow()))
		? current->token
		: QString();
	const auto request = server
		? CommentsRequest(*server, postId, bearer)
		: std::nullopt;
	if (!request) {
		done(std::nullopt);
		return;
	}
	http(*request, [=](HttpResponse response) {
		done((response.status == 200)
			? ParseCommentsPage(response.body)
			: std::nullopt);
	});
}

void Link::sendComment(
		const QString &postId,
		const QString &text,
		std::optional<int64_t> replyTo,
		Fn<void(std::optional<CommentsPage::Comment>)> done) {
	const auto server = ServerUrl();
	const auto current = token();
	if (!current || !current->alive(WallNow())) {
		signIn();
	}
	const auto user = _session->user();
	const auto request = (server && current)
		? NewCommentRequest(
			*server,
			postId,
			text,
			replyTo,
			user->firstName,
			user->lastName,
			user->username(),
			current->token)
		: std::nullopt;
	if (!request) {
		done(std::nullopt);
		return;
	}
	http(*request, [=](HttpResponse response) {
		done((response.status == 200 || response.status == 201)
			? ParseNewComment(response.body)
			: std::nullopt);
	});
}

void Link::removeComment(
		const QString &postId,
		int64_t messageId,
		Fn<void(bool)> done) {
	const auto server = ServerUrl();
	const auto current = token();
	const auto request = (server && current)
		? RemoveCommentRequest(*server, postId, messageId, current->token)
		: std::nullopt;
	if (!request) {
		done(false);
		return;
	}
	http(*request, [=](HttpResponse response) {
		done(response.status >= 200 && response.status < 300);
	});
}

void Link::reportComment(
		const QString &postId,
		int64_t messageId,
		ReportReason reason,
		Fn<void(ReportOutcome)> done) {
	const auto server = ServerUrl();
	const auto current = token();
	const auto bearer = (current && current->alive(WallNow()))
		? current->token
		: QString();
	const auto request = server
		? ReportCommentRequest(
			*server,
			postId,
			messageId,
			reason,
			bearer,
			InstallId())
		: std::nullopt;
	if (!request) {
		done(ReportOutcome::Failed);
		return;
	}
	http(*request, [=](HttpResponse response) {
		done(ReportOutcomeFor(response.status, response.body));
	});
}

void Link::updateImpressions(const std::vector<Visibility> &visible) {
	auto items = std::vector<DwellTracker::Visible>();
	for (const auto &item : visible) {
		if (const auto info = item.info ? item.info : serverPost(item.ids)) {
			items.push_back({
				.post = {
					.postId = info->postId,
					.authorId = info->authorId,
					.score = info->score,
				},
				.position = item.position,
				.fraction = item.fraction,
			});
		}
	}
	if (items.empty() && !_dwell.openCount()) {
		return;
	}
	auto lines = std::vector<QByteArray>();
	for (const auto &event : _dwell.update(items, WallNow())) {
		lines.push_back(DwellLine(event));
	}
	push(lines);
}

void Link::endImpressions() {
	auto lines = std::vector<QByteArray>();
	for (const auto &event : _dwell.endAll(WallNow())) {
		lines.push_back(DwellLine(event));
	}
	push(lines);
	flush();
}

void Link::push(const std::vector<QByteArray> &lines) {
	if (lines.empty() || !ServerUrl()) {
		return;
	}
	_outbox.push(lines);
	saveOutbox();
	if (_outbox.shouldFlushNow()) {
		flush();
	} else {
		scheduleFlush(Outbox::kFlushDelayMs);
	}
}

void Link::scheduleFlush(crl::time delay) {
	if (!_flushTimer.isActive()) {
		_flushTimer.callOnce(delay);
	}
}

void Link::saveOutbox() {
	auto lines = _inlineBatch ? _inlineBatch->lines : std::vector<QByteArray>();
	lines.insert(end(lines), _outbox.lines().begin(), _outbox.lines().end());
	if (lines.empty()) {
		_session->local().clearPref(kOutboxPref);
	} else {
		_session->local().writePref<QByteArray>(
			kOutboxPref,
			Outbox::Serialize(lines));
	}
}

void Link::flush() {
	_flushTimer.cancel();
	const auto server = ServerUrl();
	if (_sending || (_outbox.empty() && !_inlineBatch) || !server) {
		return;
	}
	if (Fallback::Instance().path() == Inline::Route::Path::Inline) {
		flushInline();
		return;
	}
	if (_inlineBatch) {
		_outbox.putBack(base::take(_inlineBatch)->lines);
	}
	const auto current = token();
	if (!current || !current->alive(WallNow())) {
		signIn();
		return;
	}
	_sending = true;
	const auto batch = _outbox.takeBatch();
	http(EventsRequest(*server, Outbox::Body(batch), current->token), [=](
			HttpResponse response) {
		_sending = false;
		if (response.unreachable) {
			_outbox.putBack(batch);
			fallbackEngaged();
			flushInline();
			return;
		}
		switch (Outbox::OutcomeFor(response.status)) {
		case Outbox::Outcome::Done:
			saveOutbox();
			if (!_outbox.empty()) {
				flush();
			}
			break;
		case Outbox::Outcome::Unauthorized:
			_outbox.putBack(batch);
			setToken(std::nullopt);
			signIn();
			break;
		case Outbox::Outcome::Retry:
			_outbox.putBack(batch);
			scheduleFlush(Outbox::kRetryDelayMs);
			break;
		}
	});
}

void Link::flushInline() {
	auto &fallback = Fallback::Instance();
	if (!fallback.inlineAvailable()) {
		scheduleFlush(std::max(crl::time(1000), fallback.inlineDelay()));
		return;
	}
	if (!_inlineBatch) {
		const auto batch = Inline::EventsBatch::Make(
			_outbox.lines(),
			Inline::EventsBatch::NewId());
		if (!batch) {
			if (!_outbox.empty()) {
				// Not even one line fits a batch: it can never go.
				_outbox.drop(1);
				saveOutbox();
			}
			return;
		}
		_outbox.drop(int(batch->lines.size()));
		_inlineBatch = batch;
		saveOutbox();
	}
	_sending = true;
	sendInlinePart(0);
}

void Link::sendInlinePart(int index) {
	const auto id = _inlineBatch->id;
	inlineAsk(_inlineBatch->queries[index], [=](InlineResult result) {
		_sending = false;
		if (!_inlineBatch || _inlineBatch->id != id) {
			return;
		}
		auto finished = false;
		switch (result.kind) {
		case InlineResult::Kind::Payload: {
			const auto reply = Inline::ParseEventsReply(result.data);
			if (reply && std::holds_alternative<Inline::EventsResult>(*reply)) {
				finished = true;
			} else if (reply
				&& index + 1 < int(_inlineBatch->queries.size())) {
				_sending = true;
				sendInlinePart(index + 1);
				return;
			}
		} break;
		case InlineResult::Kind::Error:
			finished = (result.code != u"busy"_q
				&& result.code != u"internal"_q
				&& result.code != u"unavailable"_q);
			if (finished) {
				LOG(("Telenok Feed: inline events refused: %1."
					).arg(result.code));
			}
			break;
		case InlineResult::Kind::Silent:
			break;
		}
		if (finished) {
			_inlineBatch = std::nullopt;
			saveOutbox();
			if (!_outbox.empty()) {
				flush();
			}
		} else {
			scheduleFlush(std::max(
				crl::time(Outbox::kRetryDelayMs),
				Fallback::Instance().inlineDelay()));
		}
	});
}

void Link::inlineAsk(const QString &query, Fn<void(InlineResult)> done) {
	resolveBot([=](UserData *bot) {
		const auto finish = [=](InlineResult result) {
			Fallback::Instance().inlineFinished(
				result.kind != InlineResult::Kind::Silent);
			done(std::move(result));
		};
		if (!bot) {
			finish({});
			return;
		}
		inlinePage(
			bot,
			query,
			QString(),
			std::make_shared<Inline::Payload>(),
			0,
			finish);
	});
}

void Link::inlinePage(
		not_null<UserData*> bot,
		const QString &query,
		const QString &offset,
		std::shared_ptr<Inline::Payload> payload,
		int pages,
		Fn<void(InlineResult)> done) {
	if (pages >= kInlineMaxPages) {
		done({});
		return;
	}
	const auto send = [=] {
		const auto answered = std::make_shared<bool>(false);
		const auto requestId = _api.request(MTPmessages_GetInlineBotResults(
			MTP_flags(0),
			bot->inputUser(),
			MTP_inputPeerSelf(),
			MTPInputGeoPoint(),
			MTP_string(query),
			MTP_string(offset)
		)).done([=](const MTPmessages_BotResults &result) {
			if (*answered) {
				return;
			}
			*answered = true;
			const auto answer = Inline::ParseAnswer(
				InlineTexts(result),
				qs(result.data().vnext_offset().value_or_empty()));
			if (const auto error = std::get_if<Inline::Error>(&answer)) {
				done({ .kind = InlineResult::Kind::Error, .code = error->code });
			} else if (const auto chunks = std::get_if<Inline::Chunks>(&answer)) {
				if (!payload->add(chunks->chunks)) {
					done({});
				} else if (payload->complete()) {
					if (const auto data = payload->decoded()) {
						done({
							.kind = InlineResult::Kind::Payload,
							.data = *data,
						});
					} else {
						LOG(("Telenok Feed: an inline answer does not decode."));
						done({});
					}
				} else if (chunks->nextOffset) {
					inlinePage(
						bot,
						query,
						*chunks->nextOffset,
						payload,
						pages + 1,
						done);
				} else {
					done({});
				}
			} else {
				done({});
			}
		}).fail([=] {
			if (!*answered) {
				*answered = true;
				done({});
			}
		}).send();
		base::call_delayed(kInlineQueryTimeout, this, [=] {
			if (!*answered) {
				*answered = true;
				_api.request(requestId).cancel();
				done({});
			}
		});
	};
	const auto wait = _budget.take(crl::now());
	if (wait > 0) {
		base::call_delayed(wait, this, send);
	} else {
		send();
	}
}

void Link::fallbackEngaged() {
	if (!Fallback::Instance().startConfigAsk()) {
		return;
	}
	inlineAsk(*Inline::Query(Inline::Config()), [=](InlineResult result) {
		auto good = false;
		if (result.kind == InlineResult::Kind::Payload) {
			if (const auto config = ConnectivityConfig::Verify(result.data)) {
				good = true;
				auto &settings = Core::App().settings();
				const auto kept = settings.readPref<QByteArray>(kConfigPref);
				if (ConnectivityConfig::Newer(*config, kept)) {
					settings.writePref<QByteArray>(kConfigPref, config->signed_);
					LOG(("Telenok Feed: connectivity config %1 kept (%2 routes)."
						).arg(config->version
						).arg(config->routeCount));
				}
			} else {
				LOG(("Telenok Feed: the connectivity config does not verify."));
			}
		}
		Fallback::Instance().finishConfigAsk(good);
	});
}

void Link::updateVisuality(double visuality) {
	_pendingVisuality = visuality;
	sendVisualityIfNeeded();
}

void Link::sendVisualityIfNeeded() {
	const auto server = ServerUrl();
	const auto current = token();
	if (!_pendingVisuality
		|| !server
		|| !current
		|| !current->alive(WallNow())) {
		return;
	}
	const auto rounded = std::round(
		std::clamp(*_pendingVisuality, 0., 1.) * 100.) / 100.;
	const auto stored = _session->local().readPref<QByteArray>(
		kVisualityPref);
	if (!stored.isEmpty() && stored.toDouble() == rounded) {
		_pendingVisuality = std::nullopt;
		return;
	}
	_pendingVisuality = std::nullopt;
	http(VisualityRequest(*server, rounded, current->token), [=](
			HttpResponse response) {
		if (response.status == 200) {
			_session->local().writePref<QByteArray>(
				kVisualityPref,
				QByteArray::number(rounded));
		} else if (response.status == 401) {
			setToken(std::nullopt);
			_pendingVisuality = rounded;
			signIn();
		}
	});
}

void Link::updateInterestsIfNeeded() {
	const auto server = ServerUrl();
	const auto current = token();
	if (_computingInterests
		|| !server
		|| !current
		|| !current->alive(WallNow())
		|| Fallback::Instance().httpsDown()) {
		return;
	}
	const auto channels = FollowedChannels(
		_session,
		InterestProfile::kMaxChannels);
	auto ids = std::vector<int64_t>();
	for (const auto &channel : channels) {
		ids.push_back(int64_t(peerToChannel(channel->id).bare));
	}
	const auto fingerprint = InterestProfile::Fingerprint(ids);
	const auto last = InterestProfile::DeserializeLast(
		_session->local().readPref<QByteArray>(kInterestsPref));
	const auto now = WallNow();
	if (last
		&& last->fingerprint == fingerprint
		&& now - last->at < InterestProfile::kRefreshMs) {
		return;
	}
	_computingInterests = true;
	auto texts = std::vector<ChannelText>();
	for (const auto &channel : channels) {
		texts.push_back(TextOf(channel));
	}
	const auto remember = [=](int version) {
		_session->local().writePref<QByteArray>(
			kInterestsPref,
			InterestProfile::SerializeLast({ fingerprint, version, now }));
	};
	http(TopicsRequest(*server), [=](HttpResponse response) {
		const auto vocabulary = (response.status == 200)
			? ParseTopicVocabulary(response.body)
			: std::nullopt;
		if (!vocabulary || !vocabulary->usable()) {
			_computingInterests = false;
			LOG(("Telenok Feed: interests, no vocabulary (HTTP %1)."
				).arg(response.status));
			return;
		}
		if (!InterestProfile::Due(last, fingerprint, vocabulary->version, now)) {
			_computingInterests = false;
			return;
		}
		const auto topics = InterestProfile::Compute(texts, *vocabulary);
		if (topics.empty()) {
			_computingInterests = false;
			remember(vocabulary->version);
			LOG(("Telenok Feed: interests, the channels match no topic."));
			return;
		}
		const auto version = vocabulary->version;
		http(TopicsProfileRequest(*server, topics, version, current->token), [=](
				HttpResponse response) {
			_computingInterests = false;
			if (response.status == 200) {
				remember(version);
				LOG(("Telenok Feed: interests, %1 topics sent."
					).arg(topics.size()));
			} else if (response.status == 401) {
				setToken(std::nullopt);
				signIn();
			}
		});
	});
}

void Link::commentScores(
		const std::vector<FullMsgId> &ids,
		Fn<void(std::map<int32_t, CommentScore>)> done) {
	const auto info = serverPost(ids);
	const auto server = ServerUrl();
	if (!info || !server) {
		done({});
		return;
	}
	const auto cached = _comments.find(info->postId);
	if (cached != end(_comments)) {
		done(cached->second.second);
		if (crl::now() - cached->second.first < kCommentScoresTtl) {
			return;
		}
	}
	const auto current = token();
	const auto request = CommentsRequest(
		*server,
		info->postId,
		current ? current->token : QString());
	if (!request) {
		return;
	}
	const auto postId = info->postId;
	http(*request, [=](HttpResponse response) {
		const auto page = (response.status == 200)
			? ParseCommentsPage(response.body)
			: std::nullopt;
		if (page) {
			const auto scores = page->scores();
			_comments[postId] = { crl::now(), scores };
			done(scores);
		}
	});
}

void Link::setTopic(std::optional<int> topicId) {
	_snapshot = Snapshot{ .topicId = topicId };
}

bool Link::feedExhausted() const {
	return _snapshot.exhausted;
}

void Link::requestFeedPage(
		bool refresh,
		int limit,
		Fn<void(std::optional<std::vector<PostReference>>)> done) {
	const auto server = ServerUrl();
	if (!server) {
		done(std::vector<PostReference>());
		return;
	}
	if (refresh) {
		_snapshot = Snapshot{ .topicId = _snapshot.topicId };
	}
	if (_snapshot.exhausted) {
		done(std::vector<PostReference>());
		return;
	}
	if (Fallback::Instance().path() == Inline::Route::Path::Inline) {
		requestInlineFeedPage(limit, false, done);
		return;
	}
	const auto current = token();
	const auto bearer = current ? current->token : QString();
	const auto first = !_snapshot.cursor.has_value();
	const auto topicId = _snapshot.topicId;
	const auto request = FeedRequest(
		*server,
		_snapshot.cursor,
		limit,
		bearer,
		topicId);
	if (!request) {
		done(std::nullopt);
		return;
	}
	http(*request, [=](HttpResponse response) {
		if (response.status == 401 && !bearer.isEmpty()) {
			setToken(std::nullopt);
			signIn();
			const auto guest = FeedRequest(
				*server,
				_snapshot.cursor,
				limit,
				QString(),
				topicId);
			http(*guest, [=](HttpResponse response) {
				const auto page = (response.status == 200)
					? ParseFeedPage(response.body)
					: std::nullopt;
				if (page) {
					acceptPage(*page, first, done);
				} else {
					done(std::nullopt);
				}
			});
			return;
		} else if (response.unreachable) {
			requestInlineFeedPage(limit, false, done);
			return;
		}
		const auto page = (response.status == 200)
			? ParseFeedPage(response.body)
			: std::nullopt;
		if (page) {
			acceptPage(*page, first, done);
		} else {
			LOG(("Telenok Feed: a page failed, HTTP %1."
				).arg(response.status));
			done(std::nullopt);
		}
	});
}

void Link::acceptPage(
		const FeedPage &page,
		bool first,
		Fn<void(std::optional<std::vector<PostReference>>)> done) {
	if (first && !page.items.empty()) {
		_session->local().writePref<QByteArray>(
			kSeenTopPref,
			page.items.front().id.toUtf8());
	}
	_snapshot.cursor = page.nextCursor;
	_snapshot.inlineCursor = std::nullopt;
	_snapshot.exhausted = !page.nextCursor.has_value();
	auto result = std::vector<PostReference>();
	for (const auto &post : page.items) {
		const auto info = ServerPostInfo{
			.postId = post.id,
			.authorId = post.author.id,
			.score = post.score,
		};
		if (const auto person = PersonPost::From(post)) {
			if (!person->empty()) {
				result.push_back({ .info = info, .person = person });
			}
			continue;
		} else if (!post.channelPost()) {
			continue;
		}
		const auto messageId = post.messageId();
		result.push_back({
			.handle = post.author.handle,
			.channelId = post.author.tgId.value_or(0),
			.messageId = *messageId,
			.info = ServerPostInfo{
				.postId = post.id,
				.authorId = post.author.id,
				.score = post.score,
			},
		});
	}
	done(std::move(result));
}

void Link::requestInlineFeedPage(
		int limit,
		bool retried,
		Fn<void(std::optional<std::vector<PostReference>>)> done) {
	if (!Fallback::Instance().inlineAvailable()) {
		done(std::nullopt);
		return;
	}
	fallbackEngaged();
	auto cursor = _snapshot.inlineCursor;
	if (!cursor && _snapshot.cursor && Inline::IsCursor(*_snapshot.cursor)) {
		cursor = _snapshot.cursor;
	}
	const auto query = Inline::Query(Inline::FeedPageQuery{
		.cursor = cursor,
		.tab = _snapshot.topicId
			? Inline::Tab(Inline::Topic{ int32_t(*_snapshot.topicId) })
			: Inline::Tab(Inline::ForYou()),
		.limit = std::clamp(limit, 1, Inline::kMaxFeedLimit),
	});
	if (!query) {
		done(std::nullopt);
		return;
	}
	inlineAsk(*query, [=](InlineResult result) {
		if (result.kind == InlineResult::Kind::Error
			&& result.code == u"expired"_q
			&& cursor
			&& !retried) {
			_snapshot = Snapshot{ .topicId = _snapshot.topicId };
			requestInlineFeedPage(limit, true, done);
			return;
		}
		const auto page = (result.kind == InlineResult::Kind::Payload)
			? Inline::ParseFeedPage(result.data)
			: std::nullopt;
		if (!page) {
			done(std::nullopt);
			return;
		}
		_snapshot.cursor = page->nextCursor;
		_snapshot.inlineCursor = page->next;
		_snapshot.exhausted = !page->next && !page->nextCursor;
		auto references = std::vector<PostReference>();
		for (const auto &item : page->items) {
			if (!item.channelPost()) {
				continue;
			}
			references.push_back({
				.handle = item.handle.value_or(QString()),
				.channelId = item.peer,
				.messageId = item.msg,
				.info = ServerPostInfo{
					.postId = item.id,
					.authorId = QString::number(item.peer),
					.score = item.score,
				},
			});
		}
		done(std::move(references));
	});
}

void Link::requestMine(Fn<void(MineResult)> done) {
	const auto server = ServerUrl();
	const auto current = token();
	if (!server) {
		done({});
		return;
	} else if (!current || !current->alive(WallNow())) {
		signIn();
		done({ .kind = MineResult::Kind::Guest });
		return;
	}
	const auto request = MineRequest(
		*server,
		std::nullopt,
		kMaxPageLimit,
		current->token);
	http(*request, [=](HttpResponse response) {
		if (response.status == 401) {
			setToken(std::nullopt);
			signIn();
			done({ .kind = MineResult::Kind::Guest });
			return;
		}
		auto page = (response.status == 200)
			? ParseMinePage(response.body)
			: std::nullopt;
		if (!page) {
			done({});
		} else if (page->empty && page->empty->kind == u"guest"_q) {
			done({ .kind = MineResult::Kind::Guest });
		} else {
			done({ .kind = MineResult::Kind::Page, .page = std::move(*page) });
		}
	});
}

void Link::checkNewPosts(Fn<void(bool)> done) {
	const auto server = ServerUrl();
	if (!server
		|| Fallback::Instance().path() == Inline::Route::Path::Inline) {
		done(false);
		return;
	}
	const auto current = token();
	const auto request = FeedRequest(
		*server,
		std::nullopt,
		1,
		(current && current->alive(WallNow())) ? current->token : QString());
	http(*request, [=](HttpResponse response) {
		const auto page = (response.status == 200)
			? ParseFeedPage(response.body)
			: std::nullopt;
		if (!page || page->items.empty()) {
			done(false);
			return;
		}
		const auto seen = _session->local().readPref<QByteArray>(
			kSeenTopPref);
		done(page->items.front().id.toUtf8() != seen);
	});
}

void Link::requestTopicOrder(Fn<void(std::optional<TopicOrder>)> done) {
	const auto server = ServerUrl();
	if (!server) {
		done(std::nullopt);
		return;
	}
	const auto current = token();
	http(TopicsRequest(*server, current ? current->token : QString()), [=](
			HttpResponse response) {
		done((response.status == 200)
			? ParseTopicOrder(response.body)
			: std::nullopt);
	});
}

void Link::resolvePosts(
		std::vector<PostReference> references,
		Fn<void(std::vector<ResolvedPost>)> done) {
	struct ChannelRefs {
		QString handle;
		int64_t channelId = 0;
		std::vector<int32_t> ids;
	};
	auto channels = std::vector<ChannelRefs>();
	const auto keyOf = [](const PostReference &reference) {
		return reference.handle.isEmpty()
			? (u"#"_q + QString::number(reference.channelId))
			: reference.handle.toLower();
	};
	auto keys = std::vector<QString>();
	for (const auto &reference : references) {
		if (reference.person
			|| (reference.handle.isEmpty() && reference.channelId <= 0)) {
			continue;
		}
		const auto key = keyOf(reference);
		const auto i = ranges::find(keys, key);
		if (i == end(keys)) {
			keys.push_back(key);
			channels.push_back({
				.handle = reference.handle,
				.channelId = reference.channelId,
				.ids = { reference.messageId },
			});
		} else {
			channels[i - begin(keys)].ids.push_back(reference.messageId);
		}
	}
	const auto state = std::make_shared<std::map<QString, ChannelData*>>();
	const auto left = std::make_shared<int>(int(channels.size()));
	const auto finish = [=] {
		auto result = std::vector<ResolvedPost>();
		auto seen = base::flat_set<FullMsgId>();
		for (const auto &reference : references) {
			if (reference.person) {
				result.push_back({
					.info = reference.info,
					.person = reference.person,
				});
				continue;
			}
			const auto i = state->find(keyOf(reference));
			const auto channel = (i != end(*state)) ? i->second : nullptr;
			if (!channel) {
				continue;
			}
			const auto item = _session->data().message(
				channel->id,
				MsgId(reference.messageId));
			if (!item || seen.contains(item->fullId())) {
				continue;
			}
			auto ids = std::vector<FullMsgId>();
			if (const auto groupId = item->groupId()) {
				for (auto id = reference.messageId - kAlbumLookahead;
					id <= reference.messageId + kAlbumLookahead;
					++id) {
					const auto other = _session->data().message(
						channel->id,
						MsgId(id));
					if (other && other->groupId() == groupId) {
						ids.push_back(other->fullId());
					}
				}
			} else {
				ids.push_back(item->fullId());
			}
			for (const auto &id : ids) {
				seen.emplace(id);
			}
			if (reference.info) {
				remember(*reference.info, ids);
			}
			result.push_back({ .ids = ids, .info = reference.info });
		}
		done(std::move(result));
	};
	if (channels.empty()) {
		finish();
		return;
	}
	const auto oneDone = [=] {
		if (!--*left) {
			finish();
		}
	};
	for (auto index = 0; index != int(channels.size()); ++index) {
		const auto key = keys[index];
		const auto refs = channels[index];
		const auto load = [=](ChannelData *channel) {
			(*state)[key] = channel;
			if (!channel) {
				oneDone();
				return;
			}
			auto requested = std::vector<int32_t>();
			for (const auto id : refs.ids) {
				for (auto next = id; next <= id + kAlbumLookahead; ++next) {
					if (!ranges::contains(requested, next)
						&& requested.size() < 100) {
						requested.push_back(next);
					}
				}
			}
			auto ids = QVector<MTPInputMessage>();
			for (const auto id : requested) {
				ids.push_back(MTP_inputMessageID(MTP_int(id)));
			}
			_api.request(MTPchannels_GetMessages(
				channel->inputChannel(),
				MTP_vector<MTPInputMessage>(ids)
			)).done([=](const MTPmessages_Messages &result) {
				_session->data().processExistingMessages(channel, result);
				oneDone();
			}).fail([=] {
				oneDone();
			}).send();
		};
		if (!refs.handle.isEmpty()) {
			const auto known = _session->data().peerByUsername(refs.handle);
			if (known && known->asChannel()) {
				load(known->asChannel());
				continue;
			}
			_api.request(MTPcontacts_ResolveUsername(
				MTP_flags(0),
				MTP_string(refs.handle),
				MTP_string()
			)).done([=](const MTPcontacts_ResolvedPeer &result) {
				const auto &data = result.data();
				_session->data().processUsers(data.vusers());
				_session->data().processChats(data.vchats());
				const auto peer = _session->data().peerLoaded(
					peerFromMTP(data.vpeer()));
				load(peer ? peer->asChannel() : nullptr);
			}).fail([=] {
				load(nullptr);
			}).send();
		} else {
			load(_session->data().channelLoaded(
				ChannelId(BareId(refs.channelId))));
		}
	}
}

} // namespace Telenok::Feed
