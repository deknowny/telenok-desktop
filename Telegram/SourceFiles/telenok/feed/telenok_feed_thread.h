/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/object_ptr.h"
#include "telenok/feed/telenok_feed_card.h"
#include "ui/rp_widget.h"

class QNetworkAccessManager;

namespace Telenok::Feed {

// Telenok's own thread of a server post on the guest's screen and in the
// demo (with an account comments are Telegram's own, OD-340): the post
// on top, the comments as a tree with the commenters' photos, the field
// when the server lets the reader write. A comment's menu: «Ответить»,
// «Удалить» (one's own), «Скрыть» (the post's author), «Пожаловаться».
struct ThreadDescriptor {
	CardData card;
	QString postId;
	std::optional<CommentsPage> page; // Known already (the demo).
	Fn<void()> back;
};

[[nodiscard]] object_ptr<Ui::RpWidget> CreateThreadScreen(
	not_null<QWidget*> parent,
	not_null<QNetworkAccessManager*> network,
	ThreadDescriptor descriptor);

} // namespace Telenok::Feed
