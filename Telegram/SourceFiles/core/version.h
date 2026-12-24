/*
This file is part of Telegram Desktop,
the official desktop application for the Telegram messaging service.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/const_string.h"

#define TDESKTOP_REQUESTED_ALPHA_VERSION (0ULL)

#ifdef TDESKTOP_ALLOW_CLOSED_ALPHA
#define TDESKTOP_ALPHA_VERSION TDESKTOP_REQUESTED_ALPHA_VERSION
#else // TDESKTOP_ALLOW_CLOSED_ALPHA
#define TDESKTOP_ALPHA_VERSION (0ULL)
#endif // TDESKTOP_ALLOW_CLOSED_ALPHA

// used in Updater.cpp and Setup.iss for Windows
constexpr auto AppId = "{AE7958A1-F883-4B41-8C34-35B08DEF37FE}"_cs; // Telenok: not the Telegram Desktop installer id.
constexpr auto AppNameOld = "Telegram Win (Unofficial)"_cs;
constexpr auto AppName = "Telenok"_cs;
constexpr auto AppFile = "Telenok"_cs;
constexpr auto AppVersion = 7004007;
constexpr auto AppVersionStr = "7.4.7";
// Telenok release version, shown to people. AppVersion above stays the
// upstream base: local data migrations and the version sent to Telegram
// servers depend on it.
constexpr auto TelenokVersion = 1000; // 0.1.0 as in AppVersion, updates compare it: raise both.
constexpr auto TelenokVersionStr = "0.1.0";
constexpr auto AppBetaVersion = false;
constexpr auto AppAlphaVersion = TDESKTOP_ALPHA_VERSION;
