/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_invite.h"

#include "apiwrap.h"
#include "base/call_delayed.h"
#include "base/random.h"
#include "boxes/abstract_box.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/calls/telenok_call_invite_copy.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_link.h"
#include "ui/boxes/confirm_box.h"
#include "window/window_controller.h"

#include <QtCore/QCoreApplication>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Calls {
namespace {

constexpr auto kCopyPref = "telenok_call_invite_copy";
constexpr auto kCopyEach = crl::time(300'000);
constexpr auto kSendTimeout = crl::time(15'000);
constexpr auto kResultId = "telenok-app-invite-v1";

// @telenokapp: a look-alike username never gets the invitation.
constexpr auto kBotUsername = "telenokapp";
constexpr auto kBotId = uint64(9051442554);

void Show(not_null<UserData*> user, object_ptr<Ui::BoxContent> box) {
	if (const auto window = Core::App().windowFor(
			::Window::SeparateId(user))) {
		window->show(std::move(box));
	} else {
		Ui::show(std::move(box));
	}
}

[[nodiscard]] InviteCopy CurrentCopy(uint64 accountId) {
	const auto language = Lang::Id();
	const auto kept = InviteCopies::Parse(
		Core::App().settings().readPref<QByteArray>(kCopyPref));
	auto copy = kept ? kept->copy(accountId, language) : std::nullopt;
	return copy
		? std::move(*copy)
		: InviteCopy::Bundled(InviteInRussian(language));
}

[[nodiscard]] object_ptr<Ui::BoxContent> InviteBox(
		const InviteCopy &copy,
		const QString &reason,
		Fn<void()> send) {
	return Ui::MakeConfirmBox({
		.text = reason + u"\n\n"_q + copy.body(),
		.confirmed = [=](Fn<void()> close) {
			close();
			send();
		},
		.confirmText = copy.primaryButton,
		.cancelText = copy.secondaryButton,
		.title = copy.title,
	});
}

} // namespace

ChatLineRules CurrentChatLineRules(uint64 accountId) {
	const auto kept = InviteCopies::Parse(
		Core::App().settings().readPref<QByteArray>(kCopyPref));
	return kept ? kept->chatLine(accountId) : ChatLineRules();
}

void RefreshInviteCopy() {
	static auto Asked = crl::time(0);
	static const auto Network = new QNetworkAccessManager(
		QCoreApplication::instance());
	const auto server = Feed::ServerUrl();
	const auto now = crl::now();
	if (!server || (Asked && now - Asked < kCopyEach)) {
		return;
	}
	Asked = now;
	auto request = QNetworkRequest(
		server->resolved(QUrl(u"v1/call-invite-copy/drawer"_q)));
	request.setTransferTimeout(Feed::kRequestTimeoutMs);
	request.setRawHeader("Accept", "application/json");
	const auto reply = Network->get(request);
	QObject::connect(reply, &QNetworkReply::finished, reply, [=] {
		reply->deleteLater();
		const auto status = reply->attribute(
			QNetworkRequest::HttpStatusCodeAttribute).toInt();
		const auto body = reply->read(InviteCopies::kMaxBytes + 1);
		const auto fresh = (status == 200)
			? InviteCopies::Parse(body)
			: std::nullopt;
		const auto kept = InviteCopies::Parse(
			Core::App().settings().readPref<QByteArray>(kCopyPref));
		if (fresh && (!kept || fresh->version() > kept->version())) {
			Core::App().settings().writePref<QByteArray>(kCopyPref, body);
		}
	});
}

void SendInvite(
		not_null<UserData*> user,
		const QString &start,
		Fn<void(bool sent)> done) {
	const auto session = &user->session();
	const auto api = &session->api();
	const auto over = std::make_shared<bool>(false);
	const auto finish = [=](bool sent) {
		if (std::exchange(*over, true)) {
			return;
		}
		LOG(("Telenok Call: invitation %1.").arg(sent ? "sent" : "failed"));
		if (!sent) {
			Show(user, Ui::MakeInformBox(
				InviteFailed(InviteInRussian(Lang::Id()))));
		}
		if (done) {
			done(sent);
		}
	};
	const auto fail = [=] {
		finish(false);
	};
	base::call_delayed(kSendTimeout, session, fail);

	const auto send = [=](uint64 queryId) {
		using Flag = MTPmessages_SendInlineBotResult::Flag;
		api->request(MTPmessages_SendInlineBotResult(
			MTP_flags(Flag(0)),
			user->input(),
			MTPInputReplyTo(),
			MTP_long(base::RandomValue<uint64>()),
			MTP_long(queryId),
			MTP_string(kResultId),
			MTPint(), // schedule_date
			MTPInputPeer(), // send_as
			MTPInputQuickReplyShortcut(),
			MTPlong() // allow_paid_stars
		)).done([=](const MTPUpdates &result) {
			session->api().applyUpdates(result);
			finish(true);
		}).fail(fail).send();
	};
	const auto ask = [=](not_null<UserData*> bot) {
		api->request(MTPmessages_GetInlineBotResults(
			MTP_flags(0),
			bot->inputUser(),
			user->input(),
			MTPInputGeoPoint(),
			MTP_string(InviteQuery(InviteInRussian(Lang::Id()), start)),
			MTP_string()
		)).done([=](const MTPmessages_BotResults &result) {
			const auto &data = result.data();
			const auto found = ranges::any_of(data.vresults().v, [](
					const MTPBotInlineResult &item) {
				return item.match([](const auto &data) {
					return qs(data.vid()) == QLatin1String(kResultId);
				});
			});
			if (*over) {
				return; // The person was told that it was not sent.
			} else if (found) {
				send(data.vquery_id().v);
			} else {
				fail();
			}
		}).fail(fail).send();
	};
	api->request(MTPcontacts_ResolveUsername(
		MTP_flags(0),
		MTP_string(kBotUsername),
		MTP_string()
	)).done([=](const MTPcontacts_ResolvedPeer &result) {
		const auto &data = result.data();
		session->data().processUsers(data.vusers());
		session->data().processChats(data.vchats());
		const auto peer = session->data().peerLoaded(
			peerFromMTP(data.vpeer()));
		const auto bot = peer ? peer->asUser() : nullptr;
		if (*over) {
			return;
		} else if (bot
			&& bot->isBot()
			&& peerToUser(bot->id).bare == kBotId) {
			ask(bot);
		} else {
			fail();
		}
	}).fail(fail).send();
}

void OfferInvite(not_null<UserData*> user, const QString &reason) {
	const auto copy = CurrentCopy(user->session().userId().bare);
	const auto weak = base::make_weak(&user->session());
	Show(user, InviteBox(copy, reason, [=] {
		if (weak) {
			SendInvite(user);
		}
	}));
}

void ShowInviteReason(not_null<UserData*> user, const QString &reason) {
	Show(user, Ui::MakeInformBox(reason));
}

void ShowInviteDemo() {
	Ui::show(InviteBox(
		InviteCopy::Bundled(InviteInRussian(Lang::Id())),
		tr::lng_call_error_outdated(tr::now, lt_user, u"Anna"_q),
		[] {}));
}

} // namespace Telenok::Calls
