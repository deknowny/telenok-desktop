/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

class ChannelData;

namespace Telenok::Feed {

struct ChannelModeAction {
	QString text;
	Fn<void()> handler;
	bool chosen = false;
	bool show = false; // «Показывать», not «Не показывать».
};

// «Показывать в ленте» and «Не показывать в ленте» of a followed channel, for
// the post's menu and the channel's profile. The chosen one, picked again,
// gives the channel back to the feed's own filter. None while the feed is not
// shown on Desktop (telenok_feed_shown.h).
[[nodiscard]] std::vector<ChannelModeAction> ChannelModeActions(
	not_null<ChannelData*> channel);

} // namespace Telenok::Feed
