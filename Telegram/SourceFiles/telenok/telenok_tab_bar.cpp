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

[[nodiscard]] bool IsLight(const QColor &color) {
	return (0.299 * color.redF()
		+ 0.587 * color.greenF()
		+ 0.114 * color.blueF()) > 0.6;
}

[[nodiscard]] QColor WithAlpha(QColor color, float64 alpha) {
	color.setAlphaF(alpha);
	return color;
}

// A soft shadow of the background's own color: its hue is kept, so it is
// neither black nor grey.
[[nodiscard]] QColor ShadowColor(QColor bg, QColor accent, bool light) {
	const auto hue = (bg.hslHue() >= 0) ? bg.hslHue() : accent.hslHue();
	return light
		? QColor::fromHsl(std::max(hue, 0), 72, 95)
		: QColor::fromHsl(std::max(hue, 0), 72, 12);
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
		: (_mouse->height() + st::telenokTabBarMargin.y());
}

void TabBar::setFade(float64 value) {
	if (_fade != value) {
		_fade = value;
		_plate->update();
	}
}

void TabBar::refreshBadge() {
	const auto owner = &_controller->session().data();
	const auto count = owner->unreadBadge();
	_badge = (count > 0) ? Lang::FormatCountToShort(count).string : QString();
	_chats->setAccessibleDescription((count > 0)
		? tr::lng_jump_unread_count(tr::now, lt_count, count)
		: QString());
}

int TabBar::badgeWidth() const {
	return std::max(
		int(st::telenokTabBarBadgeHeight),
		(st::telenokTabBarBadgeFont->width(_badge)
			+ 2 * st::telenokTabBarBadgePadding));
}

