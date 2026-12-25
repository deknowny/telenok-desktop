/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_card.h"

// A demo of the feed for the CI screenshots: the very posts of iOS's
// offline debug account (TelenokDebugFeedAccount, the stand's «привет!!»
// and its thread), the same set as Android's FeedDemo, so the clients can
// be compared on the same data. No server, no account, nobody's data.
// On only with TELENOK_FEED_DEMO in the environment.
namespace Telenok::Feed::Demo {

[[nodiscard]] bool Enabled();
// TELENOK_FEED_DEMO_TAB: 0 «Новое», 1 «Подписки», 2 «Мои».
[[nodiscard]] int StartTab();
// TELENOK_FEED_DEMO_THREAD: the first post's thread opens at start.
[[nodiscard]] bool StartThread();
// TELENOK_FEED_DEMO_EXTRA: «Новое» starts with posts the debug account has
// none of (an album, a link preview, a long text).
[[nodiscard]] bool Extra();
// TELENOK_FEED_DEMO_INVITE: the invitation after a call opens at start.
[[nodiscard]] bool CallInvite();
// TELENOK_FEED_DEMO_LICENSES: the list of licenses opens at start, and the
// texts of the library with this name over it, if there is one.
[[nodiscard]] std::optional<QString> Licenses();

// «Новое»: people's posts first (as iOS places them), then the channels'.
[[nodiscard]] std::vector<PersonPost> New();
[[nodiscard]] std::vector<PersonPost> Following();
[[nodiscard]] std::vector<PersonPost> Mine();
[[nodiscard]] std::optional<CommentsPage> Thread(const QString &postId);

// The card of a demo post: its pictures drawn here.
[[nodiscard]] CardData Card(const PersonPost &post);

} // namespace Telenok::Feed::Demo
