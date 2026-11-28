/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/object_ptr.h"
#include "telenok/feed/telenok_feed_data.h"
#include "window/section_memento.h"
#include "window/section_widget.h"

namespace Ui {
class FlatLabel;
class IconButton;
class PlainShadow;
class PopupMenu;
class RoundButton;
class SettingsSlider;
} // namespace Ui

namespace Telenok::Feed {

class FeedList;

// «Лента» in the main column, opened from the main menu: the tabs
// «Новое | Подписки | Мои» over the posts, the «⋮» menu with «Написать
// пост», the reader's text/pictures balance and the feed server.
class Section final : public Window::SectionWidget {
public:
	Section(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		Tab tab);
	~Section();

	bool hasTopBarShadow() const override {
		return true;
	}
	QPixmap grabForShowAnimation(
		const Window::SectionSlideParams &params) override;
	bool showInternal(
		not_null<Window::SectionMemento*> memento,
		const Window::SectionShow &params) override;
	std::shared_ptr<Window::SectionMemento> createMemento() override;

	bool floatPlayerHandleWheelEvent(QEvent *e) override;
	QRect floatPlayerAvailableRect() override;

private:
	void resizeEvent(QResizeEvent *e) override;
	void showAnimatedHook(
		const Window::SectionSlideParams &params) override;
	void showFinishedHook() override;

	void setupTopBar();
	void showTab(Tab tab);
	void updateControlsGeometry();
	void showMenu();
	void writePost();
	void setVisuality(double value);
	void setupChips();
	void refreshChips();

	Tab _tab = Tab::New;
	object_ptr<Ui::RpWidget> _topBar;
	object_ptr<Ui::IconButton> _back = { nullptr };
	object_ptr<Ui::SettingsSlider> _tabs = { nullptr };
	object_ptr<Ui::IconButton> _menuToggle = { nullptr };
	object_ptr<Ui::PlainShadow> _shadow;
	object_ptr<Ui::RpWidget> _chips;
	std::vector<std::pair<std::optional<int>, QString>> _topics;
	std::optional<int> _topic;
	std::vector<object_ptr<Ui::RoundButton>> _chipButtons;
	base::unique_qptr<Ui::PopupMenu> _menu;
	std::array<std::unique_ptr<FeedData>, 3> _data;
	std::array<QPointer<FeedList>, 3> _lists;
	bool _shown = true;

};

class Memento final : public Window::SectionMemento {
public:
	explicit Memento(Tab tab = Tab::New);

	object_ptr<Window::SectionWidget> createWidget(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		Window::Column column,
		const QRect &geometry) override;

	[[nodiscard]] Tab tab() const {
		return _tab;
	}

private:
	Tab _tab = Tab::New;

};

void ShowFeed(not_null<Window::SessionController*> controller);
void ShowServerBox(not_null<Window::SessionController*> controller);

} // namespace Telenok::Feed
