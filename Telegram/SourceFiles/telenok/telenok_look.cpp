/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_look.h"

#include "core/application.h"
#include "core/core_settings.h"
#include "telenok/telenok_first_theme.h"

namespace Telenok {
namespace {

constexpr auto kPref = "telenok_telegram_look";

} // namespace

bool TelegramLook() {
	// The measures are put in place once, so the rest is of the same look.
	static const auto result = Core::App().settings().readPref<bool>(kPref);
	return result;
}

bool TelegramLookChosen() {
	return Core::App().settings().readPref<bool>(kPref);
}

void SetTelegramLook(bool value) {
	[[maybe_unused]] const auto current = TelegramLook();
	Core::App().settings().writePref<bool>(kPref, value);
	ChangeLookTheme(value);
}

} // namespace Telenok
