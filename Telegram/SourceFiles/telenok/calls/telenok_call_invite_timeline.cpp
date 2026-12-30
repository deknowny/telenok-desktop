/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite_timeline.h"

#include "base/call_delayed.h"
#include "base/timer.h"
#include "calls/calls_call.h"
#include "calls/calls_instance.h"
#include "core/application.h"
#include "core/click_handler_types.h"
#include "core/version.h"
#include "data/data_user.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "mainwindow.h"
#include "storage/storage_account.h"
#include "telenok/calls/telenok_call_invite.h"
#include "telenok/calls/telenok_call_invite_copy.h"
#include "telenok/calls/telenok_call_invite_rules.h"
#include "telenok/calls/telenok_call_invite_view.h"
#include "telenok/calls/telenok_chat_invite_line.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/telenok_server_sign_in.h"
#include "ui/layers/show.h"
#include "window/window_controller.h"
#include "window/window_session_controller.h"

#include <QtCore/QDateTime>
#include <QtCore/QJsonDocument>
#include <QtCore/QUuid>
#include <QtGui/QClipboard>
#include <QtGui/QGuiApplication>

namespace Telenok::Calls {
namespace {

using State = ::Calls::Call::State;

constexpr auto kExperiment = "call_invite";
constexpr auto kExposuresPref = "telenok_invite_exposures";
constexpr auto kKeepAssignment = crl::time(60'000);
constexpr auto kRetryForProfile = crl::time(60'000);
constexpr auto kPressWindow = crl::time(5000);
constexpr auto kAnswerWait = crl::time(2000);

[[nodiscard]] int64_t WallNow() {
	return QDateTime::currentMSecsSinceEpoch();
}

[[nodiscard]] QString Language() {
	const auto result = Lang::Id();
	return result.isEmpty() ? u"en"_q : result;
}

// ---- The server ----

class Server final : public base::has_weak_ptr {
public:
	using Assignment = std::optional<InviteAssignment>;

	explicit Server(not_null<Main::Session*> session);

	[[nodiscard]] static Server &For(not_null<Main::Session*> session);

	// At once when the answer is known. `patient`: a try that has just
	// failed is not repeated.
	void assignment(Fn<void(Assignment)> done, bool patient = false);

	void expose(
		const InviteAssignment &assignment,
		const QString &event);

private:
	struct Known {
		crl::time at = 0;
		QString language;
		Assignment value;
	};

	void post(
		const QString &path,
		const QByteArray &body,
		Fn<void(int status, QByteArray body)> done,
		bool again = false);
	void flush();
	[[nodiscard]] QJsonArray pending() const;
	void writePending(const QJsonArray &list);

	const not_null<Main::Session*> _session;
	std::optional<Known> _known;
	crl::time _failedAt = 0;
	std::vector<Fn<void(Assignment)>> _waiting;
	bool _flushing = false;

};

Server::Server(not_null<Main::Session*> session) : _session(session) {
}

Server &Server::For(not_null<Main::Session*> session) {
	static auto Map = base::flat_map<
		not_null<Main::Session*>,
		std::unique_ptr<Server>>();
	const auto i = Map.find(session);
	if (i != end(Map)) {
		return *i->second;
	}
	session->lifetime().add([=] {
		Map.remove(session);
	});
	return *Map.emplace(
		session,
		std::make_unique<Server>(session)).first->second;
}

void Server::post(
		const QString &path,
		const QByteArray &body,
		Fn<void(int status, QByteArray body)> done,
		bool again) {
	const auto server = Feed::ServerUrl();
	if (!server) {
		done(0, QByteArray());
		return;
	}
	const auto url = server->resolved(QUrl(u"v1/experiments/%1/%2"_q.arg(
		QString::fromLatin1(kExperiment),
		path)));
	const auto account = &ServerSignIn::For(_session);
	account->token(crl::guard(this, [=](
			std::optional<Feed::Token> token,
			bool fresh) {
		if (!token) {
			done(0, QByteArray());
			return;
		}
		account->post({
			.url = url,
			.method = "POST",
			.body = body,
			.token = token->token,
		}, crl::guard(this, [=](int status, QByteArray answer) {
			if (status == 401 && !fresh && !again) {
				account->forget();
				post(path, body, done, true);
			} else {
				done(status, answer);
			}
		}));
	}));
}

void Server::assignment(Fn<void(Assignment)> done, bool patient) {
	const auto language = Language();
	const auto now = crl::now();
	if (_known
		&& _known->language == language
		&& now - _known->at < kKeepAssignment) {
		done(_known->value);
		return;
	} else if (patient && _failedAt && now - _failedAt < kRetryForProfile) {
		done(std::nullopt);
		return;
	}
	_waiting.push_back(std::move(done));
	if (_waiting.size() > 1) {
		return;
	}
	const auto body = InviteAssignmentBody(language, AppVersion);
	post(u"assignment"_q, body, [=](int status, QByteArray answer) {
		const auto experiment = QJsonDocument::fromJson(
			answer).object().value(u"experiment"_q);
		const auto answered = (status == 200)
			&& (experiment.toString() == QLatin1String(kExperiment));
		auto value = answered
			? InviteAssignment::Decode(answer, _session->userId().bare)
			: std::nullopt;
		LOG(("Telenok Call: invitation rules, HTTP %1, %2.").arg(
			QString::number(status),
			(value
				? u"%1 rules"_q.arg(value->rules.size())
				: u"the usual sheet"_q)));
		if (answered) {
			_known = Known{ crl::now(), language, value };
			_failedAt = 0;
			flush();
		} else {
			_failedAt = crl::now();
		}
		for (const auto &callback : base::take(_waiting)) {
			callback(value);
		}
	});
}

QJsonArray Server::pending() const {
	return QJsonDocument::fromJson(
		_session->local().readPref<QByteArray>(kExposuresPref)).array();
}

void Server::writePending(const QJsonArray &list) {
	_session->local().writePref<QByteArray>(
		kExposuresPref,
		QJsonDocument(list).toJson(QJsonDocument::Compact));
}

void Server::expose(
		const InviteAssignment &assignment,
		const QString &event) {
	writePending(AppendInviteExposure(
		pending(),
		QUuid::createUuid().toString(QUuid::WithoutBraces),
		assignment.version,
		assignment.variant,
		event));
	flush();
}

void Server::flush() {
	const auto batch = InviteExposuresBatch(pending());
	if (_flushing || batch.isEmpty()) {
		return;
	}
	_flushing = true;
	const auto body = InviteExposuresBody(batch);
	post(u"exposures"_q, body, [=](int status, QByteArray) {
		_flushing = false;
		if (InviteExposuresSettled(status)) {
			writePending(WithoutInviteExposures(pending(), batch));
			flush();
		}
		// Else they wait for the next event or assignment.
	});
}

// ---- One call ----

struct Session {
	Session(not_null<UserData*> user, bool video, InvitePoint phase);

	[[nodiscard]] InviteHistory history() const;
	void writeHistory(const InviteHistory &history) const;
	void record(const QString &event) const;

	const not_null<UserData*> user;
	const base::weak_ptr<Main::Session> main;
	const QByteArray key;
	InviteMatcher matcher;
	std::optional<InviteAssignment> assignment;
	::Calls::Call *call = nullptr; // Only to compare.
	InvitePoint phase;
	const crl::time created = crl::now();
	QString error;
	QString refusal; // The reason not shown yet.
	bool started = false; // Not only a profile.
	bool waiting = true; // The server has not answered.
	bool usual = false; // The usual sheet was shown.
	bool connected = false;
	bool disconnected = false;
	bool terminating = false;
	bool released = false;
};

Session::Session(not_null<UserData*> user, bool video, InvitePoint phase)
: user(user)
, main(&user->session())
, key(InviteHistoryKey(
	user->session().userId().bare,
	peerToUser(user->id).bare))
, matcher(history().calls, video)
, phase(phase) {
}

InviteHistory Session::history() const {
	return InviteHistory::FromSerialized(
		user->session().local().readPref<QByteArray>(key.toStdString()));
}

void Session::writeHistory(const InviteHistory &history) const {
	user->session().local().writePref<QByteArray>(
		key.toStdString(),
		history.serialize());
}

void Session::record(const QString &event) const {
	if (main && assignment) {
		Server::For(&user->session()).expose(*assignment, event);
	}
}

// After any call, also an incoming one, when this device knows that the other
// side is without Telenok. A call that has connected says it may have it now.
void AddLineAfter(not_null<::Calls::Call*> call) {
	const auto user = call->user();
	const auto weak = base::make_weak(&user->session());
	const auto connected = std::make_shared<bool>(false);
	call->stateValue() | rpl::filter([](State now) {
		return (now == State::Established);
	}) | rpl::on_next([=] {
		*connected = true;
	}, call->lifetime());
	call->lifetime().add([=] {
		crl::on_main(weak, [=] {
			const auto key = InviteHistoryKey(
				weak->userId().bare,
				peerToUser(user->id).bare).toStdString();
			auto history = InviteHistory::FromSerialized(
				weak->local().readPref<QByteArray>(key));
			if (!history.withoutTelenok || Core::Quitting()) {
				return;
			} else if (*connected) {
				history.withoutTelenok = false;
				weak->local().writePref<QByteArray>(key, history.serialize());
				RemoveChatInviteLine(user);
			} else {
				AddChatInviteLine(user);
			}
		});
	});
}

class Timeline final : public base::has_weak_ptr {
public:
	using Call = ::Calls::Call;

	[[nodiscard]] static Timeline &Instance();

	void created(not_null<Call*> call, bool video);
	void reconnecting(not_null<Call*> call);
	[[nodiscard]] bool failed(
		not_null<Call*> call,
		const QString &error,
		const QString &reason);
	[[nodiscard]] Fn<void()> profile(not_null<UserData*> user);

private:
	using SessionPtr = std::shared_ptr<Session>;
	using Match = InviteMatcher::Match;

	Timeline();

	void begin(
		not_null<UserData*> user,
		bool video,
		InvitePoint point,
		Call *call = nullptr);
	void start(not_null<Call*> call, bool video);
	void state(not_null<Call*> call, State state, bool video);
	void released(not_null<Call*> call);
	void answered(
		const SessionPtr &session,
		std::optional<InviteAssignment> assignment);
	void settle(SessionPtr session);
	void terminate();
	void reset();
	void cancelPending();
	void dismissCard();

	void enter(InvitePoint point);
	void fire(InvitePoint point);
	void schedule(const SessionPtr &session, Match match);
	void present(const SessionPtr &session, const Match &match);
	void tapped(
		const SessionPtr &session,
		std::shared_ptr<Ui::Show> show,
		InviteAction action);

	[[nodiscard]] Session *find(not_null<Call*> call) const;

	SessionPtr _current;
	Fn<void()> _dismiss;
	base::Timer _pending;
	Fn<void()> _pendingShow;
	int _profile = 0;

};

Timeline::Timeline() : _pending([=] {
	if (const auto show = base::take(_pendingShow)) {
		show();
	}
}) {
}

Timeline &Timeline::Instance() {
	static const auto Result = new Timeline();
	return *Result;
}

Session *Timeline::find(not_null<Call*> call) const {
	return (_current && _current->main && _current->call == call)
		? _current.get()
		: nullptr;
}

void Timeline::created(not_null<Call*> call, bool video) {
	if (call->conferenceInvite()) {
		reset();
		return;
	}
	AddLineAfter(call);
	if (call->state() == State::WaitingUserConfirmation) {
		// The answer is here by the time the call is started.
		Server::For(&call->user()->session()).assignment([](auto&&) {});
		return;
	}
	reset();
	call->stateValue() | rpl::on_next([=](State now) {
		state(call, now, video);
	}, call->lifetime());
	call->lifetime().add([=] {
		released(call);
	});
}

void Timeline::state(not_null<Call*> call, State state, bool video) {
	const auto session = find(call);
	if (state == State::Requesting) {
		// The first time, or once more after the line was busy.
		if (!session || session->terminating) {
			start(call, video);
		}
		return;
	} else if (!session) {
		return;
	}
	switch (state) {
	case State::Ringing: enter(InvitePoint::Ringing); break;
	case State::Established:
		session->connected = true;
		enter(InvitePoint::Active);
		break;
	case State::FailedHangingUp:
	case State::Failed:
		session->disconnected = InviteConnectionFailed(session->error);
		terminate();
		break;
	case State::HangingUp:
	case State::Busy:
	case State::Ended:
	case State::EndedByOtherDevice: terminate(); break;
	case State::MigrationHangingUp: reset(); break; // It goes on with more.
	default: break;
	}
}

void Timeline::reconnecting(not_null<Call*> call) {
	const auto session = find(call);
	if (session && session->connected && !session->terminating) {
		enter(InvitePoint::Reconnecting);
	}
}

void Timeline::start(not_null<Call*> call, bool video) {
	const auto user = call->user();
	begin(user, video, InvitePoint::Press, call);
	const auto session = _current;
	if (!session) {
		return;
	}
	session->started = true;
	auto history = session->history();
	history.calls = std::min(history.calls + 1, 10'000);
	session->writeHistory(history);
	session->record(u"call"_q);
	enter(InvitePoint::Dialing);
}

void Timeline::begin(
		not_null<UserData*> user,
		bool video,
		InvitePoint point,
		Call *call) {
	reset();
	if (user->isSelf() || user->isBot() || user->isServiceUser()) {
		return;
	}
	const auto session = std::make_shared<Session>(user, video, point);
	session->call = call; // A known answer shows the card right here.
	_current = session;
	Server::For(&user->session()).assignment(crl::guard(this, [=](
			std::optional<InviteAssignment> assignment) {
		answered(session, std::move(assignment));
	}), (point == InvitePoint::Contact));
}

void Timeline::answered(
		const SessionPtr &session,
		std::optional<InviteAssignment> assignment) {
	if (_current != session || !session->main || !session->waiting) {
		return;
	}
	session->waiting = false;
	session->assignment = std::move(assignment);
	if (session->started) {
		session->record(u"call"_q);
	}
	if (session->terminating || !session->refusal.isEmpty()) {
		settle(session);
		return;
	}
	// The call may be dialing already: the press is not lost, but it is not
	// repeated after the connection.
	if (session->started
		&& !session->connected
		&& crl::now() - session->created < kPressWindow) {
		fire(InvitePoint::Press);
	}
	fire(session->phase);
}

bool Timeline::failed(
		not_null<Call*> call,
		const QString &error,
		const QString &reason) {
	const auto session = find(call);
	if (!session) {
		return false;
	}
	session->error = error;
	if (!InviteFitsError(error)) {
		return false;
	}
	auto history = session->history();
	history.withoutTelenok = true;
	session->writeHistory(history);
	if (reason.isEmpty()) {
		return false;
	}
	session->refusal = reason;
	settle(_current);
	return true;
}

void Timeline::released(not_null<Call*> call) {
	if (const auto session = find(call)) {
		session->released = true;
		session->call = nullptr;
		terminate();
		// The call and its window are being destroyed right now.
		crl::on_main(this, [=, now = _current] {
			if (_current == now) {
				settle(now);
			}
		});
	}
}

// Shows what was left until the answer: the reason of the refusal, then, when
// the call's window is closed, the card of its end.
void Timeline::settle(SessionPtr session) {
	if (!session->main || Core::Quitting()) {
		return;
	} else if (session->waiting) {
		base::call_delayed(kAnswerWait, this, [=] {
			if (_current == session && session->waiting) {
				session->waiting = false;
				settle(session);
			}
		});
		return;
	}
	if (!session->refusal.isEmpty()) {
		const auto reason = base::take(session->refusal);
		if (session->assignment) {
			ShowInviteReason(session->user, reason);
		} else {
			session->usual = true;
			OfferInvite(session->user, reason);
		}
	}
	if (!session->released) {
		return;
	}
	_current = nullptr;
	if (!session->assignment || session->usual) {
		return;
	}
	auto match = session->matcher.matchEnd(
		session->connected,
		session->disconnected,
		*session->assignment,
		session->history(),
		WallNow());
	if (match) {
		schedule(session, std::move(*match));
	}
}

void Timeline::terminate() {
	_current->terminating = true;
	cancelPending();
	dismissCard();
}

void Timeline::reset() {
	cancelPending();
	dismissCard();
	_profile = 0;
	const auto session = base::take(_current);
	if (session && session->main && !session->refusal.isEmpty()) {
		ShowInviteReason(session->user, session->refusal);
	}
}

void Timeline::cancelPending() {
	_pending.cancel();
	_pendingShow = nullptr;
}

void Timeline::dismissCard() {
	if (const auto dismiss = base::take(_dismiss)) {
		dismiss();
	}
}

void Timeline::enter(InvitePoint point) {
	if (_current->phase != point) {
		cancelPending();
		if (_current->connected) {
			dismissCard();
		}
		_current->phase = point;
	}
	fire(point);
}

void Timeline::fire(InvitePoint point) {
	const auto session = _current;
	if (!session || !session->assignment || session->terminating) {
		return;
	}
	auto match = session->matcher.match(
		point,
		*session->assignment,
		session->history(),
		WallNow());
	if (!match || (match->rule.showDelayMs && point != session->phase)) {
		return;
	}
	schedule(session, std::move(*match));
}

void Timeline::schedule(const SessionPtr &session, Match match) {
	cancelPending();
	if (const auto delay = match.rule.showDelayMs) {
		_pendingShow = [=] { present(session, match); };
		_pending.callOnce(delay);
	} else {
		present(session, match);
	}
}

void Timeline::present(const SessionPtr &session, const Match &match) {
	dismissCard();
	if (!session->main) {
		return;
	}
	const auto user = session->user;
	auto show = std::shared_ptr<Ui::Show>();
	if (session->call) {
		show = Core::App().calls().currentCallShow();
	}
	const auto overCall = (show != nullptr);
	if (!show) {
		const auto window = Core::App().windowFor(::Window::SeparateId(user));
		// Nobody sees a card of a window that is closed to the tray.
		if (window && window->widget()->isVisible()) {
			show = window->uiShow();
		}
	}
	auto dismiss = ShowInviteCard(match.rule, {
		.show = show,
		.overCall = overCall,
		.canSend = !session->matcher.sent(),
		.tapped = crl::guard(this, [=](InviteAction action) {
			tapped(session, show, action);
		}),
	});
	if (!dismiss) {
		return;
	}
	_dismiss = std::move(dismiss);
	if (match.rule.cooldownMs > 0) {
		auto history = session->history();
		history.remember(match.stamp, WallNow());
		session->writeHistory(history);
	}
	session->record(u"shown"_q);
}

void Timeline::tapped(
		const SessionPtr &session,
		std::shared_ptr<Ui::Show> show,
		InviteAction action) {
	_dismiss = nullptr;
	if (!session->main || !session->assignment) {
		return;
	}
	session->record(u"tap_"_q + InviteActionKey(action));

	const auto user = session->user;
	const auto link = session->assignment->link();
	const auto open = [&](const QString &url) {
		const auto window = Core::App().windowFor(::Window::SeparateId(user));
		if (!window) {
			return;
		}
		window->activate();
		UrlClickHandler::Open(url, QVariant::fromValue(ClickHandlerContext{
			.sessionWindow = base::make_weak(window->sessionController()),
		}));
	};
	switch (action) {
	case InviteAction::Send:
		if (session->matcher.takeSend()) {
			SendInvite(user, session->assignment->start, [=](bool sent) {
				if (sent) {
					session->record(u"sent"_q);
				}
			});
		}
		break;
	case InviteAction::Copy:
		QGuiApplication::clipboard()->setText(link);
		if (show && show->valid()) {
			show->showToast(tr::lng_username_copied(tr::now));
		}
		break;
	case InviteAction::Share:
		open(u"tg://msg_url?url="_q
			+ QString::fromLatin1(QUrl::toPercentEncoding(link)));
		break;
	case InviteAction::Open: open(link); break;
	case InviteAction::Close: break;
	}
}

Fn<void()> Timeline::profile(not_null<UserData*> user) {
	static auto Last = 0;
	if (Core::App().calls().currentCall() || (_current && _current->call)) {
		return [] {};
	}
	begin(user, false, InvitePoint::Contact);
	const auto id = ++Last;
	_profile = id;
	return crl::guard(this, [=] {
		if (_profile == id) {
			reset();
		}
	});
}

} // namespace

void InviteCallCreated(not_null<::Calls::Call*> call, bool video) {
	Timeline::Instance().created(call, video);
}

void InviteCallReconnecting(not_null<::Calls::Call*> call) {
	Timeline::Instance().reconnecting(call);
}

bool InviteCallFailed(
		not_null<::Calls::Call*> call,
		const QString &error,
		const QString &reason) {
	return Timeline::Instance().failed(call, error, reason);
}

Fn<void()> InviteProfileShown(not_null<UserData*> user) {
	return Timeline::Instance().profile(user);
}

} // namespace Telenok::Calls
