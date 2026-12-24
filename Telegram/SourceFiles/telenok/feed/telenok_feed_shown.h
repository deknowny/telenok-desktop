/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/feed/telenok_feed_demo.h"

namespace Telenok::Feed {

// The one switch of the feed on Desktop. The first version has none (owner,
// hub 27125): no button, no menu item, no guest feed before login, and the
// feed's server is not asked for posts. The code stays, the screenshots' demo
// (TELENOK_FEED_DEMO) still shows it.
inline constexpr auto kFeedOnDesktop = false;

[[nodiscard]] inline bool Available() {
	return kFeedOnDesktop || Demo::Enabled();
}

} // namespace Telenok::Feed
