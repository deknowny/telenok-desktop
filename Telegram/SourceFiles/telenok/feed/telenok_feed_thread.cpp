/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_thread.h"

#include "base/unixtime.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_link.h"
#include "ui/controls/send_button.h"
#include "ui/empty_userpic.h"
#include "ui/painter.h"
#include "ui/toast/toast.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/fields/input_field.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/popup_menu.h"
#include "ui/widgets/scroll_area.h"
#include "ui/wrap/vertical_layout.h"
#include "ui/ui_utility.h"
#include "styles/style_chat.h"
#include "styles/style_chat_helpers.h"
#include "styles/style_info.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"
#include "styles/style_window.h"

#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kImageTimeoutMs = 20000;

using Comment = CommentsPage::Comment;

[[nodiscard]] QString ReasonText(ReportReason reason) {
	switch (reason) {
	case ReportReason::Spam: return tr::lng_telenok_feed_report_spam(tr::now);
	case ReportReason::Violence:
		return tr::lng_telenok_feed_report_violence(tr::now);
	case ReportReason::Porn: return tr::lng_telenok_feed_report_porn(tr::now);
	case ReportReason::Illegal:
		return tr::lng_telenok_feed_report_illegal(tr::now);
	case ReportReason::Other: return tr::lng_telenok_feed_report_other(tr::now);
	}
	return QString();
}

// The thread as a tree: a comment, then its answers (each in date order),
// deeper ones indented up to a limit.
struct Row {
	Comment comment;
	int depth = 0;
	Ui::Text::String name = { 1 };
	Ui::Text::String text = { 1 };
	std::unique_ptr<Ui::EmptyUserpic> letters;
	QImage photo;
	QRect avatar;
	QRect bubble;
};

class CommentsList final : public Ui::RpWidget {
public:
	struct Callbacks {
		Fn<void(const Comment &, QPoint global)> menu;
	};

	CommentsList(
		QWidget *parent,
		not_null<QNetworkAccessManager*> network,
		Callbacks callbacks);

	void setComments(std::vector<Comment> comments);
	[[nodiscard]] const std::vector<Comment> &comments() const;

private:
	int resizeGetHeight(int newWidth) override;
	void paintEvent(QPaintEvent *e) override;
	void contextMenuEvent(QContextMenuEvent *e) override;

	[[nodiscard]] QString dateText(const Comment &comment) const;
	[[nodiscard]] int metaWidth(const Comment &comment) const;
	[[nodiscard]] const Row *rowAt(QPoint point) const;

	const not_null<QNetworkAccessManager*> _network;
	const Callbacks _callbacks;
	std::vector<Comment> _comments;
	std::vector<Row> _rows;
	Ui::Text::String _empty = { 1 };

};

CommentsList::CommentsList(
	QWidget *parent,
	not_null<QNetworkAccessManager*> network,
	Callbacks callbacks)
: RpWidget(parent)
, _network(network)
, _callbacks(std::move(callbacks)) {
	_empty.setText(
		st::defaultTextStyle,
		tr::lng_telenok_thread_empty(tr::now));
}

const std::vector<Comment> &CommentsList::comments() const {
	return _comments;
}

