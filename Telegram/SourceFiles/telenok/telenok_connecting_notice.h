/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Main {
class Session;
} // namespace Main

namespace Ui {
class RpWidget;
} // namespace Ui

namespace Telenok {

// «Telenok is butting through» over the chats, as on iOS and Android: shown
// after two seconds without a connection, for a second at least, and not when
// the computer has no network at all.
[[nodiscard]] rpl::producer<bool> ConnectingNoticeShown(
	not_null<Main::Session*> session);

[[nodiscard]] not_null<Ui::RpWidget*> CreateConnectingNoticeIcon(
	not_null<Ui::RpWidget*> parent);

} // namespace Telenok
