/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

// Message bubbles have no tail until the person asks for it, as on iOS.
[[nodiscard]] bool BubbleTails();
void SetBubbleTails(bool shown);
[[nodiscard]] rpl::producer<bool> BubbleTailsChanges();

} // namespace Telenok