// The selected tab has room for its name, the others share the rest. Neither
// the name nor the counter changes a width. In a narrow bar all are equal.
TabBar::Layout TabBar::computeLayout(int available) const {
	const auto inset = int(st::telenokTabBarInset);
	const auto width = std::min(
		available - 2 * st::telenokTabBarMargin.x(),
		int(st::telenokTabBarMaxWidth));

	auto result = Layout();
	if (TabBarCalls()) {
		result.keys.push_back({ .tab = Tab::Calls });
	}
	result.keys.push_back({ .tab = Tab::Chats });
	result.keys.push_back({ .tab = Tab::Profile });

	const auto count = int(result.keys.size());
	const auto inner = width - 2 * inset;
	if (inner < count * st::telenokTabBarKey) {
		return {};
	}
	result.width = width;
	result.expanded = (width >= st::telenokTabBarNarrow);
	const auto height = st::telenokTabBarHeight - 2 * inset;
	const auto selected = result.expanded
		? std::min(
			int(st::telenokTabBarSelected),
			inner - (count - 1) * st::telenokTabBarOther)
		: (inner / count);
	auto left = inset;
	auto rest = inner - selected;
	auto others = count - 1;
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
	const auto fade = int(st::telenokTabBarFade);
	_mouse->setGeometry(
		_area.x() + (_area.width() - _layout.width) / 2,
		_area.y() + _area.height() - full,
		_layout.width,
		height);
	_plate->setGeometry(
		_area.x(),
		_area.y() + _area.height() - fade,
		_area.width(),
		fade);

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

// Two shadows of a capsule, a wide one and one close to its edge, counted by
// the distance to it: the edge of a blurred shape is an error function.
void TabBar::prepareShadow(QSize capsule, QColor color, bool light) {
	const auto ratio = style::DevicePixelRatio();
	if (_shadowSize == capsule
		&& _shadowColor == color
		&& _shadow.devicePixelRatio() == ratio) {
		return;
	}
	_shadowSize = capsule;
	_shadowColor = color;

	struct Part {
		float64 opacity = 0.;
		float64 sigma = 0.;
		float64 shift = 0.;
	};
	const auto scale = style::ConvertScale(100) / 100. * ratio;
	const auto parts = std::array<Part, 2>{ {
		{ light ? 0.20 : 0.62, 10. * scale, 6. * scale },
		{ light ? 0.12 : 0.45, 2. * scale, 1. * scale },
	} };
	const auto extend = int(st::telenokTabBarShadow) * ratio;
	const auto size = capsule * ratio + QSize(2 * extend, 2 * extend);
	const auto radius = capsule.height() * ratio / 2.;
	const auto from = extend + radius;
	const auto till = size.width() - extend - radius;

	_shadow = QImage(size, QImage::Format_ARGB32_Premultiplied);
	_shadow.setDevicePixelRatio(ratio);
	for (auto y = 0; y != size.height(); ++y) {
		const auto line = reinterpret_cast<QRgb*>(_shadow.scanLine(y));
		for (auto x = 0; x != size.width(); ++x) {
			auto clear = 1.;
			for (const auto &part : parts) {
				const auto dx = (x + 0.5)
					- std::clamp(x + 0.5, from, std::max(from, till));
				const auto dy = (y + 0.5) - from - part.shift;
				const auto distance = std::sqrt(dx * dx + dy * dy) - radius;
				clear *= 1. - part.opacity * 0.5 * std::erfc(
					distance / (part.sigma * std::sqrt(2.)));
			}
			// Nothing is left at the edge of the image.
			const auto edge = std::min({
				x + 0.5,
				y + 0.5,
				size.width() - x - 0.5,
				size.height() - y - 0.5,
			}) / (8. * scale);
			const auto alpha = (1. - clear) * std::min(edge, 1.);
			line[x] = qPremultiply(qRgba(
				color.red(),
				color.green(),
				color.blue(),
				int(base::SafeRound(alpha * 255))));
		}
	}
}

void TabBar::paint(QPainter &p) {
	if (_layout.keys.empty()) {
		return;
	}
	auto hq = PainterHighQualityEnabler(p);
	const auto bg = st::dialogsBg->c;
	const auto light = IsLight(bg);
	const auto accent = st::windowActiveTextFg->c;
	if (_fade > 0.) {
		auto gradient = QLinearGradient(0, 0, 0, _plate->height());
		gradient.setStops({
			{ 0., WithAlpha(bg, 0.) },
			{ 0.26, WithAlpha(bg, 0.34 * _fade) },
			{ 0.5, WithAlpha(bg, 0.78 * _fade) },
			{ 0.72, WithAlpha(bg, 0.95 * _fade) },
			{ 0.92, WithAlpha(bg, _fade) },
			{ 1., WithAlpha(bg, _fade) },
		});
		p.fillRect(_plate->rect(), gradient);
	}

	p.translate(_mouse->pos() - _plate->pos());
	const auto capsule = QRect(QPoint(), _mouse->size());
	prepareShadow(capsule.size(), ShadowColor(bg, accent, light), light);
	const auto extend = int(st::telenokTabBarShadow);
	p.drawImage(-extend, -extend, _shadow);

	// The color of the search field: lighter than the list in the dark, darker
	// in the day.
	const auto line = 1. / style::DevicePixelRatio();
	const auto rim = QRectF(capsule).marginsRemoved(
		{ line / 2., line / 2., line / 2., line / 2. });
	const auto radius = rim.height() / 2.;
	p.setPen(Qt::NoPen);
	p.setBrush(st::filterInputInactiveBg);
	p.drawRoundedRect(capsule, capsule.height() / 2., capsule.height() / 2.);
	p.setPen(QPen(
		(light
			? WithAlpha(ShadowColor(bg, accent, light), 0.16)
			: WithAlpha(Qt::white, 0.11)),
		line));
	p.setBrush(Qt::NoBrush);
	p.drawRoundedRect(rim, radius, radius);

	for (const auto &key : _layout.keys) {
		switch (key.tab) {
		case Tab::Calls:
			st::telenokTabBarCalls.paintInCenter(
				p,
				key.rect,
				st::windowFg->c);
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
	const auto place = int(st::telenokTabBarIcon);
	const auto top = rect.y() + (rect.height() - place) / 2;
	const auto badge = _badge.isEmpty() ? 0 : badgeWidth();
	const auto height = int(st::telenokTabBarBadgeHeight);
	if (!_layout.expanded) {
		const auto left = rect.x() + (rect.width() - place) / 2;
		st::telenokTabBarChats.paintInCenter(
			p,
			QRect(left, top, place, place),
			accent);
		if (badge) {
			const auto shift = st::telenokTabBarBadgeShift;
			paintBadge(
				p,
				QRect(left + shift.x(), top + shift.y(), badge, height));
		}
		return;
	}
	const auto skip = int(st::telenokTabBarTextSkip);
	const auto &font = st::telenokTabBarFont;
	const auto counter = badge ? (skip + badge) : 0;
	const auto available = rect.width()
		- 2 * st::telenokTabBarTextPadding
		- place
		- skip
		- counter;
	// A piece of the name is worse than no name, when the counter is long.
	const auto name = tr::lng_telenok_tab_chats(tr::now);
	const auto full = font->width(name);
	const auto title = (full <= available) ? name : QString();
	const auto width = title.isEmpty() ? 0 : (skip + full);
	auto left = rect.x()
		+ (rect.width() - place - width - counter) / 2;
	st::telenokTabBarChats.paintInCenter(
		p,
		QRect(left, top, place, place),
		accent);
	left += place + skip;
	if (!title.isEmpty()) {
		p.setFont(font);
		p.setPen(accent);
		p.drawText(
			left,
			rect.y() + (rect.height() - font->height) / 2 + font->ascent,
			title);
		left += full + skip;
	}
	if (badge) {
		paintBadge(p, QRect(
			left,
			rect.y() + (rect.height() - height) / 2,
			badge,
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
