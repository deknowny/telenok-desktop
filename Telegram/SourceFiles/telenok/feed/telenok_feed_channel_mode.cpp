/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_channel_mode.h"

#include "data/data_channel.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_data.h"
#include "telenok/feed/telenok_feed_shown.h"

namespace Telenok::Feed {

std::vector<ChannelModeAction> ChannelModeActions(
		not_null<ChannelData*> channel) {
	if (!Available()) {
		return {};
	}
	const auto now = Subscriptions::For(&channel->session())->mode(channel);
	const auto action = [&](QString text, ChannelMode mode) {
		const auto chosen = (now == mode);
		return ChannelModeAction{
			.text = std::move(text),
			.handler = [=] {
				Subscriptions::For(&channel->session())->setMode(
					channel,
					chosen ? ChannelMode::Auto : mode);
			},
			.chosen = chosen,
			.show = (mode == ChannelMode::All),
		};
	};
	return {
		action(
			tr::lng_telenok_feed_channel_show(tr::now),
			ChannelMode::All),
		action(
			tr::lng_telenok_feed_channel_hide(tr::now),
			ChannelMode::Hidden),
	};
}

} // namespace Telenok::Feed
