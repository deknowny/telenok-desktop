/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

class UserData;

// «<Name> isn't on Telenok yet» in the chat after a call with a person known
// to be without Telenok, as on iOS and Android. The line is only here: the
// person sees nothing until «Invite to Telenok» under it is pressed. It is
// kept until the app is closed or a call with the person connects, the chat
// has one at most.
namespace Telenok::Calls {

void AddChatInviteLine(not_null<UserData*> user);
void RemoveChatInviteLine(not_null<UserData*> user);

} // namespace Telenok::Calls
