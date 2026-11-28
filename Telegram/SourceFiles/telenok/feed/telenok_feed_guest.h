/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/object_ptr.h"
#include "ui/rp_widget.h"

namespace Telenok::Feed {

struct GuestCallbacks {
	Fn<void()> phone;
	Fn<void()> qr;
	Fn<void()> settings;
};

// Before login (owner, hub 13903): the feed is open without an account —
// on the left a log-in card instead of the chat list («Войдите, чтобы
// видеть свои чаты», by phone or by QR), on the right the server's guest
// feed drawn from its data. «Подписаться», comments and reactions ask to
// log in next to the place clicked; the feed keeps its place.
[[nodiscard]] object_ptr<Ui::RpWidget> CreateGuestScreen(
	not_null<QWidget*> parent,
	GuestCallbacks callbacks);

} // namespace Telenok::Feed
