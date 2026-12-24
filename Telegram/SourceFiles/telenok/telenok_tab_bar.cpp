/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_tab_bar.h"

#include "calls/calls_box_controller.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "data/data_changes.h"
#include "data/data_session.h"
#include "data/data_user.h"
#include "lang/lang_keys.h"
#include "lang/lang_tag.h"
#include "main/main_session.h"
#include "ui/abstract_button.h"
#include "ui/painter.h"
#include "ui/rp_widget.h"
#include "window/window_session_controller.h"
#include "styles/style_dialogs.h"
#include "styles/style_telenok_tab_bar.h"
#include "styles/style_widgets.h"

namespace Telenok {
namespace {

constexpr auto kTelegramBarPref = "telenok_telegram_tab_bar";
constexpr auto kCallsHiddenPref = "telenok_tab_bar_calls_hidden";

[[nodiscard]] rpl::variable<bool> &TelegramBarVariable() {
	static auto result = rpl::variable<bool>(
		Core::App().settings().readPref<bool>(kTelegramBarPref));
	return result;
}

[[nodiscard]] rpl::variable<bool> &CallsVariable() {
	static auto result = rpl::variable<bool>(
		!Core::App().settings().readPref<bool>(kCallsHiddenPref));
	return result;
}

[[nodiscard]] QColor WithAlpha(QColor color, float64 alpha) {
	color.setAlphaF(alpha);
	return color;
}

} // namespace

bool TelegramTabBar() {
	return TelegramBarVariable().current();
}

void SetTelegramTabBar(bool value) {
	Core::App().settings().writePref<bool>(kTelegramBarPref, value);
	TelegramBarVariable() = value;
}

rpl::producer<bool> TelegramTabBarValue() {
	return TelegramBarVariable().value();
}

bool TabBarCalls() {
	return CallsVariable().current();
}

void SetTabBarCalls(bool shown) {
	Core::App().settings().writePref<bool>(kCallsHiddenPref, !shown);
	CallsVariable() = shown;
}

rpl::producer<bool> TabBarCallsValue() {
	return CallsVariable().value();
}

TabBar::TabBar(
	not_null<Ui::RpWidget*> parent,
	not_null<Window::SessionController*> controller,
	Fn<void()> showChats)
: _controller(controller)
, _bar(std::make_unique<Ui::RpWidget>(parent.get())) {
	_bar->hide();

	const auto add = [&](Fn<void()> callback) {
		const auto result = Ui::CreateChild<Ui::AbstractButton>(_bar.get());
		result->setClickedCallback(std::move(callback));
		result->events() | rpl::on_next([=](not_null<QEvent*> e) {
			if (e->type() == QEvent::Enter || e->type() == QEvent::Leave) {
				_bar->update();
			}
		}, result->lifetime());
		return result;
	};
	_calls = add([=] { ::Calls::ShowCallsBox(controller); });
	_chats = add(std::move(showChats));
	_profile = add([=] { controller->showSettings(); });

	rpl::combine(
		tr::lng_menu_calls(),
		tr::lng_telenok_tab_chats(),
		tr::lng_telenok_tab_profile()
	) | rpl::on_next([=](
			const QString &calls,
			const QString &chats,
			const QString &profile) {
		_calls->setAccessibleName(calls);
		_chats->setAccessibleName(chats);
		_profile->setAccessibleName(profile);
		refreshBadge();
		relayout();
	}, _bar->lifetime());

	const auto session = &controller->session();
	session->data().unreadBadgeChanges() | rpl::on_next([=] {
		refreshBadge();
		relayout();
	}, _bar->lifetime());

	rpl::merge(
		session->changes().peerUpdates(
			session->user(),
			(Data::PeerUpdate::Flag::Photo
				| Data::PeerUpdate::Flag::Name)
		) | rpl::to_empty,
		session->downloaderTaskFinished(),
		style::PaletteChanged()
	) | rpl::on_next([=] {
		_bar->update();
	}, _bar->lifetime());

	_bar->paintOn([=](QPainter &p) {
		paint(p);
	});
}

TabBar::~TabBar() = default;

void TabBar::raise() {
	_bar->raise();
}

int TabBar::place(QRect area, bool shown) {
	_area = area;
	_shown = shown;
	relayout();
	return _bar->isHidden() ? 0 : _bar->height();
}

void TabBar::refreshBadge() {
	const auto owner = &_controller->session().data();
	const auto count = owner->unreadBadge();
	_badge = (count > 0) ? Lang::FormatCountToShort(count).string : QString();
	_chats->setAccessibleDescription((count > 0)
		? tr::lng_jump_unread_count(tr::now, lt_count, count)
		: QString());
}

QString TabBar::chatsTitle() const {
	return tr::lng_telenok_tab_chats(tr::now);
}

// When it is narrow the count goes first, then the title.
TabBar::Layout TabBar::computeLayout(int width) const {
	auto tabs = std::vector<Tab>();
	if (TabBarCalls()) {
		tabs.push_back(Tab::Calls);
	}
	tabs.push_back(Tab::Chats);
	tabs.push_back(Tab::Profile);

	const auto count = int(tabs.size());
	if (width < count * st::telenokTabBarMinKey) {
		return {};
	}
	auto result = Layout{ .title = true, .badge = !_badge.isEmpty() };
	const auto full = int(st::telenokTabBarHeight);
	for (auto i = 0; i != count; ++i) {
		const auto left = (width * i) / count;
		const auto till = (width * (i + 1)) / count;
		result.keys.push_back({ tabs[i], QRect(left, 0, till - left, full) });
	}
	const auto &key = result.keys[count - 2].rect;
	const auto &font = st::semiboldFont;
	const auto pill = [&] {
		return 2 * st::telenokTabBarPillPadding
			+ st::telenokTabBarChats.width()
			+ (result.title
				? (st::telenokTabBarTextSkip + font->width(chatsTitle()))
				: 0)
			+ (result.badge
				? (st::telenokTabBarBadgeSkip
					+ st::normalFont->width(_badge))
				: 0);
	};
	if (pill() > key.width()) {
		result.badge = false;
	}
	if (pill() > key.width()) {
		result.title = false;
	}
	const auto taken = std::min(pill(), key.width());
	result.pill = QRect(
		key.x() + (key.width() - taken) / 2,
		(full - st::telenokTabBarPill) / 2,
		taken,
		st::telenokTabBarPill);
	return result;
}

void TabBar::relayout() {
	_layout = _shown ? computeLayout(_area.width()) : Layout();
	if (_layout.keys.empty()) {
		_bar->hide();
		return;
	}
	const auto height = int(st::telenokTabBarHeight);
	_bar->setGeometry(
		_area.x(),
		_area.y() + _area.height() - height,
		_area.width(),
		height);

	_calls->setVisible(_layout.keys.front().tab == Tab::Calls);
	for (const auto &key : _layout.keys) {
		const auto button = (key.tab == Tab::Calls)
			? _calls
			: (key.tab == Tab::Chats)
			? _chats
			: _profile;
		button->setGeometry(key.rect);
	}
	_bar->show();
	_bar->update();
}

void TabBar::paint(QPainter &p) {
	if (_layout.keys.empty()) {
		return;
	}
	p.fillRect(_bar->rect(), st::dialogsBg);
	p.fillRect(0, 0, _bar->width(), st::lineWidth, st::shadowFg);

	auto hq = PainterHighQualityEnabler(p);
	for (const auto &key : _layout.keys) {
		switch (key.tab) {
		case Tab::Calls:
			st::telenokTabBarCalls.paintInCenter(
				p,
				key.rect,
				(_calls->isOver()
					? st::dialogsMenuIconFgOver
					: st::dialogsMenuIconFg)->c);
			break;
		case Tab::Chats:
			paintChats(p);
			break;
		case Tab::Profile: {
			const auto size = int(st::telenokTabBarUserpic);
			_controller->session().user()->paintUserpic(
				p,
				_userpic,
				key.rect.x() + (key.rect.width() - size) / 2,
				key.rect.y() + (key.rect.height() - size) / 2,
				size,
				true);
		} break;
		}
	}
}

void TabBar::paintChats(QPainter &p) {
	const auto pill = _layout.pill;
	const auto accent = st::windowActiveTextFg->c;
	const auto radius = float64(st::telenokTabBarPillRadius);
	p.setPen(Qt::NoPen);
	p.setBrush(WithAlpha(accent, _chats->isOver() ? 0.2 : 0.15));
	p.drawRoundedRect(pill, radius, radius);

	const auto &icon = st::telenokTabBarChats;
	auto left = _layout.title
		? (pill.x() + st::telenokTabBarPillPadding)
		: (pill.x() + (pill.width() - icon.width()) / 2);
	icon.paint(
		p,
		left,
		pill.y() + (pill.height() - icon.height()) / 2,
		_bar->width(),
		accent);
	left += icon.width();

	const auto text = [&](const style::font &font, const QString &value) {
		p.setFont(font);
		p.drawText(
			left,
			pill.y() + (pill.height() - font->height) / 2 + font->ascent,
			value);
		left += font->width(value);
	};
	if (_layout.title) {
		left += st::telenokTabBarTextSkip;
		p.setPen(st::windowBoldFg);
		text(st::semiboldFont, chatsTitle());
	}
	if (_layout.badge) {
		left += st::telenokTabBarBadgeSkip;
		p.setPen(st::windowSubTextFg);
		text(st::normalFont, _badge);
	} else if (!_badge.isEmpty()) {
		// No place for the count, only a sign that there is something.
		const auto size = int(st::telenokTabBarBadge);
		const auto shift = st::telenokTabBarBadgeShift;
		p.setPen(Qt::NoPen);
		p.setBrush(accent);
		p.drawEllipse(
			pill.x() + pill.width() - size + shift.x(),
			pill.y() + shift.y(),
			size,
			size);
	}
}

} // namespace Telenok
