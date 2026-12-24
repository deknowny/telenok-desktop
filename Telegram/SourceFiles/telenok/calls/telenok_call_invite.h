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

// Shows `reason` with the invitation. False: it does not fit this call and
// the caller shows the reason itself.
[[nodiscard]] bool OfferInvite(
	not_null<UserData*> user,
	bool outgoing,
	const QString &error,
	const QString &reason);

// The same sheet without a call, for the CI screenshots: the button only
// closes it.
void ShowInviteDemo();

} // namespace Telenok::Calls
