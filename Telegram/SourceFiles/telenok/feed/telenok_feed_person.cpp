/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_person.h"

#include "lang/lang_keys.h"
#include "ui/empty_userpic.h"
#include "ui/painter.h"
#include "ui/widgets/popup_menu.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kImageTimeoutMs = 20000;
constexpr auto kMaxImageAspect = 2.;
constexpr auto kColors = 7;

const auto kHeart = QString::fromUtf8("\xe2\x9d\xa4");

[[nodiscard]] uint8 ColorIndexFor(const PersonPost &post) {
	if (post.tgId) {
		return Ui::EmptyUserpic::ColorIndex(uint64(*post.tgId));
	}
	return uint8(int(std::max(post.hue, 0.) * kColors) % kColors);
}

[[nodiscard]] QString ShortDate(int64_t ms) {
	const auto date = QDateTime::fromMSecsSinceEpoch(ms).toLocalTime();
	return (date.date() == QDate::currentDate())
		? QLocale().toString(date.time(), QLocale::ShortFormat)
		: langDayOfMonth(date.date());
}

[[nodiscard]] QString Count(int value) {
	return (value >= 10000)
		? (QString::number(value / 1000) + 'K')
		: (value >= 1000)
		? (QString::number(value / 100 / 10.) + 'K')
		: QString::number(value);
}

} // namespace

PersonCard::PersonCard(
	QWidget *parent,
	not_null<QNetworkAccessManager*> network,
	PersonEntry entry,
	Fn<void(bool liked)> like,
	Fn<void()> showLess,
	std::optional<Guest> guest)
: RpWidget(parent)
, _network(network)
, _entry(std::move(entry))
, _like(std::move(like))
, _showLess(std::move(showLess))
, _guest(std::move(guest))
, _userpic(std::make_unique<Ui::EmptyUserpic>(
	Ui::EmptyUserpic::UserpicColor(ColorIndexFor(_entry.post)),
	_entry.post.initials.isEmpty() ? _entry.post.name : _entry.post.initials))
, _liked(_entry.post.liked)
, _reactions(_entry.post.reactions) {
	_text.setText(st::defaultTextStyle, _entry.post.text);
	setMouseTracking(true);
	loadImage();
}

PersonCard::~PersonCard() = default;

const PersonEntry &PersonCard::entry() const {
	return _entry;
}

void PersonCard::loadImage() {
	const auto &images = _entry.post.images;
	const auto server = ServerUrl();
	if (images.empty() || !server) {
		return;
	}
	auto request = QNetworkRequest(images.front().resolved(*server));
	request.setTransferTimeout(kImageTimeoutMs);
	const auto reply = _network->get(request);
	QObject::connect(reply, &QNetworkReply::finished, this, [=] {
		reply->deleteLater();
		auto image = QImage();
		if (image.loadFromData(reply->readAll())) {
			_image = std::move(image);
			resizeToWidth(width());
			update();
		}
	});
}

void PersonCard::toggleLike() {
	_liked = !_liked;
	auto i = ranges::find(_reactions, kHeart, [](const auto &pair) {
		return pair.first;
	});
	if (_liked) {
		if (i == end(_reactions)) {
			_reactions.emplace_back(kHeart, 1);
		} else {
			++i->second;
		}
	} else if (i != end(_reactions) && !--i->second) {
		_reactions.erase(i);
	}
	_like(_liked);
	layoutChips();
	update();
}

QRect PersonCard::cardRect() const {
	const auto &margin = st::telenokFeedPersonMargin;
	const auto available = width() - margin.left() - margin.right();
	const auto cardWidth = std::min(available, st::telenokFeedPersonMaxWidth);
	return QRect(
		(width() - cardWidth) / 2,
		margin.top(),
		cardWidth,
		height() - margin.top() - margin.bottom());
}

int PersonCard::innerWidth(int outerWidth) const {
	const auto &margin = st::telenokFeedPersonMargin;
	const auto &padding = st::telenokFeedPersonPadding;
	const auto cardWidth = std::min(
		outerWidth - margin.left() - margin.right(),
		st::telenokFeedPersonMaxWidth);
	return std::max(cardWidth - padding.left() - padding.right(), 1);
}

