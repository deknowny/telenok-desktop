/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_bubble_tails.h"

#include "core/application.h"
#include "core/core_settings.h"
#include "telenok/telenok_look.h"

namespace Telenok {
namespace {

constexpr auto kPref = "telenok_bubble_tails";

// Read for every painted bubble, so the preference is looked up once.
[[nodiscard]] rpl::variable<bool> &Shown() {
	static auto result = rpl::variable<bool>(
		TelegramLook() || Core::App().settings().readPref<bool>(kPref));
	return result;
}

} // namespace

bool BubbleTails() {
	return Shown().current();
}

void SetBubbleTails(bool shown) {
	Core::App().settings().writePref<bool>(kPref, shown);
	Shown() = shown;
}

rpl::producer<bool> BubbleTailsChanges() {
	return Shown().changes();
}

} // namespace Telenok
