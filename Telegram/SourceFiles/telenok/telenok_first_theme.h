/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Telenok {

// Before the first sign-in on this computer our colors are on already, day or
// night after the system. The same rules: what somebody chose here stays.
// Call before the first screen is created.
void PutOnEntranceTheme();

// The first sign-in on this computer puts on «Rum Highlight»,
// day and night. A theme somebody chose here stays: the app keeps
// it when the last account logs out, so nothing else is to be remembered.
// Call before the session is created.
void PutOnFirstTheme();

// Our themes, day and night, become the stock ones or the other way round.
void ChangeLookTheme(bool telegram);

} // namespace Telenok
