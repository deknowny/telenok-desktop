/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Ui {
class RpWidget;
} // namespace Ui

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok {

// «New Message» in the header of the chats list: a new chat, group, channel.
[[nodiscard]] not_null<Ui::RpWidget*> CreateComposeButton(
	not_null<QWidget*> parent,
	not_null<Window::SessionController*> controller);

} // namespace Telenok
