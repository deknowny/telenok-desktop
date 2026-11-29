/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/feed/telenok_feed_api.h"
#include "ui/rp_widget.h"
#include "ui/text/text.h"
#include "ui/userpic_view.h"
#include "ui/controls/swipe_handler_data.h"

class QNetworkAccessManager;
class PeerData;
class PhotoData;
class HistoryItem;
class Painter;

namespace Data {
class PhotoMedia;
} // namespace Data

namespace Main {
class Session;
} // namespace Main

namespace Ui {
class EmptyUserpic;
} // namespace Ui

namespace Telenok::Feed {

struct CardPicture {
	QString url; // The server's address, or a local image (the demo).
	QImage image; // Drawn here (the demo).
	PhotoData *photo = nullptr; // A Telegram post's photo.
	FullMsgId context;
	int width = 0;
	int height = 0;
};

// Telegram's link preview under the text (iOS TelenokFeedPost.Link).
struct CardLink {
	QString site;
	QString title;
	QString text;
	QString url;
	CardPicture picture; // Empty: no picture.
};

struct CardReaction {
	QString emoji;
	int count = 0;
	bool mine = false;
};

struct CardFace {
	QString name;
	int colorIndex = 0;
	QString avatarUrl;
	PeerData *peer = nullptr;
};

// What one card shows (iOS TelenokFeedPostItem): a channel's post read from
// Telegram, or a post the server sent as data (a person's, Telenok's own,
// any post for a guest) — the same card for both.
struct CardData {
	QString key;
	QString name;
	int colorIndex = 0; // Telegram's 0…6: the channel's preset, tg_id % 7.
	bool verified = false;
	bool person = false;
	QString quiet; // «Переслано из …», else @username.
	PeerData *peer = nullptr; // The channel when Telegram knows it.
	bool offerJoin = false;
	TextWithEntities text;
	std::vector<CardPicture> pictures;
	std::optional<CardLink> link; // Only when there are no pictures.
	std::vector<CardReaction> reactions;
	int views = 0;
	TimeId date = 0;
	bool edited = false;
	bool hasComments = false;
	int comments = 0;
	std::vector<CardFace> commenters;
	std::vector<std::vector<QString>> buttons;
	std::vector<std::vector<bool>> buttonLinks; // ↗ in the corner.
	QString mediaWord; // What the card cannot draw: «Открыть в Telegram».
	bool appThread = false;
};

[[nodiscard]] CardData CardFromServer(const PersonPost &post);
[[nodiscard]] CardData CardFromItems(
	const std::vector<not_null<HistoryItem*>> &items);

// Telegram's name colour of a colour index 0…6 (as a group's members).
[[nodiscard]] const style::color &NameColor(int colorIndex);
// Views and counters as Telegram writes them: 37, 1.2K, 12,4K in Russian.
[[nodiscard]] QString CountText(int value);

struct CardCallbacks {
	Fn<void()> openAuthor;
	Fn<void()> join;
	Fn<void(int index)> openPicture;
	Fn<void(QString emoji)> react; // Empty: the quick reaction.
	Fn<void()> openComments;
	Fn<void(int row, int column)> button;
	Fn<void(QPoint global)> menu;
	Fn<void()> open; // «Открыть в Telegram».
	// A swipe to the left (a touchpad's): Telegram's share box.
	Fn<void()> share;
};

class PostCard final : public Ui::RpWidget {
public:
	// `thread`: the comment screen's header — the text whole, no bar.
	PostCard(
		QWidget *parent,
		not_null<QNetworkAccessManager*> network,
		CardData data,
		CardCallbacks callbacks,
		bool thread = false);
	~PostCard();

	void setData(CardData data);
	void setCallbacks(CardCallbacks callbacks);
	[[nodiscard]] const CardData &data() const;
	void setFirst(bool first);

	// The card's place on screen, for the dwell tracker.
	[[nodiscard]] QRect bubbleRect() const;

private:
	struct Chip {
		QString emoji;
		Ui::Text::String text;
		QRect rect;
		bool mine = false;
	};
	struct Picture {
		QImage image;
		std::shared_ptr<Data::PhotoMedia> media;
	};
	struct Face {
		std::unique_ptr<Ui::EmptyUserpic> letters;
		Ui::PeerUserpicView view;
		QImage photo;
	};
	struct Layout {
		QRect bubble;
		int textTop = 0;
		int textHeight = 0;
		bool textCut = false;
		int statusTop = 0;
		int statusHeight = 0;
		bool dateInText = false;
		QRect date;
		QRect open;
		QRect bar;
		int buttonsTop = 0;
		std::vector<QRect> pictures; // The post's, in _data.pictures order.
		QRect link; // The link preview's block.
		QRect linkPicture;
		int linkTitleTop = 0;
		int linkTextTop = 0;
		int linkTextWidth = 0;
	};
	// A cut text (iOS telenokFeedCutAtSentence): the shown part and where
	// «Подробнее» goes after it.
	struct Cut {
		int width = -1;
		bool cut = false;
		int lines = 0;
		QPoint more;
	};