int PersonCard::imageHeight(int inner) const {
	if (_entry.post.images.empty()) {
		return 0;
	}
	const auto aspect = _image.isNull()
		? _entry.post.images.front().aspect()
		: (double(_image.width()) / std::max(_image.height(), 1));
	return int(inner / std::clamp(
		aspect,
		double(st::telenokFeedPersonImageMinAspect),
		kMaxImageAspect));
}

int PersonCard::shownTextHeight() const {
	const auto lines = st::telenokFeedPersonCollapsedLines;
	const auto max = lines * st::defaultTextStyle.font->height;
	return (_expanded || _textHeight <= max) ? _textHeight : max;
}

QRect PersonCard::textRect() const {
	const auto card = cardRect();
	const auto &padding = st::telenokFeedPersonPadding;
	return QRect(
		card.x() + padding.left(),
		card.y() + padding.top() + st::telenokFeedPersonPhoto
			+ st::telenokFeedPersonSkip,
		card.width() - padding.left() - padding.right(),
		shownTextHeight());
}

QRect PersonCard::readMoreRect() const {
	if (shownTextHeight() == _textHeight) {
		return QRect();
	}
	const auto text = textRect();
	const auto font = st::defaultTextStyle.font;
	return QRect(
		text.x(),
		text.y() + text.height(),
		font->width(tr::lng_telenok_feed_read_more(tr::now)),
		font->height);
}

QRect PersonCard::imageRect() const {
	const auto inner = innerWidth(width());
	const auto height = imageHeight(inner);
	if (!height) {
		return QRect();
	}
	const auto text = textRect();
	const auto more = readMoreRect();
	auto top = text.y();
	if (text.height()) {
		top += text.height()
			+ (more.isEmpty() ? 0 : more.height())
			+ st::telenokFeedPersonSkip;
	}
	return QRect(text.x(), top, inner, height);
}

QRect PersonCard::footerRect() const {
	const auto card = cardRect();
	const auto &padding = st::telenokFeedPersonPadding;
	const auto top = card.y()
		+ card.height()
		- padding.bottom()
		- st::telenokFeedPersonCommentsHeight
		- st::telenokFeedPersonFooterSkip
		- st::telenokFeedPersonChipHeight;
	return QRect(
		card.x() + padding.left(),
		top,
		card.width() - padding.left() - padding.right(),
		st::telenokFeedPersonChipHeight);
}

QRect PersonCard::commentsRect() const {
	const auto card = cardRect();
	const auto &padding = st::telenokFeedPersonPadding;
	return QRect(
		card.x() + padding.left(),
		card.y() + card.height() - padding.bottom()
			- st::telenokFeedPersonCommentsHeight,
		card.width() - padding.left() - padding.right(),
		st::telenokFeedPersonCommentsHeight);
}

QRect PersonCard::moreRect() const {
	const auto card = cardRect();
	const auto &padding = st::telenokFeedPersonPadding;
	const auto size = st::telenokFeedPersonPhoto;
	return QRect(
		card.x() + card.width() - padding.right() - size,
		card.y() + padding.top(),
		size,
		size);
}

QRect PersonCard::subscribeRect() const {
	if (!_guest || !_guest->subscribe) {
		return QRect();
	}
	const auto more = moreRect();
	const auto font = st::defaultTextStyle.font;
	const auto width = font->width(tr::lng_telenok_feed_subscribe(tr::now))
		+ 2 * st::telenokFeedPersonChipPadding;
	const auto height = st::telenokFeedPersonChipHeight;
	return QRect(
		more.x() - width,
		more.y() + (more.height() - height) / 2,
		width,
		height);
}

QRect PersonCard::subscribeGlobalRect() const {
	const auto rect = subscribeRect();
	return rect.isEmpty()
		? rect
		: QRect(mapToGlobal(rect.topLeft()), rect.size());
}

QString PersonCard::infoText() const {
	auto parts = QStringList();
	if (_entry.post.stats.views > 0) {
		parts.push_back(QString::fromUtf8("\xf0\x9f\x91\x81 ")
			+ Count(_entry.post.stats.views));
	}
	if (_entry.post.publishedAt) {
		parts.push_back(ShortDate(*_entry.post.publishedAt));
	}
	return parts.join(u"  "_q);
}

