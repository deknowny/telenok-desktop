/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "telenok/feed/telenok_feed_data.h"
#include "ui/rp_widget.h"
#include "ui/text/text.h"

class QNetworkAccessManager;

namespace Ui {
class EmptyUserpic;
class PopupMenu;
} // namespace Ui

namespace Telenok::Feed {

// A person's own post or an editors' post (not a channel message): drawn
// from the server's data, its bottom as a channel post's — the author's
// letters, name and @username, the text («Читать далее» for a long one),
// the first picture with «+N», reactions as chips («Добавить реакцию» with
// none), views and a short date on the right, «N комментариев» or
// «Оставить комментарий», «⋯» with «Показывать меньше».
class PersonCard final : public Ui::RpWidget {
public:
	// A guest's card (no account): reactions, «Подписаться» and comments
	// ask to log in, near the place clicked (global coordinates).
	struct Guest {
		Fn<void(QRect)> subscribe;
		Fn<void(QRect)> comment;
		Fn<void(QRect)> react;
	};

	PersonCard(
		QWidget *parent,
		not_null<QNetworkAccessManager*> network,
		PersonEntry entry,
		Fn<void(bool liked)> like,
		Fn<void()> showLess,
		std::optional<Guest> guest = std::nullopt);

	[[nodiscard]] QRect subscribeGlobalRect() const;
	~PersonCard();

	[[nodiscard]] const PersonEntry &entry() const;

private:
	struct Chip {
		QString text;
		QRect rect;
		bool mine = false;
	};

	int resizeGetHeight(int newWidth) override;
	void paintEvent(QPaintEvent *e) override;
	void mousePressEvent(QMouseEvent *e) override;
	void mouseMoveEvent(QMouseEvent *e) override;

	void loadImage();
	void toggleLike();
	void layoutChips();
	[[nodiscard]] QRect cardRect() const;
	[[nodiscard]] int innerWidth(int outerWidth) const;
	[[nodiscard]] int imageHeight(int inner) const;
	[[nodiscard]] int shownTextHeight() const;
	[[nodiscard]] QRect textRect() const;
	[[nodiscard]] QRect imageRect() const;
	[[nodiscard]] QRect footerRect() const;
	[[nodiscard]] QRect commentsRect() const;
	[[nodiscard]] QRect moreRect() const;
	[[nodiscard]] QRect subscribeRect() const;
	[[nodiscard]] QRect readMoreRect() const;
	[[nodiscard]] QString infoText() const;

	const not_null<QNetworkAccessManager*> _network;
	const PersonEntry _entry;
	const Fn<void(bool)> _like;
	const Fn<void()> _showLess;
	const std::optional<Guest> _guest;
	std::unique_ptr<Ui::EmptyUserpic> _userpic;
	Ui::Text::String _text = { 1 };
	QImage _image;
	bool _liked = false;
	std::vector<std::pair<QString, int>> _reactions;
	std::vector<Chip> _chips;
	int _textHeight = 0;
	bool _expanded = false;
	base::unique_qptr<Ui::PopupMenu> _menu;

};

} // namespace Telenok::Feed
