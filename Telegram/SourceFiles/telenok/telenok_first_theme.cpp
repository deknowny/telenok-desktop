/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_first_theme.h"

#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_wall_paper.h"
#include "main/main_account.h"
#include "main/main_domain.h"
#include "storage/localstorage.h"
#include "telenok/telenok_look.h"
#include "window/themes/window_theme.h"
#include "window/themes/window_themes_embedded.h"

namespace Telenok {
namespace {

// The cloud theme has only a file for iOS, so Desktop has its own, made by
// .github/scripts/telenok-rum-highlight.py with the same colors.
constexpr auto kTheme = ":/gui/rum-highlight.tdesktop-theme"_cs;
constexpr auto kDayTheme = ":/gui/rum-highlight-day.tdesktop-theme"_cs;
constexpr auto kDarkFirstPref = "telenok_dark_first";

// Our themes are on since before the first sign-in, day or night after the
// system. Off again after the sign-in.
constexpr auto kEntrancePref = "telenok_entrance_theme";

// Whether the night follows the system, for each of the two looks.
constexpr auto kSystemDarkPref = "telenok_system_dark";
constexpr auto kSystemDarkTelegramPref = "telenok_system_dark_telegram";
constexpr auto kNightPref = "telenok_night";
constexpr auto kNightTelegramPref = "telenok_night_telegram";

[[nodiscard]] QString OurPath(bool night) {
	return night ? kTheme.utf16() : kDayTheme.utf16();
}

// The app is as installed: its stock look or the one of the entrance, day or
// night after the system. The stock one after our first theme is a choice.
[[nodiscard]] bool NothingChosen() {
	using namespace Window::Theme;

	const auto background = Background();
	const auto &object = background->themeObject();
	auto &settings = Core::App().settings();
	const auto night = IsNightMode();
	const auto type = night ? EmbeddedType::Night : EmbeddedType::Default;
	const auto entrance = settings.readPref<bool>(kEntrancePref);
	const auto path = entrance
		? OurPath(night)
		: night
		? NightThemePath()
		: QString();
	return (entrance || !settings.readPref<bool>(kDarkFirstPref))
		&& !Data::details::IsUninitializedWallPaper(background->paper())
		&& !background->editingTheme()
		&& !object.cloud.id
		&& (object.pathAbsolute == path)
		&& !IsNonDefaultBackground()
		&& !settings.themesAccentColors().get(type)
		&& settings.systemDarkModeEnabled()
		&& (!night || settings.systemDarkMode().value_or(false));
}

// The one of the current mode, day or night.
void ChangeCurrentTheme(bool telegram) {
	using namespace Window::Theme;

	const auto background = Background();
	const auto object = background->themeObject();
	const auto night = IsNightMode();
	const auto ours = night ? kTheme.utf16() : kDayTheme.utf16();
	const auto stock = night ? NightThemePath() : QString();
	if (object.cloud.id
		|| object.pathAbsolute != (telegram ? ours : stock)) {
		return;
	}
	const auto type = night ? EmbeddedType::Night : EmbeddedType::Default;
	if (!telegram && Core::App().settings().themesAccentColors().get(type)) {
		return;
	}
	const auto paper = background->paper();
	const auto tile = background->tile();
	const auto keepPaper = IsNonDefaultBackground();
	auto image = keepPaper ? background->originalImage() : QImage();
	ApplyDefaultWithPath(telegram ? stock : ours);
	KeepApplied();
	if (keepPaper) {
		background->set(paper, std::move(image));
		background->setTile(tile);
	}
}

} // namespace

void ChangeLookTheme(bool telegram) {
	using namespace Window::Theme;

	if (Background()->editingTheme()) {
		return;
	}
	auto &settings = Core::App().settings();
	const auto system = settings.systemDarkModeEnabled();
	const auto night = IsNightMode();
	const auto untouched = settings.readPref<bool>(kDarkFirstPref)
		&& night
		&& (Background()->themeObject().pathAbsolute == kTheme.utf16());
	settings.setSystemDarkModeEnabled(false);
	ChangeCurrentTheme(telegram);
	Local::sync(); // The other theme is read from the disk.
	ToggleNightMode();
	KeepApplied();
	ChangeCurrentTheme(telegram);
	Local::sync();
	ToggleNightMode();
	KeepApplied();

	// Each look gets back what was chosen in it. Telegram follows the system
	// at first, and here it was our first theme that has turned that off.
	settings.writePref<bool>(
		telegram ? kSystemDarkPref : kSystemDarkTelegramPref,
		system);
	settings.writePref<bool>(
		telegram ? kNightPref : kNightTelegramPref,
		night);
	const auto follow = settings.readPref<bool>(
		telegram ? kSystemDarkTelegramPref : kSystemDarkPref,
		telegram ? (system || untouched) : system);
	const auto wanted = settings.readPref<bool>(
		telegram ? kNightTelegramPref : kNightPref,
		night);
	if (!follow && wanted != IsNightMode()) {
		Local::sync();
		ToggleNightMode();
		KeepApplied();
	}
	settings.setSystemDarkModeEnabled(follow);
}

void PutOnEntranceTheme() {
	using namespace Window::Theme;

	auto &settings = Core::App().settings();
	const auto &accounts = Core::App().domain().accounts();
	if (TelegramLook()
		|| settings.readPref<bool>(kEntrancePref)
		|| (accounts.size() > 1)
		|| ranges::any_of(accounts, [](const auto &one) {
			return one.account->sessionExists();
		})
		|| !NothingChosen()) {
		return;
	}
	const auto night = IsNightMode();

	// The night can't be toggled while it follows the system.
	settings.setSystemDarkModeEnabled(false);
	ToggleNightMode(OurPath(!night));
	KeepApplied();
	ToggleNightMode(OurPath(night));
	KeepApplied();
	if (IsNightMode() == night
		&& Background()->themeObject().pathAbsolute == OurPath(night)) {
		settings.writePref<bool>(kEntrancePref, true);
	} else {
		LOG(("Theme Error: could not put on the theme of the entrance."));
	}
	settings.setSystemDarkModeEnabled(true);
	Core::App().saveSettingsDelayed();
}

void PutOnFirstTheme() {
	if (TelegramLook()) {
		return;
	}
	using namespace Window::Theme;

	for (const auto &[index, account] : Core::App().domain().accounts()) {
		if (account->sessionExists()) {
			return;
		}
	}
	if (!NothingChosen()) {
		return;
	}
	const auto path = kTheme.utf16();

	// The dark one is always the first, so it doesn't follow the system.
	Core::App().settings().setSystemDarkModeEnabled(false);
	Core::App().settings().writePref<bool>(kDarkFirstPref, true);
	Core::App().settings().writePref<bool>(kEntrancePref, false);

	// The day one is kept for the time the night mode is turned off.
	if (IsNightMode()) {
		ToggleNightMode(kDayTheme.utf16());
	} else {
		ApplyDefaultWithPath(kDayTheme.utf16());
	}
	KeepApplied();
	ToggleNightMode(path);
	KeepApplied();
	if (Background()->themeObject().pathAbsolute != path) {
		LOG(("Theme Error: could not put on '%1'.").arg(path));
		Core::App().settings().writePref<bool>(kDarkFirstPref, false);
		Core::App().settings().setSystemDarkModeEnabled(true);
	}
	Core::App().saveSettingsDelayed();
}

} // namespace Telenok
