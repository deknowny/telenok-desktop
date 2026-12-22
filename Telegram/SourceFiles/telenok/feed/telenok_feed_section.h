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
class IconButton;
class PlainShadow;
} // namespace Ui

namespace Telenok::Feed {

class FeedList;
class FeedHeader;

// «Лента» in the main column, opened from the main menu or the round button:
// the posts of the person's channels (OD-340).
class Section final : public Window::SectionWidget {
public:
	Section(
		QWidget *parent,
		not_null<Window::SessionController*> controller);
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
	void keyPressEvent(QKeyEvent *e) override;

	void setupTopBar();
	void updateControlsGeometry();

	object_ptr<FeedHeader> _topBar;
	object_ptr<Ui::IconButton> _back = { nullptr };
	object_ptr<Ui::IconButton> _refresh = { nullptr };
	object_ptr<Ui::PlainShadow> _shadow;
	const std::unique_ptr<FeedData> _data;
	object_ptr<FeedList> _list;

};

class Memento final : public Window::SectionMemento {
public:
	object_ptr<Window::SectionWidget> createWidget(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		Window::Column column,
		const QRect &geometry) override;
};

void ShowFeed(not_null<Window::SessionController*> controller);
void ShowServerBox(not_null<Window::SessionController*> controller);

} // namespace Telenok::Feed
