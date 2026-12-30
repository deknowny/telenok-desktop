/*
This file is part of Telegram Desktop,
the official desktop application for the Telegram messaging service.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "platform/platform_specific.h"
#include "base/platform/base_platform_url_scheme.h"

#include <windows.h>

namespace Platform {

inline bool CheckAppTranslocation() {
	return true;
}

inline void IgnoreApplicationActivationRightNow() {
}

inline rpl::producer<bool> ApplicationHiddenValue() {
	return rpl::single(false);
}

inline int64 ClipboardChangeCount() {
	return 0;
}

inline bool TrayIconSupported() {
	return true;
}

inline bool SkipTaskbarSupported() {
	return true;
}

inline bool PreventsQuit(Core::QuitReason reason) {
	return false;
}

inline void ActivateThisProcess() {
}

// 1 - secondary, 2 - primary.
void SetWindowPriority(not_null<QWidget*> window, uint32 priority);

[[nodiscard]] uint64 ActivationWindowId(not_null<QWidget*> window);

// Activate window with windowId (if found) or the largest priority.
void ActivateOtherProcess(uint64 processId, uint64 windowId);

[[nodiscard]] bool WaitForProcessExit(uint64 processId, crl::time timeout);

inline bool LocalSocketPeerAllowed(qintptr) {
	return true;
}

inline QString ApplicationIconName() {
	return {};
}

inline QString ExecutablePathForShortcuts() {
	return cExeDir() + cExeName();
}

namespace ThirdParty {

void start();

} // namespace ThirdParty

// Telenok: is it another app that opens such links now.
[[nodiscard]] bool OpenedByAnotherApp(
	const base::Platform::UrlSchemeDescriptor &descriptor);
// Lets a person choose the app for them in the system's settings.
void OfferForLinks(
	const base::Platform::UrlSchemeDescriptor &descriptor);

} // namespace Platform

inline void psCheckLocalSocket(const QString &) {
}

QString psAppDataPath();
void psSendToMenu(bool send, bool silent = false);

int psCleanup();
int psFixPrevious();

inline QByteArray psDownloadPathBookmark(const QString &path) {
	return QByteArray();
}
inline void psDownloadPathEnableAccess() {
}
