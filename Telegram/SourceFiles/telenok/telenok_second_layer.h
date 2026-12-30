/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

// Telegram does not answer directly, and servers other than its own wait for
// the person's word: the box that asks for it, over the sign in and the chats.
void StartSecondLayer();
void FinishSecondLayer();

// The same over the chats, not in the first seconds after the start.
[[nodiscard]] bool SecondLayerNoticeNeeded();
[[nodiscard]] rpl::producer<bool> SecondLayerNoticeNeededValue();

// A box closed without an answer comes back: a code was asked for or typed,
// or the notice over the chats was pressed.
void AskSecondLayerAgain();

} // namespace Telenok
