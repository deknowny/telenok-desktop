/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

class UserData;

// «Invite to Telenok» after an outgoing call the other side's app could not
// take, as on iOS and Android. The link goes to the chat only when the person
// presses the button, nothing is sent by itself (OD-399).
namespace Telenok::Calls {

// The server's texts of the sheet, asked for without the account's token at
// most once in five minutes. The last good ones are kept.
void RefreshInviteCopy();

struct ChatLineRules;
[[nodiscard]] ChatLineRules CurrentChatLineRules(uint64 accountId);

// The usual sheet: `reason` with the invitation. When it is shown and when the
// server's rules are in its place: telenok_call_invite_timeline.h.
void OfferInvite(not_null<UserData*> user, const QString &reason);
void ShowInviteReason(not_null<UserData*> user, const QString &reason);

// Only from the person's press. `start` of an experiment's assignment goes to
// the bot; `done` is called when it was sent or not.
void SendInvite(
	not_null<UserData*> user,
	const QString &start = QString(),
	Fn<void(bool sent)> done = nullptr);

// The same sheet without a call, for the CI screenshots: the button only
// closes it.
void ShowInviteDemo();

} // namespace Telenok::Calls
