/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

// Settings: the app looks as Telegram Desktop: its measures, themes and
// messages, no bar of ours. Off by default, changes with a restart.
[[nodiscard]] bool TelegramLook();

// Keeps the choice for the next start and changes the theme, if that is ours
// or the stock one. A theme or a wallpaper somebody has chosen stays.
void SetTelegramLook(bool value);

// What the next start will be: the restart may be put off.
[[nodiscard]] bool TelegramLookChosen();

// Call right after the styles are started.
void PutStockMeasures();

} // namespace Telenok