void CommentsList::setComments(std::vector<Comment> comments) {
	_comments = std::move(comments);
	_rows.clear();
	auto byParent = std::map<int64_t, std::vector<const Comment*>>();
	auto ids = base::flat_set<int64_t>();
	for (const auto &comment : _comments) {
		ids.emplace(comment.messageId);
	}
	for (const auto &comment : _comments) {
		const auto parent = (comment.replyTo && ids.contains(*comment.replyTo))
			? *comment.replyTo
			: int64_t(0);
		byParent[parent].push_back(&comment);
	}
	for (auto &[parent, list] : byParent) {
		std::stable_sort(list.begin(), list.end(), [](
				const Comment *a,
				const Comment *b) {
			return a->date.value_or(0) < b->date.value_or(0);
		});
	}
	const auto add = [&](const auto &self, int64_t parent, int depth) -> void {
		const auto i = byParent.find(parent);
		if (i == end(byParent)) {
			return;
		}
		for (const auto comment : i->second) {
			auto row = Row{ .comment = *comment, .depth = depth };
			const auto author = comment->author.value_or(CommentAuthor());
			const auto name = author.name;
			row.name.setText(st::semiboldTextStyle, name);
			row.text.setText(st::messageTextStyle, comment->text);
			row.text.updateSkipBlock(
				metaWidth(*comment) + st::telenokCardDateSkip,
				st::telenokThreadDateFont->height);
			row.letters = std::make_unique<Ui::EmptyUserpic>(
				Ui::EmptyUserpic::UserpicColor(
					uint8(author.colorIndex() % 7)),
				name);
			if (!author.avatarUrl.isEmpty()) {
				const auto id = comment->messageId;
				const auto server = ServerUrl();
				const auto url = QUrl(author.avatarUrl);
				if (server || !url.scheme().isEmpty()) {
					auto request = QNetworkRequest(url.scheme().isEmpty()
						? server->resolved(url)
						: url);
					request.setTransferTimeout(kImageTimeoutMs);
					const auto reply = _network->get(request);
					QObject::connect(reply, &QNetworkReply::finished, this, [=] {
						reply->deleteLater();
						auto image = QImage();
						if (!image.loadFromData(reply->readAll())) {
							return;
						}
						for (auto &row : _rows) {
							if (row.comment.messageId == id) {
								row.photo = image;
							}
						}
						update();
					});
				}
			}
			_rows.push_back(std::move(row));
			self(self, comment->messageId, depth + 1);
		}
	};
	add(add, 0, 0);
	resizeToWidth(width());
	update();
}

QString CommentsList::dateText(const Comment &comment) const {
	return comment.date
		? QLocale().toString(
			base::unixtime::parse(TimeId(*comment.date / 1000)).time(),
			QLocale::ShortFormat)
		: QString();
}

int CommentsList::metaWidth(const Comment &comment) const {
	const auto &font = st::telenokThreadDateFont;
	auto result = font->width(dateText(comment));
	if (comment.reactions > 0) {
		result += font->width(QString::fromUtf8("\xe2\x9d\xa4 ")
			+ QString::number(comment.reactions)) + st::telenokCardDateSkip;
	}
	return result;
}

int CommentsList::resizeGetHeight(int newWidth) {
	if (_rows.empty()) {
		return st::telenokCardBarHeight * 3;
	}
	const auto &padding = st::telenokThreadBubblePadding;
	// The comments under the post's card, in the same column.
	const auto column = std::min(
		newWidth - 2 * st::telenokCardSide,
		int(st::telenokCardMaxWidth));
	const auto outer = (newWidth - column) / 2;
	const auto side = outer + st::telenokCardInset;
	auto y = st::telenokThreadSkip * 2;
	for (auto &row : _rows) {
		const auto depth = std::min(row.depth, int(st::telenokThreadMaxDepth));
		const auto left = side + depth * st::telenokThreadIndent;
		const auto bubbleLeft = left + st::telenokThreadBubbleLeft;
		const auto available = std::max(
			newWidth - bubbleLeft - side - padding.left() - padding.right(),
			1);
		const auto textWidth = std::min(
			std::max(row.text.maxWidth(), row.name.maxWidth()),
			available);
		const auto textHeight = row.text.countHeight(textWidth);
		const auto height = padding.top()
			+ st::semiboldFont->height
			+ textHeight
			+ padding.bottom();
		row.bubble = QRect(
			bubbleLeft,
			y,
			textWidth + padding.left() + padding.right(),
			height);
		row.avatar = QRect(
			left,
			y + height - st::telenokThreadAvatar,
			st::telenokThreadAvatar,
			st::telenokThreadAvatar);
		y += height + st::telenokThreadSkip;
	}
	return y + st::telenokThreadSkip;
}

