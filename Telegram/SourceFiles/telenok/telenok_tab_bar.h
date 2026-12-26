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

// The capsule over the bottom of the chats list: calls, chats, the account.
class TabBar final {
public:
	TabBar(
		not_null<Ui::RpWidget*> parent,
		not_null<Window::SessionController*> controller,
		Fn<void()> showChats);
	~TabBar();

	// Returns the height the list should leave free under its last chat,
	// zero if the bar is hidden or the area is too narrow for it.
	int place(QRect area, bool shown);
	void raise();

	// How much the list goes out under the bar, from 0 to 1.
	void setFade(float64 value);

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
		int width = 0;
		bool expanded = false;
	};

	[[nodiscard]] Layout computeLayout(int available) const;
	[[nodiscard]] QString chatsTitle() const;
	[[nodiscard]] int badgeWidth() const;
	void refreshBadge();
	void relayout();
	void prepareShadow(QSize capsule, QColor color, bool light);
	void paint(QPainter &p);
	void paintChats(QPainter &p, QRect rect, QColor accent);
	void paintBadge(QPainter &p, QRect rect);

	const not_null<Window::SessionController*> _controller;

	// Paints the end of the list, the capsule and its shadow and is
	// transparent for the mouse.
	const std::unique_ptr<Ui::RpWidget> _plate;
	// Takes the mouse exactly over the capsule, passes the wheel to the list.
	const std::unique_ptr<Ui::RpWidget> _mouse;
	Ui::AbstractButton *_calls = nullptr;
	Ui::AbstractButton *_chats = nullptr;
	Ui::AbstractButton *_profile = nullptr;

	QRect _area;
	bool _shown = false;
	Layout _layout;
	QString _badge;
	float64 _fade = 0.;
	QImage _shadow;
	QSize _shadowSize;
	QColor _shadowColor;
	Ui::PeerUserpicView _userpic;

};

} // namespace Telenok