	int resizeGetHeight(int newWidth) override;
	void paintEvent(QPaintEvent *e) override;
	void mousePressEvent(QMouseEvent *e) override;
	void mouseReleaseEvent(QMouseEvent *e) override;
	void mouseMoveEvent(QMouseEvent *e) override;
	void mouseDoubleClickEvent(QMouseEvent *e) override;
	void contextMenuEvent(QContextMenuEvent *e) override;

	void prepare();
	void loadPictures();
	void loadFaces();
	void loadUrl(const QString &url, Fn<void(QImage)> done);
	[[nodiscard]] QImage pictureImage(int index) const;
	[[nodiscard]] Layout countLayout(int width) const;
	[[nodiscard]] int maxLines() const;
	[[nodiscard]] QString dateText() const;
	[[nodiscard]] int dateWidth() const;
	[[nodiscard]] int mediaHeight(int width) const;
	[[nodiscard]] bool strip() const;
	[[nodiscard]] int lineHeight() const;
	void countCut(int width);
	[[nodiscard]] const Ui::Text::String &shownText() const;
	[[nodiscard]] int layoutPictures(
		Layout &layout,
		int left,
		int top,
		int width) const;
	[[nodiscard]] int layoutLink(Layout &layout, int left, int top, int width)
		const;
	void paintLink(Painter &p, const Layout &layout);
	void paintSwipe(Painter &p, const Layout &layout);
	void setupSwipe();
	[[nodiscard]] int swipeShift() const;
	void layoutChips(int left, int top, int width, int &bottom) const;
	void paintHeader(Painter &p, const Layout &layout);
	void paintPictures(Painter &p, const Layout &layout);
	void paintMore(Painter &p, const Layout &layout);
	void paintStatus(Painter &p, const Layout &layout);
	void paintDate(Painter &p, QRect rect);
	void paintBar(Painter &p, const Layout &layout);
	void paintButtons(Painter &p, const Layout &layout);
	[[nodiscard]] QRect avatarRect(const Layout &layout) const;
	[[nodiscard]] QRect joinRect(const Layout &layout) const;
	[[nodiscard]] QRect nameRect(const Layout &layout) const;
	[[nodiscard]] QRect textRect(const Layout &layout) const;
	[[nodiscard]] std::pair<int, int> buttonAt(QPoint point) const;

	const not_null<QNetworkAccessManager*> _network;
	CardCallbacks _callbacks;
	const bool _thread = false;
	CardData _data;
	bool _first = false;
	bool _expanded = false;
	Ui::Text::String _name = { 1 };
	Ui::Text::String _text = { 1 };
	Ui::Text::String _cutText = { 1 };
	Cut _cut;
	Ui::Text::String _linkTitle = { 1 };
	Ui::Text::String _linkText = { 1 };
	Ui::Controls::SwipeContextData _swipe;
	std::unique_ptr<Ui::EmptyUserpic> _letters;
	Ui::PeerUserpicView _userpic;
	std::vector<Picture> _pictures;
	mutable std::vector<Chip> _chips;
	std::vector<Face> _faces;
	std::vector<std::vector<Ui::Text::String>> _buttons;
	Layout _layout;
	QPoint _pressed;
	bool _pressedOnCard = false;
	rpl::lifetime _downloads;

};

// The feed's header as iOS's (TelenokFeedHeaderSwitch): «Новое / Подписки /
// Мои» in a capsule in the middle, the round «write a post» on the right.
class FeedHeader final : public Ui::RpWidget {
public:
	FeedHeader(QWidget *parent, int active, Fn<void()> compose);

	void setActive(int index);
	[[nodiscard]] int active() const;
	[[nodiscard]] rpl::producer<int> activated() const;
	// Room on the left (a back button).
	void setLeftSkip(int skip);
	[[nodiscard]] QRect sectionRect(int index) const;

private:
	int resizeGetHeight(int newWidth) override;
	void paintEvent(QPaintEvent *e) override;
	void mousePressEvent(QMouseEvent *e) override;
	void mouseMoveEvent(QMouseEvent *e) override;

	[[nodiscard]] QRect capsuleRect() const;
	[[nodiscard]] QRect composeRect() const;

	const Fn<void()> _compose;
	std::vector<QString> _labels;
	int _active = 0;
	int _leftSkip = 0;
	rpl::event_stream<int> _activated;

};

} // namespace Telenok::Feed
