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
#include "window/themes/window_theme.h"
#include "window/themes/window_themes_embedded.h"

namespace Telenok {
namespace {

// The cloud theme has only a file for iOS, so Desktop has its own, made by
// .github/scripts/telenok-rum-highlight.py with the same colors.
constexpr auto kTheme = ":/gui/rum-highlight.tdesktop-theme"_cs;
constexpr auto kDayTheme = ":/gui/rum-highlight-day.tdesktop-theme"_cs;

// The app is as installed: its stock look, day or night after the system.
[[nodiscard]] bool NothingChosen() {
	using namespace Window::Theme;

	const auto background = Background();
	const auto &object = background->themeObject();
	const auto &settings = Core::App().settings();
	const auto night = IsNightMode();
	const auto type = night ? EmbeddedType::Night : EmbeddedType::Default;
	return !Data::details::IsUninitializedWallPaper(background->paper())
		&& !background->editingTheme()
		&& !object.cloud.id
		&& (object.pathAbsolute == (night ? NightThemePath() : QString()))
		&& !IsNonDefaultBackground()
		&& !settings.themesAccentColors().get(type)
		&& settings.systemDarkModeEnabled()
		&& (!night || settings.systemDarkMode().value_or(false));
}

} // namespace

void PutOnFirstTheme() {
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
		Core::App().settings().setSystemDarkModeEnabled(true);
	}
	Core::App().saveSettingsDelayed();
}

} // namespace Telenok