void PersonCard::layoutChips() {
	_chips.clear();
	const auto footer = footerRect();
	const auto font = st::defaultTextStyle.font;
	const auto padding = st::telenokFeedPersonChipPadding;
	auto left = footer.x();
	const auto add = [&](QString text, bool mine) {
		const auto width = font->width(text) + 2 * padding;
		_chips.push_back({
			.text = std::move(text),
			.rect = QRect(left, footer.y(), width, footer.height()),
			.mine = mine,
		});
		left += width + st::telenokFeedPersonChipSkip;
	};
	if (_reactions.empty()) {
		add(tr::lng_telenok_feed_add_reaction(tr::now), false);
	}
	for (const auto &[emoji, count] : _reactions) {
		add(emoji + ' ' + Count(count), _liked && emoji == kHeart);
	}
}

int PersonCard::resizeGetHeight(int newWidth) {
	const auto &margin = st::telenokFeedPersonMargin;
	const auto &padding = st::telenokFeedPersonPadding;
	const auto inner = innerWidth(newWidth);
	_textHeight = _text.isEmpty() ? 0 : _text.countHeight(inner);
	auto height = margin.top()
		+ padding.top()
		+ st::telenokFeedPersonPhoto
		+ st::telenokFeedPersonSkip;
	if (_textHeight) {
		height += shownTextHeight() + st::telenokFeedPersonSkip;
		if (shownTextHeight() != _textHeight) {
			height += st::defaultTextStyle.font->height;
		}
	}
	if (const auto image = imageHeight(inner)) {
		height += image + st::telenokFeedPersonSkip;
	}
	return height
		+ st::telenokFeedPersonChipHeight
		+ st::telenokFeedPersonFooterSkip
		+ st::telenokFeedPersonCommentsHeight
		+ padding.bottom()
		+ margin.bottom();
}

void PersonCard::paintEvent(QPaintEvent *e) {
	auto p = Painter(this);
	PainterHighQualityEnabler hq(p);
	if (_chips.empty() || _chips.front().rect.y() != footerRect().y()) {
		layoutChips();
	}
	const auto card = cardRect();
	const auto &padding = st::telenokFeedPersonPadding;
	p.setPen(Qt::NoPen);
	p.setBrush(st::msgInBg);
	p.drawRoundedRect(
		card,
		st::telenokFeedPersonRadius,
		st::telenokFeedPersonRadius);

	const auto left = card.x() + padding.left();
	const auto top = card.y() + padding.top();
	_userpic->paintCircle(p, left, top, width(), st::telenokFeedPersonPhoto);

	const auto nameLeft = left + st::telenokFeedPersonNameLeft;
	const auto subscribe = subscribeRect();
	const auto nameWidth = (subscribe.isEmpty() ? moreRect() : subscribe).x()
		- nameLeft;
	p.setFont(st::telenokFeedPersonNameFont);
	p.setPen(st::windowBoldFg);
	p.drawText(
		QRect(
			nameLeft,
			top + st::telenokFeedPersonNameTop,
			nameWidth,
			st::telenokFeedPersonNameFont->height),
		Qt::AlignLeft | Qt::AlignTop,
		st::telenokFeedPersonNameFont->elided(_entry.post.name, nameWidth));
	if (!_entry.post.handle.isEmpty()) {
		p.setFont(st::telenokFeedPersonSubFont);
		p.setPen(st::windowSubTextFg);
		p.drawText(
			QRect(
				nameLeft,
				top + st::telenokFeedPersonSubTop,
				nameWidth,
				st::telenokFeedPersonSubFont->height),
			Qt::AlignLeft | Qt::AlignTop,
			st::telenokFeedPersonSubFont->elided(
				'@' + _entry.post.handle,
				nameWidth));
	}
	p.setFont(st::defaultTextStyle.font);
	if (!subscribe.isEmpty()) {
		const auto radius = subscribe.height() / 2.;
		p.setPen(Qt::NoPen);
		p.setBrush(st::lightButtonBg);
		p.drawRoundedRect(subscribe, radius, radius);
		p.setPen(st::lightButtonFg);
		p.drawText(subscribe, Qt::AlignCenter, tr::lng_telenok_feed_subscribe(tr::now));
	}
	p.setPen(st::windowSubTextFg);
	p.drawText(moreRect(), Qt::AlignCenter, QString::fromUtf8("\xe2\x8b\xaf"));

	if (_textHeight) {
		const auto text = textRect();
		p.save();
		p.setClipRect(text);
		p.setPen(st::windowFg);
		_text.drawLeft(p, text.x(), text.y(), text.width(), width());
		p.restore();
		if (const auto more = readMoreRect(); !more.isEmpty()) {
			p.setPen(st::windowActiveTextFg);
			p.drawText(
				more,
				Qt::AlignLeft | Qt::AlignTop,
				tr::lng_telenok_feed_read_more(tr::now));
		}
	}
	if (const auto image = imageRect(); !image.isEmpty()) {
		auto path = QPainterPath();
		path.addRoundedRect(
			image,
			st::telenokFeedPersonImageRadius,
			st::telenokFeedPersonImageRadius);
		p.save();
		p.setClipPath(path);
		if (_image.isNull()) {
			p.fillRect(image, st::windowBgOver);
		} else {
			const auto scaled = _image.size().scaled(
				image.size(),
				Qt::KeepAspectRatioByExpanding);
			const auto factor = double(_image.width()) / scaled.width();
			p.drawImage(image, _image, QRectF(
				(scaled.width() - image.width()) / 2. * factor,
				(scaled.height() - image.height()) / 2. * factor,
				image.width() * factor,
				image.height() * factor));
		}
		const auto more = int(_entry.post.images.size()) - 1;
		if (more > 0) {
			p.fillRect(image, QColor(0, 0, 0, 96));
			p.setFont(st::telenokFeedPersonMoreFont);
			p.setPen(QColor(255, 255, 255));
			p.drawText(image, Qt::AlignCenter, u"+"_q + QString::number(more));
		}
		p.restore();
	}

	p.setFont(st::defaultTextStyle.font);
	const auto radius = st::telenokFeedPersonChipHeight / 2.;
	for (const auto &chip : _chips) {
		p.setPen(Qt::NoPen);
		p.setBrush(chip.mine ? st::activeButtonBg : st::lightButtonBg);
		p.drawRoundedRect(chip.rect, radius, radius);
		p.setPen(chip.mine ? st::activeButtonFg : st::lightButtonFg);
		p.drawText(chip.rect, Qt::AlignCenter, chip.text);
	}
	const auto footer = footerRect();
	p.setPen(st::windowSubTextFg);
	p.drawText(footer, Qt::AlignRight | Qt::AlignVCenter, infoText());

	const auto comments = commentsRect();
	p.fillRect(
		comments.x(),
		comments.y(),
		comments.width(),
		st::lineWidth,
		st::shadowFg);
	const auto count = _entry.post.stats.comments;
	p.setPen(st::windowActiveTextFg);
	p.drawText(
		comments,
		Qt::AlignLeft | Qt::AlignVCenter,
		QString::fromUtf8("\xf0\x9f\x92\xac ") + (count > 0
			? tr::lng_comments_open_count(tr::now, lt_count, count)
			: tr::lng_comments_open_none(tr::now)));
}

