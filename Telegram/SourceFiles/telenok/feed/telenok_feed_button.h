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

namespace Telenok::Feed {

// The round «Лента» button at the bottom left of the chat list (owner
// Q-442): opens the feed on the right, where a chat's history goes. While
// the feed is shown it is filled with the accent and leads back; otherwise
// a dot says the person's channels have posts newer than the last visit.
void SetupFeedButton(
	not_null<Ui::RpWidget*> dialogs,
	not_null<Window::SessionController*> controller);

// The feed section is on screen in this window.
void SetFeedShown(
	not_null<Window::SessionController*> controller,
	bool shown);
[[nodiscard]] rpl::producer<bool> FeedShownValue(
	not_null<Window::SessionController*> controller);

} // namespace Telenok::Feed
