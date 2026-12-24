/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

class UserData;

namespace Calls {
class Call;
} // namespace Calls

// The server's rules of the call invitation along one outgoing call, as iOS's
// TelenokInviteTimeline and Android's CallInviteTimeline. The points:
// - contact: a person's profile was opened (not the side column, which goes
//   along with the chats by itself);
// - press, dialing: the call was started in its window, the kind is chosen;
// - ringing, active, reconnecting: the call's states;
// - disconnected, missed, ended: the call is over and its window is closed.
// Without an assignment, or with one the app does not fully understand, the
// sheet after a refused call stays as it was. The person of the control group
// must not see that sheet, so a refusal waits up to two seconds for an answer
// that is on its way. A press sends at most one invitation in a call (OD-399).
// The server is told its own variant and what was shown and pressed, never
// whom the call was to.
namespace Telenok::Calls {

// For every call right after it was created or confirmed.
void InviteCallCreated(not_null<::Calls::Call*> call, bool video);
void InviteCallReconnecting(not_null<::Calls::Call*> call);

// The call has failed. True: `reason` is or will be shown from here, with the
// invitation when it fits; false: the caller shows it.
[[nodiscard]] bool InviteCallFailed(
	not_null<::Calls::Call*> call,
	const QString &error,
	const QString &reason);

// Returns what to call when the profile is closed.
[[nodiscard]] Fn<void()> InviteProfileShown(not_null<UserData*> user);

} // namespace Telenok::Calls