void PersonCard::mouseMoveEvent(QMouseEvent *e) {
	auto over = moreRect().contains(e->pos())
		|| readMoreRect().contains(e->pos())
		|| subscribeRect().contains(e->pos())
		|| (_guest && commentsRect().contains(e->pos()));
	for (const auto &chip : _chips) {
		over = over || chip.rect.contains(e->pos());
	}
	setCursor(over ? style::cur_pointer : style::cur_default);
}

void PersonCard::mousePressEvent(QMouseEvent *e) {
	if (e->button() != Qt::LeftButton) {
		return;
	}
	const auto global = [&](QRect rect) {
		return QRect(mapToGlobal(rect.topLeft()), rect.size());
	};
	for (const auto &chip : _chips) {
		if (chip.rect.contains(e->pos())) {
			if (_guest && _guest->react) {
				_guest->react(global(chip.rect));
			} else {
				toggleLike();
			}
			return;
		}
	}
	if (const auto rect = subscribeRect(); rect.contains(e->pos())) {
		_guest->subscribe(global(rect));
		return;
	} else if (_guest
		&& _guest->comment
		&& commentsRect().contains(e->pos())) {
		_guest->comment(global(commentsRect()));
		return;
	}
	if (readMoreRect().contains(e->pos())) {
		_expanded = true;
		resizeToWidth(width());
		update();
	} else if (moreRect().contains(e->pos())) {
		_menu = base::make_unique_q<Ui::PopupMenu>(
			this,
			st::defaultPopupMenu);
		const auto showLess = _showLess;
		_menu->addAction(tr::lng_telenok_feed_show_less(tr::now), [=] {
			showLess();
		});
		_menu->popup(e->globalPos());
	}
}

} // namespace Telenok::Feed