void CommentsList::paintEvent(QPaintEvent *e) {
	auto p = Painter(this);
	PainterHighQualityEnabler hq(p);
	if (_rows.empty()) {
		p.setPen(st::windowSubTextFg);
		const auto w = std::min(width(), int(st::telenokFeedEmptyWidth));
		_empty.draw(p, {
			.position = QPoint((width() - w) / 2, st::telenokCardBarHeight),
			.outerWidth = width(),
			.availableWidth = w,
			.align = style::al_top,
		});
		return;
	}
	const auto &padding = st::telenokThreadBubblePadding;
	const auto radius = st::telenokThreadBubbleRadius;
	const auto &dateFont = st::telenokThreadDateFont;
	for (const auto &row : _rows) {
		const auto &comment = row.comment;
		const auto author = comment.author.value_or(CommentAuthor());
		if (!row.photo.isNull()) {
			auto path = QPainterPath();
			path.addEllipse(QRectF(row.avatar));
			p.save();
			p.setClipPath(path);
			const auto scaled = row.photo.scaled(
				row.avatar.size() * style::DevicePixelRatio(),
				Qt::KeepAspectRatioByExpanding,
				Qt::SmoothTransformation);
			p.drawImage(row.avatar, scaled);
			p.restore();
		} else {
			row.letters->paintCircle(
				p,
				row.avatar.x(),
				row.avatar.y(),
				width(),
				row.avatar.width());
		}
		p.setPen(Qt::NoPen);
		p.setBrush(comment.own ? st::msgOutBg : st::msgInBg);
		p.drawRoundedRect(row.bubble, radius, radius);
		const auto inner = row.bubble.marginsRemoved(padding);
		p.setPen(comment.own
			? st::msgOutServiceFg
			: NameColor(author.colorIndex()));
		row.name.drawElided(p, inner.x(), inner.y(), inner.width());
		p.setPen(comment.own ? st::historyTextOutFg : st::historyTextInFg);
		row.text.draw(p, {
			.position = QPoint(inner.x(), inner.y() + st::semiboldFont->height),
			.outerWidth = width(),
			.availableWidth = inner.width(),
			.palette = comment.own ? &st::outTextPalette : &st::inTextPalette,
		});
		auto meta = dateText(comment);
		if (comment.reactions > 0) {
			meta = QString::fromUtf8("\xe2\x9d\xa4 ")
				+ QString::number(comment.reactions)
				+ u"  "_q
				+ meta;
		}
		p.setFont(dateFont);
		p.setPen(comment.own ? st::msgOutDateFg : st::msgInDateFg);
		p.drawText(
			inner.x() + inner.width() - dateFont->width(meta),
			inner.y() + inner.height() - dateFont->descent,
			meta);
	}
}

const Row *CommentsList::rowAt(QPoint point) const {
	for (const auto &row : _rows) {
		if (row.bubble.contains(point) || row.avatar.contains(point)) {
			return &row;
		}
	}
	return nullptr;
}

void CommentsList::contextMenuEvent(QContextMenuEvent *e) {
	if (const auto row = rowAt(e->pos()); row && _callbacks.menu) {
		_callbacks.menu(row->comment, e->globalPos());
	}
}

class ThreadScreen final : public Ui::RpWidget {
public:
	ThreadScreen(
		QWidget *parent,
		not_null<QNetworkAccessManager*> network,
		ThreadDescriptor descriptor);

private:
	void resizeEvent(QResizeEvent *e) override;
	void paintEvent(QPaintEvent *e) override;

	void load();
	void applyPage(CommentsPage page);
	void send();
	void showMenu(const Comment &comment, QPoint global);
	void remove(const Comment &comment);
	void report(const Comment &comment, ReportReason reason);
	void toast(const QString &text);
	void updateGeometries();

	const not_null<QNetworkAccessManager*> _network;
	ThreadDescriptor _descriptor;
	std::optional<CommentsPage> _page;
	std::optional<int64_t> _replyTo;

	object_ptr<Ui::IconButton> _back;
	object_ptr<Ui::FlatLabel> _title;
	object_ptr<Ui::ScrollArea> _scroll;
	QPointer<Ui::VerticalLayout> _content;
	QPointer<PostCard> _card;
	QPointer<CommentsList> _list;
	object_ptr<Ui::InputField> _field = { nullptr };
	// iOS's send button: beside the field while there is text.
	object_ptr<Ui::SendButton> _send = { nullptr };
	object_ptr<Ui::FlatLabel> _guest = { nullptr };
	base::unique_qptr<Ui::PopupMenu> _menu;

};

ThreadScreen::ThreadScreen(
	QWidget *parent,
	not_null<QNetworkAccessManager*> network,
	ThreadDescriptor descriptor)
