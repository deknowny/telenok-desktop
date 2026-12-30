/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_chat_invite_line.h"

#include "base/unixtime.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/history_item_helpers.h"
#include "history/view/history_view_element.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/calls/telenok_call_invite.h"
#include "telenok/calls/telenok_call_invite_copy.h"
#include "telenok/calls/telenok_call_invite_rules.h"
#include "ui/basic_click_handlers.h"
#include "ui/text/text_utilities.h"

namespace Telenok::Calls {
namespace {

using Lines = base::flat_map<UserId, MsgId>;

[[nodiscard]] Lines &LinesOf(not_null<Main::Session*> session) {
	static auto Map = base::flat_map<not_null<Main::Session*>, Lines>();
	const auto i = Map.find(session);
	if (i != end(Map)) {
		return i->second;
	}
	session->lifetime().add([=] {
		Map.remove(session);
	});
	return Map.emplace(session, Lines()).first->second;
}

[[nodiscard]] std::string DateKey(not_null<UserData*> user) {
	return "telenok_chat_line_" + InviteHistoryKey(
		user->session().userId().bare,
		peerToUser(user->id).bare).toStdString();
}

// Only what is loaded: with fewer messages known the line just waits.
[[nodiscard]] int MessagesAfter(
		not_null<History*> history,
		TimeId date,
		int enough) {
	auto result = 0;
	for (const auto &block : history->blocks | ranges::views::reverse) {
		for (const auto &view : block->messages | ranges::views::reverse) {
			const auto item = view->data();
			if (!item->isRegular()) {
				continue;
			} else if (item->date() < date || ++result >= enough) {
				return result;
			}
		}
	}
	return result;
}

[[nodiscard]] ClickHandlerPtr InviteHandler(not_null<UserData*> user) {
	const auto sending = std::make_shared<bool>(false);
	const auto weak = base::make_weak(&user->session());
	return std::make_shared<LambdaClickHandler>([=] {
		if (!weak || std::exchange(*sending, true)) {
			return;
		}
		SendInvite(user, QString(), [=](bool) { *sending = false; });
	});
}

} // namespace

void AddChatInviteLine(not_null<UserData*> user) {
	if (user->isSelf() || user->isBot() || user->isServiceUser()) {
		return;
	}
	const auto session = &user->session();
	const auto history = user->owner().history(user);
	const auto rules = CurrentChatLineRules(session->userId().bare);
	const auto now = base::unixtime::now();
	const auto key = DateKey(user);
	const auto previous = session->local().readPref<QByteArray>(
		key).toInt();
	if (!rules.due(
			now,
			previous,
			(previous
				? MessagesAfter(history, previous, rules.everyMessages)
				: 0))) {
		return;
	}

	RemoveChatInviteLine(user);

	const auto russian = InviteInRussian(Lang::Id());
	auto message = PreparedServiceText();
	message.text.append(ChatLineText(
		russian,
		user->firstName.isEmpty() ? user->name() : user->firstName));
	message.text.append('\n').append(
		tr::link(tr::underline(ChatLineButton(russian)), 1));
	message.links.push_back(InviteHandler(user));

	const auto id = user->owner().nextLocalMessageId();
	history->addNewLocalMessage(history->makeMessage(HistoryItemCommonFields{
		.id = id,
		.flags = (MessageFlag::HistoryEntry
			| MessageFlag::Local
			| MessageFlag::HasFromId
			| MessageFlag::Silent),
		// From the person it would make them online here.
		.from = session->userPeerId(),
		.date = now,
	}, std::move(message)));
	LinesOf(session).emplace(peerToUser(user->id), id);
	session->local().writePref<QByteArray>(key, QByteArray::number(now));
}

void RemoveChatInviteLine(not_null<UserData*> user) {
	auto &lines = LinesOf(&user->session());
	const auto i = lines.find(peerToUser(user->id));
	if (i == end(lines)) {
		return;
	}
	const auto id = i->second;
	lines.erase(i);
	if (const auto old = user->owner().message(user->id, id)) {
		old->destroy();
	}
}

} // namespace Telenok::Calls
