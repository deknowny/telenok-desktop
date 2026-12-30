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
#include "telenok/telenok_look.h"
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
		TelegramLook()
			|| Core::App().settings().readPref<bool>(kTelegramBarPref));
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
, _plate(std::make_unique<Ui::RpWidget>(parent.get()))
, _mouse(std::make_unique<Ui::RpWidget>(parent.get())) {
	_plate->setAttribute(Qt::WA_TransparentForMouseEvents);
	_plate->hide();
	_mouse->hide();

	const auto add = [&](Fn<void()> callback) {
		const auto result = Ui::CreateChild<Ui::AbstractButton>(_mouse.get());
		result->setClickedCallback(std::move(callback));
		result->events() | rpl::on_next([=](not_null<QEvent*> e) {
			if (e->type() == QEvent::Enter || e->type() == QEvent::Leave) {
				_plate->update();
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
	}, _mouse->lifetime());

	const auto session = &controller->session();
	session->data().unreadBadgeChanges() | rpl::on_next([=] {
		refreshBadge();
		relayout();
	}, _mouse->lifetime());

	rpl::merge(
		session->changes().peerUpdates(
			session->user(),
			(Data::PeerUpdate::Flag::Photo
				| Data::PeerUpdate::Flag::Name)
		) | rpl::to_empty,
		session->downloaderTaskFinished(),
		style::PaletteChanged()
	) | rpl::on_next([=] {
		_plate->update();
	}, _plate->lifetime());

	_plate->paintOn([=](QPainter &p) {
		paint(p);
	});
}

TabBar::~TabBar() = default;

void TabBar::raise() {
	_plate->raise();
	_mouse->raise();
}

int TabBar::place(QRect area, bool shown) {
	_area = area;
	_shown = shown;
	relayout();
	return _mouse->isHidden()
		? 0
		: (_mouse->height()
			+ st::telenokTabBarMargin.y()
			+ st::telenokTabBarSkip);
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

int TabBar::badgeWidth() const {
	return std::max(
		int(st::telenokTabBarBadgeHeight),
		(st::telenokTabBarBadgeFont->width(_badge)
			+ 2 * st::telenokTabBarBadgePadding));
}

// The selected tab is as wide as its name, the others share the rest. When
// it is narrow the selected one shows its icon alone.
TabBar::Layout TabBar::computeLayout(int available) const {
	const auto inset = int(st::telenokTabBarInset);
	const auto key = int(st::telenokTabBarKey);
	const auto width = std::min(
		available - 2 * st::telenokTabBarMargin.x(),
		int(st::telenokTabBarMaxWidth));

	auto result = Layout{ .expanded = true };
	if (TabBarCalls()) {
		result.keys.push_back({ .tab = Tab::Calls });
	}
	result.keys.push_back({ .tab = Tab::Chats });
	result.keys.push_back({ .tab = Tab::Profile });

	const auto count = int(result.keys.size());
	const auto inner = width - 2 * inset;
	if (inner < count * key) {
		return {};
	}
	auto selected = st::telenokTabBarTextLeft
		+ st::telenokTabBarChats.width()
		+ st::telenokTabBarTextSkip
		+ st::semiboldFont->width(chatsTitle())
		+ (_badge.isEmpty()
			? 0
			: (st::telenokTabBarTextSkip + badgeWidth()))
		+ st::telenokTabBarTextRight;
	if (inner < selected + (count - 1) * key) {
		result.expanded = false;
		selected = inner / count;
	}
	result.width = width;
	const auto height = st::telenokTabBarHeight - 2 * inset;
	auto left = inset;
	auto others = count - 1;
	auto rest = inner - selected;
	for (auto &one : result.keys) {
		const auto chats = (one.tab == Tab::Chats);
		const auto size = chats ? selected : (rest / others);
		one.rect = QRect(left, inset, size, height);
		left += size;
		if (!chats) {
			rest -= size;
			--others;
		}
	}
	return result;
}

void TabBar::relayout() {
	_layout = _shown ? computeLayout(_area.width()) : Layout();
	if (_layout.keys.empty()) {
		_plate->hide();
		_mouse->hide();
		return;
	}
	const auto height = int(st::telenokTabBarHeight);
	const auto full = height + st::telenokTabBarMargin.y();
	_mouse->setGeometry(
		_area.x() + (_area.width() - _layout.width) / 2,
		_area.y() + _area.height() - full,
		_layout.width,
		height);
	_plate->setGeometry(
		_area.x(),
		_area.y() + _area.height() - full,
		_area.width(),
		full);

	_calls->setVisible(_layout.keys.front().tab == Tab::Calls);
	for (const auto &key : _layout.keys) {
		const auto button = (key.tab == Tab::Calls)
			? _calls
			: (key.tab == Tab::Chats)
			? _chats
			: _profile;
		button->setGeometry(key.rect);
	}
	_plate->show();
	_mouse->show();
	_plate->update();
}

void TabBar::paint(QPainter &p) {
	if (_layout.keys.empty()) {
		return;
	}
	// The chats go under the bar, nothing is seen below it.
	const auto capsule = QRect(_mouse->pos() - _plate->pos(), _mouse->size());
	const auto middle = capsule.y() + capsule.height() / 2;
	p.fillRect(
		0,
		middle,
		_plate->width(),
		_plate->height() - middle,
		st::dialogsBg);

	auto hq = PainterHighQualityEnabler(p);
	const auto accent = st::windowActiveTextFg->c;
	p.setPen(Qt::NoPen);
	p.setBrush(st::filterInputInactiveBg);
	const auto radius = capsule.height() / 2.;
	p.drawRoundedRect(capsule, radius, radius);

	p.translate(capsule.topLeft());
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
		case Tab::Chats: {
			p.setPen(Qt::NoPen);
			p.setBrush(WithAlpha(accent, _chats->isOver() ? 0.16 : 0.11));
			const auto round = key.rect.height() / 2.;
			p.drawRoundedRect(key.rect, round, round);
			paintChats(p, key.rect, accent);
		} break;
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

void TabBar::paintChats(QPainter &p, QRect rect, QColor accent) {
	const auto &icon = st::telenokTabBarChats;
	if (!_layout.expanded) {
		icon.paintInCenter(p, rect, accent);
		if (!_badge.isEmpty()) {
			const auto width = badgeWidth();
			const auto shift = st::telenokTabBarBadgeShift;
			paintBadge(p, QRect(
				rect.x() + rect.width() - width + shift.x(),
				rect.y() + shift.y(),
				width,
				st::telenokTabBarBadgeHeight));
		}
		return;
	}
	const auto &font = st::semiboldFont;
	auto left = rect.x() + st::telenokTabBarTextLeft;
	icon.paint(
		p,
		left,
		rect.y() + (rect.height() - icon.height()) / 2,
		_plate->width(),
		accent);
	left += icon.width() + st::telenokTabBarTextSkip;

	const auto title = chatsTitle();
	p.setFont(font);
	p.setPen(accent);
	p.drawText(
		left,
		rect.y() + (rect.height() - font->height) / 2 + font->ascent,
		title);
	left += font->width(title) + st::telenokTabBarTextSkip;

	if (!_badge.isEmpty()) {
		const auto height = int(st::telenokTabBarBadgeHeight);
		paintBadge(p, QRect(
			left,
			rect.y() + (rect.height() - height) / 2,
			badgeWidth(),
			height));
	}
}

void TabBar::paintBadge(QPainter &p, QRect rect) {
	const auto radius = rect.height() / 2.;
	p.setPen(Qt::NoPen);
	p.setBrush(st::dialogsUnreadBg);
	p.drawRoundedRect(rect, radius, radius);
	p.setFont(st::telenokTabBarBadgeFont);
	p.setPen(st::dialogsUnreadFg);
	p.drawText(rect, _badge, style::al_center);
}

} // namespace Telenok
