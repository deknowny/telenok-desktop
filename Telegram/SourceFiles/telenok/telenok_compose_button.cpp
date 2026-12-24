/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_compose_button.h"

#include "boxes/contacts_box.h"
#include "lang/lang_keys.h"
#include "ui/effects/ripple_animation.h"
#include "ui/painter.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/popup_menu.h"
#include "window/window_session_controller.h"
#include "styles/style_dialogs.h"
#include "styles/style_menu_icons.h"
#include "styles/style_widgets.h"

#include <QtGui/QPainterPath>

namespace Telenok {
namespace {

// The iPhone's drawing: a 24 pt picture on a grid of 28.
constexpr auto kSize = 24;
constexpr auto kGrid = 28.;
constexpr auto kStroke = 2.3;

[[nodiscard]] QPainterPath Glyph() {
	auto path = QPainterPath(QPointF(13., 5.5));
	path.lineTo(10., 5.5);
	path.quadTo(4.5, 5.5, 4.5, 11.);
	path.lineTo(4.5, 18.);
	path.quadTo(4.5, 23.5, 10., 23.5);
	path.lineTo(17., 23.5);
	path.quadTo(22.5, 23.5, 22.5, 18.);
	path.lineTo(22.5, 15.);

	path.moveTo(11.5, 16.5);
	path.lineTo(12.2, 13.4);
	path.lineTo(20.6, 5.);
	path.quadTo(23.6, 4.4, 23., 7.4);
	path.lineTo(14.6, 15.8);
	path.closeSubpath();
	return path;
}

class ComposeButton final : public Ui::RippleButton {
public:
	ComposeButton(
		not_null<QWidget*> parent,
		not_null<Window::SessionController*> controller);

private:
	void paintEvent(QPaintEvent *e) override;
	void onStateChanged(State was, StateChangeSource source) override;
	QImage prepareRippleMask() const override;

	void showMenu();

	const not_null<Window::SessionController*> _controller;
	const QPainterPath _glyph;
	base::unique_qptr<Ui::PopupMenu> _menu;

};

ComposeButton::ComposeButton(
	not_null<QWidget*> parent,
	not_null<Window::SessionController*> controller)
: RippleButton(parent, st::dialogsMenuToggle.ripple)
, _controller(controller)
, _glyph(Glyph()) {
	resize(st::dialogsMenuToggle.width, st::dialogsMenuToggle.height);
	setIsMenuButton(true);
	tr::lng_no_conversations_button(
	) | rpl::on_next([=](const QString &name) {
		setAccessibleName(name);
	}, lifetime());
	setClickedCallback([=] { showMenu(); });
}

void ComposeButton::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	paintRipple(p, 0, 0);

	auto hq = PainterHighQualityEnabler(p);
	const auto size = style::ConvertScale(kSize);
	p.translate((width() - size) / 2, (height() - size) / 2);
	p.scale(size / kGrid, size / kGrid);
	p.setBrush(Qt::NoBrush);
	p.setPen(QPen(
		(isOver() ? st::dialogsMenuIconFgOver : st::dialogsMenuIconFg)->c,
		kStroke,
		Qt::SolidLine,
		Qt::RoundCap,
		Qt::RoundJoin));
	p.drawPath(_glyph);
}

void ComposeButton::onStateChanged(State was, StateChangeSource source) {
	RippleButton::onStateChanged(was, source);
	update();
}

QImage ComposeButton::prepareRippleMask() const {
	return Ui::RippleAnimation::EllipseMask(size());
}

void ComposeButton::showMenu() {
	const auto controller = _controller;
	_menu = base::make_unique_q<Ui::PopupMenu>(
		this,
		st::popupMenuWithIcons);
	_menu->addAction(tr::lng_bot_new_chat(tr::now), [=] {
		controller->show(PrepareContactsBox(controller));
	}, &st::menuIconChatBubble);
	_menu->addAction(tr::lng_create_group_title(tr::now), [=] {
		controller->showNewGroup();
	}, &st::menuIconGroups);
	_menu->addAction(tr::lng_create_channel_title(tr::now), [=] {
		controller->showNewChannel();
	}, &st::menuIconChannel);
	_menu->setForcedOrigin(Ui::PanelAnimation::Origin::TopRight);
	_menu->popup(Ui::PopupMenu::ConstrainToParentScreen(
		_menu,
		mapToGlobal(QPoint(width(), height()))));
}

} // namespace

not_null<Ui::RpWidget*> CreateComposeButton(
		not_null<QWidget*> parent,
		not_null<Window::SessionController*> controller) {
	return Ui::CreateChild<ComposeButton>(parent.get(), controller);
}

} // namespace Telenok