: RpWidget(parent)
, _network(network)
, _descriptor(std::move(descriptor))
, _back(this, st::historyTopBarBack)
, _title(this, tr::lng_telenok_thread_title(), st::telenokFeedTitle)
, _scroll(this, st::defaultScrollArea) {
	_back->setClickedCallback([=] {
		if (_descriptor.back) {
			_descriptor.back();
		}
	});
	_content = _scroll->setOwnedWidget(
		object_ptr<Ui::VerticalLayout>(this));
	_card = _content->add(object_ptr<PostCard>(
		_content.data(),
		_network,
		_descriptor.card,
		CardCallbacks(),
		true));
	_card->setFirst(true);
	_list = _content->add(object_ptr<CommentsList>(
		_content.data(),
		_network,
		CommentsList::Callbacks{
			.menu = [=](const Comment &comment, QPoint global) {
				showMenu(comment, global);
			},
		}));
	if (_descriptor.page) {
		applyPage(*_descriptor.page);
	} else {
		load();
	}
	updateGeometries();
}

void ThreadScreen::load() {
	if (!_descriptor.session) {
		applyPage(CommentsPage{ .postId = _descriptor.postId });
		return;
	}
	Link::For(_descriptor.session)->requestThread(
		_descriptor.postId,
		crl::guard(this, [=](std::optional<CommentsPage> page) {
			applyPage(page.value_or(
				CommentsPage{ .postId = _descriptor.postId }));
		}));
}

void ThreadScreen::applyPage(CommentsPage page) {
	_page = std::move(page);
	_list->setComments(_page->comments);
	const auto canWrite = _page->canComment;
	if (canWrite && !_field) {
		_guest.destroy();
		_field.create(
			this,
			st::telenokThreadField,
			Ui::InputField::Mode::MultiLine,
			tr::lng_telenok_thread_placeholder());
		_field->setSubmitSettings(Ui::InputField::SubmitSettings::Enter);
		_field->submits(
		) | rpl::on_next([=] {
			send();
		}, _field->lifetime());
		_field->heightChanges(
		) | rpl::on_next([=] {
			updateGeometries();
		}, _field->lifetime());
		_field->changes(
		) | rpl::on_next([=] {
			updateGeometries();
		}, _field->lifetime());
		_field->show();
		_send.create(this, st::historySend);
		_send->setClickedCallback([=] {
			send();
		});
		_send->hide();
	} else if (!canWrite && !_guest) {
		_field.destroy();
		_send.destroy();
		_guest.create(
			this,
			tr::lng_telenok_thread_guest(),
			st::telenokFeedServerAbout);
		_guest->show();
	}
	updateGeometries();
}

void ThreadScreen::send() {
	if (!_field || !_page) {
		return;
	}
	const auto text = _field->getLastText().trimmed();
	if (text.isEmpty()) {
		return;
	}
	const auto replyTo = _replyTo;
	const auto added = [=](Comment comment) {
		auto comments = _list->comments();
		comments.push_back(std::move(comment));
		_page->comments = comments;
		++_page->count;
		_list->setComments(std::move(comments));
		_scroll->scrollToY(_scroll->scrollTopMax());
	};
	_field->clear();
	_replyTo = std::nullopt;
	if (!_descriptor.session) {
		// The demo: the reader's own answer, kept here.
		auto max = int64_t(0);
		for (const auto &comment : _list->comments()) {
			max = std::max(max, comment.messageId);
		}
		added(Comment{
			.messageId = max + 1,
			.replyTo = replyTo,
			.text = text,
			.date = int64_t(base::unixtime::now()) * 1000,
			.author = CommentAuthor{ .id = 777001, .name = u"Вы"_q },
			.own = true,
		});
		return;
	}
	Link::For(_descriptor.session)->sendComment(
		_descriptor.postId,
		text,
		replyTo,
		crl::guard(this, [=](std::optional<Comment> comment) {
			if (comment) {
				comment->own = true;
				added(std::move(*comment));
			} else {
				toast(tr::lng_telenok_thread_failed(tr::now));
				if (_field && _field->getLastText().isEmpty()) {
					_field->setText(text);
				}
			}
		}));
}

void ThreadScreen::showMenu(const Comment &comment, QPoint global) {
	_menu = base::make_unique_q<Ui::PopupMenu>(this, st::defaultPopupMenu);
	const auto id = comment.messageId;
	if (_field) {
		_menu->addAction(tr::lng_telenok_thread_reply(tr::now), [=] {
			_replyTo = id;
			_field->setFocus();
		});
	}
	if (comment.own) {
		_menu->addAction(tr::lng_telenok_thread_delete(tr::now), [=] {
			remove(comment);
		});
	} else if (_page && _page->canHide) {
		_menu->addAction(tr::lng_telenok_thread_hide(tr::now), [=] {
			remove(comment);
		});
	}
	if (!comment.own) {
		const auto report = _menu->addAction(
			tr::lng_telenok_feed_report(tr::now),
			[] {});
		const auto reasons = _menu->ensureSubmenu(
			report,
			st::defaultPopupMenu);
		for (const auto reason : ReportReasons()) {
			reasons->addAction(ReasonText(reason), [=] {
				this->report(comment, reason);
			});
		}
	}
	if (_menu->empty()) {
		_menu = nullptr;
		return;
	}
	_menu->popup(global);
}

