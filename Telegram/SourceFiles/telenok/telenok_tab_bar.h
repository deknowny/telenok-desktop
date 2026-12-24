/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "ui/style/style_core.h"
#include "ui/userpic_view.h"

namespace Ui {
class AbstractButton;
class RpWidget;
} // namespace Ui

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok {

// Settings: no bar of ours under the chats, as in Telegram. Off by default.
[[nodiscard]] bool TelegramTabBar();
void SetTelegramTabBar(bool value);
[[nodiscard]] rpl::producer<bool> TelegramTabBarValue();

// Settings: the calls in the bar. On by default.
[[nodiscard]] bool TabBarCalls();
void SetTabBarCalls(bool shown);
[[nodiscard]] rpl::producer<bool> TabBarCallsValue();

// The line under the chats list: calls, chats, the account.
class TabBar final {
public:
	TabBar(
		not_null<Ui::RpWidget*> parent,
		not_null<Window::SessionController*> controller,
		Fn<void()> showChats);
	~TabBar();

	// Takes the bottom of the area and returns the height taken, zero if the
	// bar is hidden or the area is too narrow for it.
	int place(QRect area, bool shown);
	void raise();

private:
	enum class Tab {
		Calls,
		Chats,
		Profile,
	};
	struct Key {
		Tab tab = Tab::Calls;
		QRect rect;
	};
	struct Layout {
		std::vector<Key> keys;
		QRect pill;
		bool title = false;
		bool badge = false;
	};

	[[nodiscard]] Layout computeLayout(int width) const;
	[[nodiscard]] QString chatsTitle() const;
	void refreshBadge();
	void relayout();
	void paint(QPainter &p);
	void paintChats(QPainter &p);

	const not_null<Window::SessionController*> _controller;

	const std::unique_ptr<Ui::RpWidget> _bar;
	Ui::AbstractButton *_calls = nullptr;
	Ui::AbstractButton *_chats = nullptr;
	Ui::AbstractButton *_profile = nullptr;

	QRect _area;
	bool _shown = false;
	Layout _layout;
	QString _badge;
	Ui::PeerUserpicView _userpic;

};

} // namespace Telenok
