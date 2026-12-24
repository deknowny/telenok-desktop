/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Ui {
class Show;
} // namespace Ui

namespace Telenok::Calls {

enum class InviteAction;
struct InviteRule;

struct InviteCardArgs {
	std::shared_ptr<Ui::Show> show;
	bool overCall = false; // In the call's window, always dark.
	bool canSend = true;
	Fn<void(InviteAction)> tapped; // Once at most; the card is gone then.
};

// The card of a server's rule: `sheet` is a box, `banner` a notice at the top.
// Returns what takes it away without a press; null when it was not shown.
[[nodiscard]] Fn<void()> ShowInviteCard(
	const InviteRule &rule,
	InviteCardArgs &&args);

} // namespace Telenok::Calls
