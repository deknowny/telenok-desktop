/*
This file is part of Telegram Desktop,
the official desktop application for the Telegram messaging service.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "platform/platform_specific.h"
#include "base/platform/base_platform_url_scheme.h"
#include "platform/mac/specific_mac_p.h"

namespace Platform {

inline bool AutostartSupported() {
	return false;
}

inline void AutostartRequestStateFromSystem(Fn<void(bool)> callback) {
}

inline bool TrayIconSupported() {
	return true;
}

inline bool SkipTaskbarSupported() {
	return false;
}

[[nodiscard]] bool HasTouchBar();

void ActivateThisProcess();

inline uint64 ActivationWindowId(not_null<QWidget*> window) {
	return 1;
}

inline void ActivateOtherProcess(uint64 processId, uint64 windowId) {
}

inline bool WaitForProcessExit(uint64 processId, crl::time timeout) {
	return true;
}

inline QString ApplicationIconName() {
	return {};
}

inline QString ExecutablePathForShortcuts() {
	return cExeDir() + cExeName();
}

namespace ThirdParty {

inline void start() {
}

} // namespace ThirdParty

// Telenok: not checked here yet, the app becomes the one for the links.
[[nodiscard]] inline bool OpenedByAnotherApp(
		const base::Platform::UrlSchemeDescriptor &descriptor) {
	return false;
}
inline void OfferForLinks(
		const base::Platform::UrlSchemeDescriptor &descriptor) {
}

} // namespace Platform

inline void psCheckLocalSocket(const QString &serverName) {
	QFile address(serverName);
	if (address.exists()) {
		address.remove();
	}
}

QString psAppDataPath();
void psSendToMenu(bool send, bool silent = false);

int psCleanup();
int psFixPrevious();

void psDownloadPathEnableAccess();
QByteArray psDownloadPathBookmark(const QString &path);
