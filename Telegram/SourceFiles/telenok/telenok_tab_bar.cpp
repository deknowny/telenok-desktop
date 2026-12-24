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

[[nodiscard]] bool IsLight(const QColor &color) {
	return (0.299 * color.redF()
		+ 0.587 * color.greenF()
		+ 0.114 * color.blueF()) > 0.6;
}

[[nodiscard]] QColor WithAlpha(QColor color, float64 alpha) {
	color.setAlphaF(alpha);
	return color;
}

// Black at 4%, blur 20, one point down. That is five steps of 1/255 at the
// most, so each step is a shape of its own.
void PaintShadow(QPainter &p, QRect capsule) {
	const auto shift = style::ConvertScale(1);
	p.setPen(Qt::NoPen);
	p.setBrush(QColor(0, 0, 0, 1));
	for (const auto distance : { 3, 8, 14, 21, 33 }) {
		const auto extend = style::ConvertScale(distance);
		const auto rect = capsule.translated(0, shift).marginsAdded(
			{ extend, extend, extend, extend });
		const auto radius = rect.height() / 2.;
		p.drawRoundedRect(rect, radius, radius);
	}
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
		: (_mouse->height() + 2 * st::telenokTabBarMargin);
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

// As on the iPhone: when it is narrow the gaps close first, then the title
// gets smaller, then the selected tab shows its icon alone.
TabBar::Layout TabBar::computeLayout(int available) const {
	const auto inset = st::telenokTabBarInset;
	const auto key = st::telenokTabBarKey;
	const auto icon = st::telenokTabBarChats.width();
	const auto maxWidth = available - 2 * st::telenokTabBarMargin;

	auto result = Layout{ .font = st::telenokTabBarFont, .expanded = true };
	if (TabBarCalls()) {
		result.keys.push_back({ .tab = Tab::Calls });
	}
	result.keys.push_back({ .tab = Tab::Chats });
	result.keys.push_back({ .tab = Tab::Profile });

	const auto others = int(result.keys.size()) - 1;
	auto gap = int(st::telenokTabBarGap);
	auto selected = 0;
	const auto count = [&] {
		const auto lead = (key - icon) / 2 + st::telenokTabBarTextLeft;
		selected = !result.expanded
			? key
			: (lead
				+ icon
				+ st::telenokTabBarTextSkip
				+ result.font->width(chatsTitle())
				+ (_badge.isEmpty()
					? 0
					: (st::telenokTabBarBadgeSkip + badgeWidth()))
				+ lead);
		result.width = 2 * inset + selected + others * (key + gap);
	};
	count();
	if (result.width > maxWidth) {
		gap = 0;
		count();
	}
	while (result.width > maxWidth && result.expanded) {
		const auto size = result.font->size() - 1;
		if (size >= st::telenokTabBarFontMin) {
			result.font = style::font(
				size,
				result.font->flags(),
				result.font->family());
		} else {
			result.expanded = false;
		}
		count();
	}
	if (result.width > maxWidth) {
		return {};
	}
	auto left = int(inset);
	for (auto &one : result.keys) {
		const auto width = (one.tab == Tab::Chats) ? selected : key;
		one.rect = QRect(left, inset, width, key);
		left += width + gap;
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
	const auto height = st::telenokTabBarKey + 2 * st::telenokTabBarInset;
	const auto capsule = QRect(
		_area.x() + (_area.width() - _layout.width) / 2,
		_area.y() + _area.height() - st::telenokTabBarMargin - height,
		_layout.width,
		height);
	const auto extend = int(st::telenokTabBarShadow);
	_mouse->setGeometry(capsule);
	_plate->setGeometry(capsule.marginsAdded(
		{ extend, extend, extend, extend }));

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
	auto hq = PainterHighQualityEnabler(p);
	const auto extend = int(st::telenokTabBarShadow);
	const auto capsule = QRect(QPoint(), _mouse->size());
	p.translate(extend, extend);

	PaintShadow(p, capsule);

	// The iPhone's color of the pinned chats: the themes give it to the search
	// field here, and it differs from a chat under the mouse.
	const auto plate = st::filterInputInactiveBg->c;
	const auto light = IsLight(plate);
	const auto line = 1. / style::DevicePixelRatio();
	const auto rim = QRectF(capsule).marginsRemoved(
		{ line / 2., line / 2., line / 2., line / 2. });
	const auto radius = rim.height() / 2.;
	p.setPen(Qt::NoPen);
	p.setBrush(plate);
	p.drawRoundedRect(capsule, capsule.height() / 2., capsule.height() / 2.);
	p.setPen(QPen(
		light ? WithAlpha(Qt::black, 0.06) : WithAlpha(Qt::white, 0.07),
		line));
	p.setBrush(Qt::NoBrush);
	p.drawRoundedRect(rim, radius, radius);

	const auto accent = st::windowActiveTextFg->c;
	for (const auto &key : _layout.keys) {
		switch (key.tab) {
		case Tab::Calls: {
			const auto &icon = st::telenokTabBarCalls;
			p.setOpacity(_calls->isOver() ? 1. : 0.85);
			icon.paintInCenter(p, key.rect, st::windowFg->c);
			p.setOpacity(1.);
		} break;
		case Tab::Chats: {
			p.setPen(Qt::NoPen);
			p.setBrush(WithAlpha(accent, light ? 0.10 : 0.14));
			const auto round = key.rect.height() / 2.;
			p.drawRoundedRect(key.rect, round, round);
			paintChats(p, key.rect, accent);
		} break;
		case Tab::Profile:
			_controller->session().user()->paintUserpic(
				p,
				_userpic,
				key.rect.x(),
				key.rect.y(),
				key.rect.width(),
				true);
			break;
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
	const auto &font = _layout.font;
	auto left = rect.x()
		+ (rect.height() - icon.width()) / 2
		+ st::telenokTabBarTextLeft;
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
	left += font->width(title) + st::telenokTabBarBadgeSkip;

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
	// As on iPhone: always the accent, also when all the chats are muted, and
	// the count reads on it by its lightness.
	const auto accent = st::windowActiveTextFg->c;
	const auto light = (0.299 * accent.redF()
		+ 0.587 * accent.greenF()
		+ 0.114 * accent.blueF()) > 0.6;
	const auto &font = st::telenokTabBarBadgeFont;
	const auto radius = rect.height() / 2.;
	p.setPen(Qt::NoPen);
	p.setBrush(accent);
	p.drawRoundedRect(rect, radius, radius);
	p.setFont(font);
	p.setPen(light ? Qt::black : Qt::white);
	p.drawText(rect, _badge, style::al_center);
}

} // namespace Telenok
