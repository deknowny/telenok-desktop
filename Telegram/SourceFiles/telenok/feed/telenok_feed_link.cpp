/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_link.h"

#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_channel.h"
#include "data/data_session.h"
#include "dialogs/dialogs_indexed_list.h"
#include "dialogs/dialogs_main_list.h"
#include "dialogs/dialogs_row.h"
#include "history/history.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_api.h"

namespace Telenok::Feed {
namespace {

constexpr auto kServerPref = "telenok_feed_server";

} // namespace

std::vector<not_null<ChannelData*>> FollowedChannels(
		not_null<Main::Session*> session,
		int limit) {
	auto result = std::vector<not_null<ChannelData*>>();
	for (const auto &row : session->data().chatsList()->indexed()->all()) {
		const auto history = row->history();
		const auto channel = history ? history->peer->asBroadcast() : nullptr;
		if (channel && channel->amIn()) {
			result.push_back(channel);
			if (int(result.size()) >= limit) {
				break;
			}
		}
	}
	return result;
}

void ForgetServerData(not_null<Main::Session*> session) {
	// Written by the builds before OD-340: what waited for the server (the
	// reader's signals), the token and the profile.
	const auto keys = {
		"telenok_feed_token",
		"telenok_feed_outbox",
		"telenok_feed_posts",
		"telenok_feed_visuality",
		"telenok_feed_visuality_choice",
		"telenok_feed_interests",
		"telenok_feed_seen_top",
		"telenok_feed_tab",
	};
	for (const auto key : keys) {
		session->local().clearPref(key);
	}
}

std::optional<QUrl> ServerUrl() {
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kServerPref,
		"-"_q);
	const auto value = QString::fromUtf8(stored).trimmed();
	if (stored == "-" || LegacyServers().contains(value)) {
		return DefaultServer();
	}
	const auto url = QUrl(value);
	if (value.isEmpty()
		|| !url.isValid()
		|| (url.scheme() != u"http"_q && url.scheme() != u"https"_q)
		|| url.host().isEmpty()) {
		return std::nullopt;
	}
	return url;
}

QString ServerAddress() {
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kServerPref,
		"-"_q);
	const auto value = QString::fromUtf8(stored).trimmed();
	return (stored == "-" || LegacyServers().contains(value))
		? DefaultServer().toString()
		: value;
}

void SetServerAddress(const QString &address) {
	const auto value = address.trimmed();
	if (value == DefaultServer().toString() || LegacyServers().contains(value)) {
		Core::App().settings().clearPref(kServerPref);
	} else {
		Core::App().settings().writePref<QByteArray>(
			kServerPref,
			value.toUtf8());
	}
}

} // namespace Telenok::Feed