void ThreadScreen::remove(const Comment &comment) {
	const auto id = comment.messageId;
	const auto drop = [=] {
		auto comments = _list->comments();
		comments.erase(
			ranges::remove(comments, id, &Comment::messageId),
			end(comments));
		if (_page) {
			_page->comments = comments;
		}
		_list->setComments(std::move(comments));
	};
	if (!_descriptor.session) {
		drop();
		return;
	}
	Link::For(_descriptor.session)->removeComment(
		_descriptor.postId,
		id,
		crl::guard(this, [=](bool done) {
			if (done) {
				drop();
			} else {
				toast(tr::lng_telenok_feed_report_failed(tr::now));
			}
		}));
}

void ThreadScreen::report(const Comment &comment, ReportReason reason) {
	if (!_descriptor.session) {
		toast(tr::lng_telenok_feed_report_sent(tr::now));
		return;
	}
	Link::For(_descriptor.session)->reportComment(
		_descriptor.postId,
		comment.messageId,
		reason,
		crl::guard(this, [=](ReportOutcome outcome) {
			toast((outcome == ReportOutcome::Sent)
				? tr::lng_telenok_feed_report_sent(tr::now)
				: (outcome == ReportOutcome::TooMany)
				? tr::lng_telenok_feed_report_too_many(tr::now)
				: tr::lng_telenok_feed_report_failed(tr::now));
		}));
}

void ThreadScreen::toast(const QString &text) {
	Ui::Toast::Show(this, text);
}

void ThreadScreen::updateGeometries() {
	const auto top = st::topBarHeight;
	_back->moveToLeft(0, (top - _back->height()) / 2);
	_title->resizeToWidth(std::max(
		width() - 2 * _back->width(),
		1));
	_title->moveToLeft(
		_back->width(),
		(top - _title->height()) / 2);
	auto bottom = 0;
	if (_field) {
		const auto hasText = !_field->getLastText().trimmed().isEmpty();
		const auto sendWidth = (_send && hasText) ? _send->width() : 0;
		_field->resizeToWidth(width() - sendWidth);
		bottom = _field->height();
		_field->moveToLeft(0, height() - _field->height());
		if (_send) {
			_send->setVisible(hasText);
			_send->moveToLeft(
				width() - _send->width(),
				height()
					- _send->height()
					- (st::telenokThreadFieldHeight - _send->height()) / 2);
		}
	} else if (_guest) {
		const auto &padding = st::telenokFeedWeekPadding;
		_guest->resizeToWidth(width() - padding.left() - padding.right());
		bottom = padding.top() + _guest->height() + padding.bottom();
		_guest->moveToLeft(padding.left(), height() - bottom + padding.top());
	}
	_scroll->setGeometry(0, top, width(), std::max(height() - top - bottom, 0));
	_content->resizeToWidth(width());
}

void ThreadScreen::resizeEvent(QResizeEvent *e) {
	updateGeometries();
}

void ThreadScreen::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	p.fillRect(rect(), st::windowBgOver);
	p.fillRect(0, 0, width(), st::topBarHeight, st::topBarBg);
	p.fillRect(0, st::topBarHeight, width(), st::lineWidth, st::shadowFg);
	if (_field || _guest) {
		const auto top = _field
			? (height() - _field->height())
			: (height() - _guest->height()
				- st::telenokFeedWeekPadding.top()
				- st::telenokFeedWeekPadding.bottom());
		p.fillRect(0, top, width(), height() - top, st::historyComposeAreaBg);
		p.fillRect(0, top, width(), st::lineWidth, st::shadowFg);
	}
}

} // namespace

object_ptr<Ui::RpWidget> CreateThreadScreen(
		not_null<QWidget*> parent,
		not_null<QNetworkAccessManager*> network,
		ThreadDescriptor descriptor) {
	return object_ptr<ThreadScreen>(
		parent.get(),
		network,
		std::move(descriptor));
}

} // namespace Telenok::Feed
