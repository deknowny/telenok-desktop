/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_card.h"

#include "base/unixtime.h"
#include "data/data_channel.h"
#include "data/data_document.h"
#include "data/data_file_origin.h"
#include "data/data_media_types.h"
#include "data/data_message_reaction_id.h"
#include "data/data_peer.h"
#include "data/data_photo.h"
#include "data/data_photo_media.h"
#include "data/data_session.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/history_item_components.h"
#include "history/history_item_reply_markup.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_link.h"
#include "ui/click_handler.h"
#include "ui/empty_userpic.h"
#include "ui/image/image.h"
#include "ui/painter.h"
#include "ui/text/text_options.h"
#include "styles/style_chat.h"
#include "styles/style_chat_style.h"
#include "styles/style_dialogs.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"

#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kImageTimeoutMs = 20000;
constexpr auto kMaxFaces = 3;
constexpr auto kMaxGrid = 4;

const auto kHeart = QString::fromUtf8("\xe2\x9d\xa4");

[[nodiscard]] EntityType EntityTypeFor(const QString &kind) {
	if (kind == u"bold"_q) {
		return EntityType::Bold;
	} else if (kind == u"italic"_q) {
		return EntityType::Italic;
	} else if (kind == u"underline"_q) {
		return EntityType::Underline;
	} else if (kind == u"strike"_q || kind == u"strikethrough"_q) {
		return EntityType::StrikeOut;
	} else if (kind == u"code"_q || kind == u"pre"_q) {
		return EntityType::Code;
	} else if (kind == u"spoiler"_q) {
		return EntityType::Spoiler;
	} else if (kind == u"text_url"_q || kind == u"text_link"_q) {
		return EntityType::CustomUrl;
	} else if (kind == u"url"_q) {
		return EntityType::Url;
	} else if (kind == u"mention"_q) {
		return EntityType::Mention;
	} else if (kind == u"hashtag"_q) {
		return EntityType::Hashtag;
	}
	return EntityType::Invalid;
}

[[nodiscard]] TextWithEntities ServerText(
		const QString &text,
		const std::vector<TextEntity> &entities) {
	auto result = TextWithEntities{ text };
	for (const auto &entity : entities) {
		const auto type = EntityTypeFor(entity.kind);
		if (type == EntityType::Invalid
			|| entity.offset < 0
			|| entity.offset + entity.length > text.size()) {
			continue;
		}
		if (type == EntityType::CustomUrl && entity.url.isEmpty()) {
			continue;
		}
		result.entities.push_back(EntityInText(
			type,
			entity.offset,
			entity.length,
			(type == EntityType::CustomUrl) ? entity.url : QString()));
	}
	return result;
}

// The card cannot draw a pre block's or a quote's frame: plain code, text.
[[nodiscard]] TextWithEntities Drawable(TextWithEntities text) {
	auto entities = EntitiesInText();
	for (const auto &entity : text.entities) {
		const auto type = entity.type();
		if (type == EntityType::Pre) {
			entities.push_back(EntityInText(
				EntityType::Code,
				entity.offset(),
				entity.length()));
		} else if (type != EntityType::Blockquote
			&& type != EntityType::CustomEmoji) {
			entities.push_back(entity);
		}
	}
	text.entities = std::move(entities);
	return text;
}

[[nodiscard]] QString FirstWord(const QString &name) {
	const auto words = name.trimmed().split(' ', Qt::SkipEmptyParts);
	return words.isEmpty() ? name : words.front();
}

[[nodiscard]] QColor Hairline() {
	auto color = st::msgInDateFg->c;
	color.setAlphaF(0.3);
	return color;
}

void PaintRoundImage(QPainter &p, QRect rect, const QImage &image) {
	if (image.isNull()) {
		p.fillRect(rect, st::windowBgOver);
		return;
	}
	const auto scaled = image.size().scaled(
		rect.size(),
		Qt::KeepAspectRatioByExpanding);
	const auto factor = double(image.width()) / std::max(scaled.width(), 1);
	p.drawImage(QRectF(rect), image, QRectF(
		(scaled.width() - rect.width()) / 2. * factor,
		(scaled.height() - rect.height()) / 2. * factor,
		rect.width() * factor,
		rect.height() * factor));
}

} // namespace

const style::color &NameColor(int colorIndex) {
	// Telegram's colours: red, orange, violet, green, cyan, blue, pink.
	switch (std::abs(colorIndex) % 7) {
	case 0: return st::historyPeer1NameFg;
	case 1: return st::historyPeer8NameFg;
	case 2: return st::historyPeer5NameFg;
	case 3: return st::historyPeer2NameFg;
	case 4: return st::historyPeer7NameFg;
	case 5: return st::historyPeer4NameFg;
	}
	return st::historyPeer6NameFg;
}

QString CountText(int value) {
	if (value < 1000) {
		return QString::number(std::max(value, 0));
	}
	const auto shortened = [](double value, const QString &suffix) {
		auto text = QString::number(std::floor(value * 10.) / 10., 'f', 1);
		if (text.endsWith(u".0"_q)) {
			text.chop(2);
		}
		return text + suffix;
	};
	auto result = (value < 1'000'000)
		? shortened(value / 1000., u"K"_q)
		: shortened(value / 1'000'000., u"M"_q);
	if (Lang::LanguageIdOrDefault(Lang::Id()).startsWith(u"ru"_q)) {
		result.replace('.', ',');
	}
	return result;
}

CardData CardFromServer(const PersonPost &post) {
	auto result = CardData{
		.key = post.id,
		.name = post.name,
		.colorIndex = post.colorIndex(),
		.verified = post.extras.verified || post.editorial,
		.person = !post.channel,
		.text = ServerText(post.text, post.extras.entities),
		.views = post.stats.views,
		.date = post.publishedAt ? TimeId(*post.publishedAt / 1000) : 0,
		.edited = post.extras.edited,
		.hasComments = post.extras.appThread || post.extras.discussion,
		.comments = post.stats.comments,
		.appThread = post.extras.appThread,
	};
	if (!post.extras.forwardName.isEmpty()) {
		result.quiet = tr::lng_forwarded(
			tr::now,
			lt_user,
			post.extras.forwardName);
	} else if (!post.handle.isEmpty()) {
		result.quiet = '@' + post.handle;
	}
	for (const auto &image : post.images) {
		result.pictures.push_back({
			.url = image.url,
			.width = image.width,
			.height = image.height,
		});
	}
	for (const auto &[emoji, count] : post.reactions) {
		if (!emoji.startsWith(u"custom:"_q) && emoji != u"paid"_q) {
			result.reactions.push_back({ .emoji = emoji, .count = count });
		}
	}
	if (result.reactions.empty() && (post.stats.likes > 0 || post.liked)) {
		// A person's likes as Telegram's ❤ (iOS TelenokFeedPersonAdapter).
		result.reactions.push_back({
			.emoji = kHeart,
			.count = post.stats.likes,
			.mine = post.liked,
		});
	}
	for (const auto &commenter : post.extras.commenters) {
		if (int(result.commenters.size()) == kMaxFaces) {
			break;
		}
		result.commenters.push_back({
			.name = commenter.name,
			.colorIndex = commenter.colorIndex(),
			.avatarUrl = commenter.avatarUrl,
		});
	}
	for (const auto &row : post.extras.buttons) {
		auto texts = std::vector<QString>();
		auto links = std::vector<bool>();
		for (const auto &button : row) {
			texts.push_back(button.text);
			links.push_back(button.kind == u"url"_q
				|| button.kind == u"web_app"_q
				|| button.kind == u"login_url"_q);
		}
		result.buttons.push_back(std::move(texts));
		result.buttonLinks.push_back(std::move(links));
	}
	return result;
}

CardData CardFromItems(const std::vector<not_null<HistoryItem*>> &items) {
	Expects(!items.empty());

	auto main = items.front().get();
	for (const auto &item : items) {
		if (!item->originalText().text.isEmpty()) {
			main = item;
			break;
		}
	}
	const auto peer = main->history()->peer;
	const auto channel = peer->asChannel();
	auto result = CardData{
		.key = QString::number(peer->id.value)
			+ '-'
			+ QString::number(main->id.bare),
		.name = peer->name(),
		.colorIndex = int(peer->colorIndex()),
		.verified = peer->isVerified(),
		.peer = peer,
		.offerJoin = channel && !channel->amIn(),
		.text = main->originalText(),
		.views = std::max(main->viewsCount(), 0),
		.date = main->date(),
		.edited = main->Has<HistoryMessageEdited>(),
		.hasComments = main->repliesAreComments(),
		.comments = std::max(main->repliesCount(), 0),
	};
	if (const auto forwarded = main->Get<HistoryMessageForwarded>()) {
		const auto name = forwarded->originalSender
			? forwarded->originalSender->name()
			: forwarded->originalHiddenSenderInfo
			? forwarded->originalHiddenSenderInfo->name
			: QString();
		if (!name.isEmpty()) {
			result.quiet = tr::lng_forwarded(tr::now, lt_user, name);
		}
	}
	if (result.quiet.isEmpty() && !peer->username().isEmpty()) {
		result.quiet = '@' + peer->username();
	}
	for (const auto &item : items) {
		const auto media = item->media();
		if (!media) {
			continue;
		} else if (const auto photo = media->photo()) {
			result.pictures.push_back({
				.photo = photo,
				.context = item->fullId(),
				.width = photo->width(),
				.height = photo->height(),
			});
		} else if (media->webpage()) {
			continue;
		} else if (result.mediaWord.isEmpty()) {
			const auto document = media->document();
			result.mediaWord = (document && document->isVideoFile())
				? tr::lng_in_dlg_video(tr::now)
				: tr::lng_telenok_feed_attachment(tr::now);
		}
	}
	for (const auto &reaction : main->reactions()) {
		const auto emoji = reaction.id.emoji();
		if (!emoji.isEmpty() && reaction.count > 0) {
			result.reactions.push_back({
				.emoji = emoji,
				.count = reaction.count,
				.mine = reaction.my,
			});
		}
	}
	if (const auto views = main->Get<HistoryMessageViews>()) {
		for (const auto &id : views->recentRepliers) {
			if (int(result.commenters.size()) == kMaxFaces) {
				break;
			}
			if (const auto replier = peer->owner().peerLoaded(id)) {
				result.commenters.push_back({
					.name = replier->name(),
					.colorIndex = int(replier->colorIndex()),
					.peer = replier,
				});
			}
		}
	}
	if (const auto markup = main->inlineReplyMarkup()) {
		using Type = HistoryMessageMarkupButton::Type;
		for (const auto &row : markup->data.rows) {
			auto texts = std::vector<QString>();
			auto links = std::vector<bool>();
			for (const auto &button : row) {
				texts.push_back(button.text);
				links.push_back(button.type == Type::Url
					|| button.type == Type::Auth
					|| button.type == Type::WebView
					|| button.type == Type::SimpleWebView);
			}
			if (!texts.empty()) {
				result.buttons.push_back(std::move(texts));
				result.buttonLinks.push_back(std::move(links));
			}
		}
	}
	return result;
}

PostCard::PostCard(
	QWidget *parent,
	not_null<QNetworkAccessManager*> network,
	CardData data,
	CardCallbacks callbacks,
	bool thread)
: RpWidget(parent)
, _network(network)
, _callbacks(std::move(callbacks))
, _thread(thread)
, _data(std::move(data)) {
	setMouseTracking(true);
	prepare();
}

PostCard::~PostCard() = default;

const CardData &PostCard::data() const {
	return _data;
}

void PostCard::setData(CardData data) {
	const auto samePictures = (data.pictures.size() == _data.pictures.size())
		&& (data.key == _data.key);
	auto pictures = std::move(_pictures);
	_data = std::move(data);
	prepare();
	if (samePictures) {
		for (auto i = 0; i != int(pictures.size()); ++i) {
			if (_pictures[i].image.isNull()) {
				_pictures[i].image = std::move(pictures[i].image);
			}
		}
	}
	resizeToWidth(width());
	update();
}

void PostCard::setCallbacks(CardCallbacks callbacks) {
	_callbacks = std::move(callbacks);
}

void PostCard::setFirst(bool first) {
	if (_first != first) {
		_first = first;
		resizeToWidth(width());
	}
}

void PostCard::prepare() {
	_downloads.destroy();
	_name.setText(st::telenokCardNameStyle, _data.name);
	// A spoiler animates: its text needs a repaint callback.
	_text.setMarkedText(
		st::messageTextStyle,
		Drawable(_data.text),
		Ui::ItemTextDefaultOptions(),
		Ui::Text::MarkedContext{
			.repaint = crl::guard(this, [=] { update(); }),
		});
	_letters = std::make_unique<Ui::EmptyUserpic>(
		Ui::EmptyUserpic::UserpicColor(uint8(_data.colorIndex % 7)),
		_data.person ? _data.name : FirstWord(_data.name));
	_userpic = Ui::PeerUserpicView();
	_chips.clear();
	for (const auto &reaction : _data.reactions) {
		auto chip = Chip{ .emoji = reaction.emoji, .mine = reaction.mine };
		chip.text.setText(
			st::telenokCardChipStyle,
			reaction.emoji + (reaction.count > 0
				? (QString(QChar(0x2009)) + CountText(reaction.count))
				: QString()));
		_chips.push_back(std::move(chip));
	}
	_buttons.clear();
	for (const auto &row : _data.buttons) {
		auto texts = std::vector<Ui::Text::String>();
		for (const auto &text : row) {
			auto string = Ui::Text::String();
			string.setText(st::telenokCardButtonStyle, text);
			texts.push_back(std::move(string));
		}
		_buttons.push_back(std::move(texts));
	}
	if (_data.reactions.empty() && !_data.text.text.isEmpty()) {
		_text.updateSkipBlock(
			dateWidth() + st::telenokCardDateSkip,
			st::telenokCardDateFont->height);
	} else {
		_text.removeSkipBlock();
	}
	loadPictures();
	loadFaces();
	if (_data.peer) {
		_data.peer->session().downloaderTaskFinished(
		) | rpl::on_next([=] {
			update();
		}, _downloads);
	}
}

void PostCard::loadUrl(const QString &url, Fn<void(QImage)> done) {
	const auto value = QUrl(url);
	if (value.isLocalFile()) {
		done(QImage(value.toLocalFile()));
		return;
	}
	const auto server = ServerUrl();
	if (value.scheme().isEmpty() && !server) {
		return;
	}
	auto request = QNetworkRequest(value.scheme().isEmpty()
		? server->resolved(value)
		: value);
	request.setTransferTimeout(kImageTimeoutMs);
	const auto reply = _network->get(request);
	QObject::connect(reply, &QNetworkReply::finished, this, [=] {
		reply->deleteLater();
		auto image = QImage();
		if (image.loadFromData(reply->readAll())) {
			done(std::move(image));
		}
	});
}

void PostCard::loadPictures() {
	_pictures.clear();
	for (auto i = 0; i != int(_data.pictures.size()); ++i) {
		const auto &picture = _data.pictures[i];
		auto entry = Picture{ .image = picture.image };
		if (const auto photo = picture.photo) {
			entry.media = photo->createMediaView();
			entry.media->wanted(Data::PhotoSize::Large, picture.context);
			photo->session().downloaderTaskFinished(
			) | rpl::on_next([=] {
				update();
			}, _downloads);
		} else if (entry.image.isNull() && !picture.url.isEmpty()) {
			const auto key = _data.key;
			loadUrl(picture.url, crl::guard(this, [=](QImage image) {
				if (_data.key == key && i < int(_pictures.size())) {
					_pictures[i].image = std::move(image);
					update();
				}
			}));
		}
		_pictures.push_back(std::move(entry));
	}
}

void PostCard::loadFaces() {
	_faces.clear();
	for (auto i = 0; i != int(_data.commenters.size()); ++i) {
		const auto &face = _data.commenters[i];
		auto entry = Face{
			.letters = std::make_unique<Ui::EmptyUserpic>(
				Ui::EmptyUserpic::UserpicColor(uint8(face.colorIndex % 7)),
				face.name),
		};
		if (!face.peer && !face.avatarUrl.isEmpty()) {
			const auto key = _data.key;
			loadUrl(face.avatarUrl, crl::guard(this, [=](QImage image) {
				if (_data.key == key && i < int(_faces.size())) {
					_faces[i].photo = std::move(image);
					update();
				}
			}));
		}
		_faces.push_back(std::move(entry));
	}
}

QImage PostCard::pictureImage(int index) const {
	const auto &picture = _pictures[index];
	if (!picture.image.isNull()) {
		return picture.image;
	} else if (const auto media = picture.media.get()) {
		for (const auto size : {
				Data::PhotoSize::Large,
				Data::PhotoSize::Thumbnail,
				Data::PhotoSize::Small }) {
			if (const auto image = media->image(size)) {
				return image->original();
			}
		}
		if (const auto inlined = media->thumbnailInline()) {
			return inlined->original();
		}
	}
	return QImage();
}

QString PostCard::dateText() const {
	const auto time = _data.date
		? QLocale().toString(
			base::unixtime::parse(_data.date).time(),
			QLocale::ShortFormat)
		: QString();
	return _data.edited
		? (tr::lng_edited(tr::now) + ' ' + time)
		: time;
}

int PostCard::dateWidth() const {
	const auto &font = st::telenokCardDateFont;
	auto result = font->width(dateText());
	if (_data.views > 0) {
		result += st::historyViewsInIcon.width() + st::telenokCardEyeSkip
			+ font->width(CountText(_data.views))
			+ st::telenokCardDateSkip;
	}
	return result;
}

int PostCard::maxLines() const {
	if (_thread || _expanded) {
		return 0;
	}
	return _data.pictures.empty()
		? st::telenokCardMaxLinesText
		: st::telenokCardMaxLinesMedia;
}

int PostCard::mediaHeight(int width) const {
	const auto count = int(_data.pictures.size());
	if (!count) {
		return 0;
	} else if (count > 1) {
		const auto rows = (std::min(count, kMaxGrid) + 1) / 2;
		return rows * (width / 2) + (rows - 1) * st::telenokCardMediaSkip;
	}
	const auto &picture = _data.pictures.front();
	auto w = picture.width;
	auto h = picture.height;
	if (w <= 0 || h <= 0) {
		const auto image = pictureImage(0);
		w = image.width();
		h = image.height();
	}
	const auto ratio = (w > 0 && h > 0) ? (double(h) / w) : 0.75;
	// iOS placeWide at the middle visuality: the picture's own shape,
	// at most 0.875 of the width tall.
	return int(std::round(width * std::clamp(ratio, 0.5, 0.875)));
}

void PostCard::layoutChips(
		int left,
		int top,
		int width,
		int &bottom) const {
	const auto height = st::telenokCardChipHeight;
	const auto skip = st::telenokCardChipSkip;
	auto x = 0;
	auto y = 0;
	for (auto &chip : _chips) {
		const auto w = st::telenokCardChipLeft
			+ chip.text.maxWidth()
			+ st::telenokCardChipRight;
		if (x > 0 && x + w > width) {
			x = 0;
			y += height + skip;
		}
		chip.rect = QRect(left + x, top + y, w, height);
		x += w + skip;
	}
	// The views and the time at the end of the last row.
	if (x > 0 && x + dateWidth() > width) {
		y += height + skip;
	}
	bottom = top + y + height;
}

PostCard::Layout PostCard::countLayout(int width) const {
	auto result = Layout();
	const auto side = st::telenokCardSide;
	const auto bubbleWidth = std::min(
		width - 2 * side,
		st::telenokCardMaxWidth);
	const auto left = (width - bubbleWidth) / 2;
	const auto top = _first ? side : st::telenokCardGap;
	const auto inset = st::telenokCardInset;
	const auto inner = std::max(bubbleWidth - 2 * inset, 1);
	auto y = top + st::telenokCardHeaderTop + st::telenokCardAvatar;
	if (const auto media = mediaHeight(bubbleWidth)) {
		y += st::telenokCardMediaTop + media;
	}
	const auto hasText = !_data.text.text.isEmpty();
	if (hasText) {
		y += _data.pictures.empty()
			? st::telenokCardTextTop
			: st::telenokCardTextAfterMedia;
		const auto full = _text.countHeight(inner);
		const auto &style = st::messageTextStyle;
		const auto line = std::max(style.lineHeight, style.font->height);
		const auto lines = maxLines();
		result.textCut = lines > 0 && full > lines * line;
		result.textHeight = result.textCut ? (lines * line) : full;
		result.textTop = y;
		y += result.textHeight;
	}
	result.dateInText = hasText && _chips.empty() && !result.textCut;
	if (!result.dateInText) {
		y += st::telenokCardStatusTop;
		result.statusTop = y;
		auto bottom = y + st::telenokCardDateFont->height;
		if (!_chips.empty()) {
			layoutChips(left + inset, y, inner, bottom);
		}
		const auto rowHeight = _chips.empty()
			? st::telenokCardDateFont->height
			: st::telenokCardChipHeight;
		const auto dateWidth = this->dateWidth();
		result.date = QRect(
			left + inset + inner - dateWidth,
			bottom - rowHeight,
			dateWidth,
			rowHeight);
		result.statusHeight = bottom - y;
		y = bottom;
	} else {
		const auto &font = st::telenokCardDateFont;
		result.date = QRect(
			left + inset + inner - dateWidth(),
			result.textTop + result.textHeight - font->height,
			dateWidth(),
			font->height);
	}
	y += st::telenokCardStatusBottom;
	if (!_thread && !_data.mediaWord.isEmpty()) {
		result.open = QRect(left, y, bubbleWidth, st::telenokCardBarHeight);
		y += st::telenokCardBarHeight;
	}
	if (!_thread && _data.hasComments) {
		result.bar = QRect(left, y, bubbleWidth, st::telenokCardBarHeight);
		y += st::telenokCardBarHeight;
	}
	result.bubble = QRect(left, top, bubbleWidth, y - top);
	result.buttonsTop = y;
	return result;
}

int PostCard::resizeGetHeight(int newWidth) {
	_layout = countLayout(newWidth);
	auto height = _layout.buttonsTop;
	if (!_thread) {
		height += int(_buttons.size())
			* (st::telenokCardButtonSkip + st::telenokCardButtonHeight);
	}
	return height;
}

QRect PostCard::bubbleRect() const {
	return _layout.bubble;
}

QRect PostCard::avatarRect(const Layout &layout) const {
	return QRect(
		layout.bubble.x() + st::telenokCardInset,
		layout.bubble.y() + st::telenokCardHeaderTop,
		st::telenokCardAvatar,
		st::telenokCardAvatar);
}

QRect PostCard::joinRect(const Layout &layout) const {
	if (!_data.offerJoin || _thread) {
		return QRect();
	}
	const auto avatar = avatarRect(layout);
	const auto size = st::telenokCardJoin;
	return QRect(
		avatar.x() + avatar.width() - size + 3,
		avatar.y() + avatar.height() - size + 3,
		size,
		size);
}

QRect PostCard::nameRect(const Layout &layout) const {
	const auto left = layout.bubble.x() + st::telenokCardNameLeft;
	return QRect(
		left,
		layout.bubble.y() + st::telenokCardHeaderTop,
		layout.bubble.x() + layout.bubble.width()
			- st::telenokCardInset
			- left,
		st::telenokCardAvatar);
}

QRect PostCard::textRect(const Layout &layout) const {
	if (!layout.textHeight) {
		return QRect();
	}
	return QRect(
		layout.bubble.x() + st::telenokCardInset,
		layout.textTop,
		layout.bubble.width() - 2 * st::telenokCardInset,
		layout.textHeight);
}

void PostCard::paintEvent(QPaintEvent *e) {
	auto p = Painter(this);
	PainterHighQualityEnabler hq(p);
	const auto &layout = _layout;
	const auto bubble = layout.bubble;
	const auto radius = st::telenokCardRadius;
	p.setPen(Qt::NoPen);
	p.setBrush(st::msgInShadow);
	p.drawRoundedRect(bubble.translated(0, st::lineWidth), radius, radius);
	p.setBrush(st::msgInBg);
	p.drawRoundedRect(bubble, radius, radius);

	paintHeader(p, layout);
	paintPictures(p, layout);

	if (const auto text = textRect(layout); !text.isEmpty()) {
		p.setPen(st::historyTextInFg);
		_text.draw(p, {
			.position = text.topLeft(),
			.outerWidth = width(),
			.availableWidth = text.width(),
			.palette = &st::inTextPalette,
			.spoiler = Ui::Text::DefaultSpoilerCache(),
			.now = crl::now(),
			.elisionHeight = layout.textCut ? text.height() : 0,
		});
	}
	paintStatus(p, layout);
	paintBar(p, layout);
	paintButtons(p, layout);
}

void PostCard::paintHeader(Painter &p, const Layout &layout) {
	const auto avatar = avatarRect(layout);
	if (_data.peer) {
		_data.peer->paintUserpic(
			p,
			_userpic,
			avatar.x(),
			avatar.y(),
			avatar.width());
	} else {
		_letters->paintCircle(
			p,
			avatar.x(),
			avatar.y(),
			width(),
			avatar.width());
	}
	if (const auto join = joinRect(layout); !join.isEmpty()) {
		p.setPen(QPen(st::msgInBg->c, 2 * st::lineWidth));
		p.setBrush(st::activeButtonBg);
		p.drawEllipse(join);
		auto pen = QPen(st::activeButtonFg->c);
		pen.setWidthF(1.66 * st::lineWidth);
		pen.setCapStyle(Qt::RoundCap);
		p.setPen(pen);
		const auto c = QPointF(join.center()) + QPointF(0.5, 0.5);
		const auto s = join.width() / 4.5;
		p.drawLine(c - QPointF(s, 0), c + QPointF(s, 0));
		p.drawLine(c - QPointF(0, s), c + QPointF(0, s));
		p.setPen(Qt::NoPen);
	}

	const auto names = nameRect(layout);
	const auto quiet = !_data.quiet.isEmpty();
	const auto nameHeight = st::telenokCardNameStyle.font->height;
	const auto quietHeight = quiet
		? (st::telenokCardQuietTop + st::telenokCardQuietFont->height)
		: 0;
	const auto top = names.y() + (names.height() - nameHeight - quietHeight) / 2;
	const auto verified = _data.verified ? st::dialogsVerifiedIcon.width() : 0;
	const auto nameWidth = std::min(
		_name.maxWidth(),
		names.width() - (verified ? (verified + st::lineWidth * 3) : 0));
	p.setPen(NameColor(_data.colorIndex));
	_name.drawElided(p, names.x(), top, nameWidth);
	if (verified) {
		st::dialogsVerifiedIcon.paint(
			p,
			names.x() + nameWidth + st::lineWidth * 3,
			top + (nameHeight - st::dialogsVerifiedIcon.height()) / 2,
			width());
	}
	if (quiet) {
		p.setFont(st::telenokCardQuietFont);
		p.setPen(st::msgInDateFg);
		p.drawText(
			names.x(),
			top + nameHeight + st::telenokCardQuietTop
				+ st::telenokCardQuietFont->ascent,
			st::telenokCardQuietFont->elided(_data.quiet, names.width()));
	}
}

void PostCard::paintPictures(Painter &p, const Layout &layout) {
	const auto count = int(_pictures.size());
	if (!count) {
		return;
	}
	const auto bubble = layout.bubble;
	const auto top = bubble.y()
		+ st::telenokCardHeaderTop
		+ st::telenokCardAvatar
		+ st::telenokCardMediaTop;
	const auto height = mediaHeight(bubble.width());
	if (count == 1) {
		_pictures[0].rect = QRect(bubble.x(), top, bubble.width(), height);
		PaintRoundImage(p, _pictures[0].rect, pictureImage(0));
		return;
	}
	const auto skip = st::telenokCardMediaSkip;
	const auto cell = (bubble.width() - skip) / 2;
	const auto rowHeight = bubble.width() / 2;
	const auto shown = std::min(count, kMaxGrid);
	for (auto i = 0; i != count; ++i) {
		if (i >= shown) {
			_pictures[i].rect = QRect();
			continue;
		}
		const auto row = i / 2;
		const auto column = i % 2;
		const auto alone = (i == shown - 1) && (shown % 2);
		const auto rect = QRect(
			bubble.x() + column * (cell + skip),
			top + row * (rowHeight + skip),
			alone ? bubble.width() : cell,
			rowHeight);
		_pictures[i].rect = rect;
		PaintRoundImage(p, rect, pictureImage(i));
		if (i == shown - 1 && count > shown) {
			p.fillRect(rect, QColor(0, 0, 0, 96));
			p.setFont(st::telenokCardMoreFont);
			p.setPen(QColor(255, 255, 255));
			p.drawText(
				rect,
				Qt::AlignCenter,
				u"+"_q + QString::number(count - shown));
		}
	}
}

void PostCard::paintDate(Painter &p, QRect rect) {
	const auto &font = st::telenokCardDateFont;
	p.setFont(font);
	p.setPen(st::msgInDateFg);
	auto x = rect.x();
	const auto baseline = rect.y() + (rect.height() - font->height) / 2
		+ font->ascent;
	if (_data.views > 0) {
		const auto &eye = st::historyViewsInIcon;
		eye.paint(
			p,
			x,
			rect.y() + (rect.height() - eye.height()) / 2,
			width());
		x += eye.width() + st::telenokCardEyeSkip;
		const auto views = CountText(_data.views);
		p.drawText(x, baseline, views);
		x += font->width(views) + st::telenokCardDateSkip;
	}
	p.drawText(x, baseline, dateText());
}

void PostCard::paintStatus(Painter &p, const Layout &layout) {
	const auto radius = st::telenokCardChipHeight / 2.;
	auto quiet = st::historyTextInFg->c;
	quiet.setAlphaF(0.08);
	for (const auto &chip : _chips) {
		p.setPen(Qt::NoPen);
		p.setBrush(chip.mine ? st::activeButtonBg->c : quiet);
		p.drawRoundedRect(chip.rect, radius, radius);
		p.setPen(chip.mine ? st::activeButtonFg : st::historyTextInFg);
		chip.text.draw(p, {
			.position = QPoint(
				chip.rect.x() + st::telenokCardChipLeft,
				chip.rect.y()
					+ (chip.rect.height()
						- st::telenokCardChipStyle.font->height) / 2),
			.outerWidth = width(),
			.availableWidth = chip.text.maxWidth(),
		});
	}
	paintDate(p, layout.date);
}

void PostCard::paintBar(Painter &p, const Layout &layout) {
	const auto hairline = [&](QRect rect) {
		p.fillRect(
			rect.x(),
			rect.y(),
			rect.width(),
			st::lineWidth,
			Hairline());
	};
	const auto arrow = [&](QRect rect) {
		const auto &icon = st::telenokCardArrow;
		icon.paint(
			p,
			rect.x() + rect.width() - st::telenokCardArrowRight
				- icon.width(),
			rect.y() + (rect.height() - icon.height()) / 2,
			width());
	};
	const auto &font = st::telenokCardBarFont;
	if (!layout.open.isEmpty()) {
		const auto rect = layout.open;
		hairline(rect);
		const auto baseline = rect.y() + (rect.height() - font->height) / 2
			+ font->ascent;
		auto x = rect.x() + st::telenokCardInset + 4 * st::lineWidth;
		p.setFont(font);
		const auto word = _data.mediaWord + u" \xb7 "_q;
		p.setPen(st::msgInDateFg);
		p.drawText(x, baseline, word);
		x += font->width(word);
		p.setPen(st::msgFileThumbLinkInFg);
		p.drawText(x, baseline, tr::lng_telenok_feed_open_telegram(tr::now));
		arrow(rect);
	}
	if (!layout.bar.isEmpty()) {
		const auto rect = layout.bar;
		hairline(rect);
		const auto faces = int(_faces.size());
		const auto size = st::telenokCardFace;
		const auto y = rect.y() + (rect.height() - size) / 2;
		for (auto i = faces; i != 0;) {
			--i;
			const auto x = rect.x() + st::telenokCardFaceLeft
				+ i * st::telenokCardFaceStep;
			p.setPen(Qt::NoPen);
			p.setBrush(st::msgInBg);
			p.drawEllipse(QRect(x, y, size, size).marginsAdded(
				{ 2, 2, 2, 2 }));
			auto &face = _faces[i];
			const auto &data = _data.commenters[i];
			if (data.peer) {
				data.peer->paintUserpic(p, face.view, x, y, size);
			} else if (!face.photo.isNull()) {
				auto path = QPainterPath();
				path.addEllipse(QRectF(x, y, size, size));
				p.save();
				p.setClipPath(path);
				PaintRoundImage(p, QRect(x, y, size, size), face.photo);
				p.restore();
			} else {
				face.letters->paintCircle(p, x, y, width(), size);
			}
		}
		if (!faces) {
			const auto &icon = st::telenokCardCommentsIcon;
			icon.paint(
				p,
				rect.x() + st::telenokCardInset
					+ (st::telenokCardFace - icon.width()) / 2,
				rect.y() + (rect.height() - icon.height()) / 2,
				width());
		}
		const auto textLeft = rect.x() + (faces
			? (st::telenokCardFaceLeft
				+ (faces - 1) * st::telenokCardFaceStep
				+ size
				+ st::telenokCardInset)
			: st::telenokCardBarTextLeft);
		const auto text = (_data.comments > 0)
			? tr::lng_comments_open_count(
				tr::now,
				lt_count,
				_data.comments)
			: tr::lng_comments_open_none(tr::now);
		p.setFont(font);
		p.setPen(st::msgFileThumbLinkInFg);
		p.drawText(
			textLeft,
			rect.y() + (rect.height() - font->height) / 2 + font->ascent,
			font->elided(
				text,
				rect.x() + rect.width() - textLeft
					- st::telenokCardArrowRight * 3));
		arrow(rect);
	}
}

void PostCard::paintButtons(Painter &p, const Layout &layout) {
	if (_thread) {
		return;
	}
	const auto radius = st::telenokCardButtonRadius;
	const auto skip = st::telenokCardButtonSkip;
	const auto height = st::telenokCardButtonHeight;
	auto y = layout.buttonsTop;
	for (const auto &row : _buttons) {
		y += skip;
		const auto count = int(row.size());
		const auto total = layout.bubble.width() - (count - 1) * skip;
		auto x = layout.bubble.x();
		for (auto i = 0; i != count; ++i) {
			const auto w = (i == count - 1)
				? (layout.bubble.x() + layout.bubble.width() - x)
				: (total / count);
			const auto rect = QRect(x, y, w, height);
			p.setPen(Qt::NoPen);
			p.setBrush(st::msgServiceBg);
			p.drawRoundedRect(rect, radius, radius);
			p.setPen(st::msgServiceFg);
			const auto available = w - 2 * st::telenokCardInset;
			const auto textWidth = std::min(row[i].maxWidth(), available);
			row[i].drawElided(
				p,
				rect.x() + (w - textWidth) / 2,
				rect.y() + (height - st::telenokCardButtonStyle.font->height) / 2,
				textWidth);
			const auto r = int(&row - &_buttons.front());
			if (r < int(_data.buttonLinks.size())
				&& i < int(_data.buttonLinks[r].size())
				&& _data.buttonLinks[r][i]) {
				p.setFont(st::telenokCardDateFont);
				p.drawText(
					rect.x() + w - st::telenokCardInset / 2
						- st::telenokCardDateFont->width(QString(QChar(0x2197))),
					rect.y() + st::telenokCardDateFont->ascent,
					QString(QChar(0x2197)));
			}
			x += w + skip;
		}
		y += height;
	}
}

std::pair<int, int> PostCard::buttonAt(QPoint point) const {
	if (_thread) {
		return { -1, -1 };
	}
	const auto skip = st::telenokCardButtonSkip;
	const auto height = st::telenokCardButtonHeight;
	const auto &bubble = _layout.bubble;
	auto y = _layout.buttonsTop;
	for (auto r = 0; r != int(_buttons.size()); ++r) {
		y += skip;
		if (point.y() >= y && point.y() < y + height) {
			const auto count = int(_buttons[r].size());
			const auto column = std::clamp(
				(point.x() - bubble.x()) * count / std::max(bubble.width(), 1),
				0,
				count - 1);
			return { r, column };
		}
		y += height;
	}
	return { -1, -1 };
}

void PostCard::mouseMoveEvent(QMouseEvent *e) {
	const auto pos = e->pos();
	auto over = avatarRect(_layout).contains(pos)
		|| nameRect(_layout).contains(pos)
		|| _layout.bar.contains(pos)
		|| _layout.open.contains(pos)
		|| (buttonAt(pos).first >= 0);
	for (const auto &chip : _chips) {
		over = over || chip.rect.contains(pos);
	}
	for (const auto &picture : _pictures) {
		over = over || picture.rect.contains(pos);
	}
	if (const auto text = textRect(_layout); text.contains(pos)) {
		over = over
			|| _layout.textCut
			|| (_text.getState(pos - text.topLeft(), text.width()).link
				!= nullptr);
	}
	setCursor(over ? style::cur_pointer : style::cur_default);
}

void PostCard::mousePressEvent(QMouseEvent *e) {
	_pressed = e->pos();
	_pressedOnCard = (e->button() == Qt::LeftButton)
		&& (_layout.bubble.contains(_pressed)
			|| buttonAt(_pressed).first >= 0);
}

void PostCard::mouseReleaseEvent(QMouseEvent *e) {
	if (!_pressedOnCard
		|| (e->pos() - _pressed).manhattanLength() > st::lineWidth * 6) {
		return;
	}
	_pressedOnCard = false;
	const auto pos = e->pos();
	const auto call = [](const auto &callback, auto &&...args) {
		if (callback) {
			callback(std::forward<decltype(args)>(args)...);
		}
	};
	if (const auto [row, column] = buttonAt(pos); row >= 0) {
		call(_callbacks.button, row, column);
		return;
	} else if (joinRect(_layout).contains(pos)) {
		call(_callbacks.join);
		return;
	} else if (avatarRect(_layout).contains(pos)
		|| nameRect(_layout).contains(pos)) {
		call(_callbacks.openAuthor);
		return;
	}
	for (const auto &chip : _chips) {
		if (chip.rect.contains(pos)) {
			call(_callbacks.react, chip.emoji);
			return;
		}
	}
	for (auto i = 0; i != int(_pictures.size()); ++i) {
		if (_pictures[i].rect.contains(pos)) {
			call(_callbacks.openPicture, i);
			return;
		}
	}
	if (_layout.open.contains(pos)) {
		call(_callbacks.open);
		return;
	} else if (_layout.bar.contains(pos)) {
		call(_callbacks.openComments);
		return;
	}
	if (const auto text = textRect(_layout); text.contains(pos)) {
		const auto state = _text.getState(pos - text.topLeft(), text.width());
		if (state.link) {
			ActivateClickHandler(this, state.link, ClickContext{
				.button = Qt::LeftButton,
			});
			return;
		} else if (_layout.textCut) {
			_expanded = true;
			resizeToWidth(width());
			update();
			return;
		}
	}
	// A person's post opens its thread from anywhere on the card.
	if (_data.appThread && !_thread) {
		call(_callbacks.openComments);
	}
}

void PostCard::mouseDoubleClickEvent(QMouseEvent *e) {
	if (_layout.bubble.contains(e->pos()) && _callbacks.react) {
		_callbacks.react(QString());
	}
}

void PostCard::contextMenuEvent(QContextMenuEvent *e) {
	if (_callbacks.menu && _layout.bubble.contains(e->pos())) {
		_callbacks.menu(e->globalPos());
	}
}


FeedHeader::FeedHeader(QWidget *parent, int active, Fn<void()> compose)
: RpWidget(parent)
, _compose(std::move(compose))
, _labels({
	tr::lng_telenok_feed_new(tr::now),
	tr::lng_telenok_feed_following(tr::now),
	tr::lng_telenok_feed_mine(tr::now),
})
, _active(active) {
	setMouseTracking(true);
}

void FeedHeader::setActive(int index) {
	if (_active != index) {
		_active = index;
		update();
	}
}

int FeedHeader::active() const {
	return _active;
}

rpl::producer<int> FeedHeader::activated() const {
	return _activated.events();
}

void FeedHeader::setLeftSkip(int skip) {
	_leftSkip = skip;
	update();
}

int FeedHeader::resizeGetHeight(int newWidth) {
	return st::telenokHeaderHeight;
}

QRect FeedHeader::composeRect() const {
	if (!_compose) {
		return QRect();
	}
	const auto size = st::telenokCardComposeSize;
	return QRect(
		width() - st::telenokHeaderRight - size,
		(height() - size) / 2,
		size,
		size);
}

QRect FeedHeader::capsuleRect() const {
	const auto compose = composeRect();
	const auto side = std::max(
		_leftSkip,
		compose.isEmpty() ? 0 : (width() - compose.x()));
	const auto available = std::max(width() - 2 * side, 0);
	const auto w = std::min(int(st::telenokHeaderSwitchWidth), available);
	const auto h = st::telenokHeaderSwitchHeight;
	return QRect((width() - w) / 2, (height() - h) / 2, w, h);
}

QRect FeedHeader::sectionRect(int index) const {
	const auto capsule = capsuleRect().marginsRemoved({
		st::telenokHeaderSwitchPadding,
		st::telenokHeaderSwitchPadding,
		st::telenokHeaderSwitchPadding,
		st::telenokHeaderSwitchPadding,
	});
	const auto count = int(_labels.size());
	const auto w = capsule.width() / count;
	return QRect(capsule.x() + index * w, capsule.y(), w, capsule.height());
}

void FeedHeader::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	PainterHighQualityEnabler hq(p);
	p.fillRect(rect(), st::topBarBg);
	const auto capsule = capsuleRect();
	p.setPen(Qt::NoPen);
	p.setBrush(st::windowBgOver);
	p.drawRoundedRect(capsule, capsule.height() / 2., capsule.height() / 2.);
	auto pill = st::windowFg->c;
	pill.setAlphaF(0.12);
	const auto active = sectionRect(_active);
	p.setBrush(pill);
	p.drawRoundedRect(active, active.height() / 2., active.height() / 2.);
	p.setFont(st::telenokHeaderFont);
	for (auto i = 0; i != int(_labels.size()); ++i) {
		p.setPen((i == _active) ? st::windowBoldFg : st::windowSubTextFg);
		p.drawText(sectionRect(i), Qt::AlignCenter, _labels[i]);
	}
	if (const auto compose = composeRect(); !compose.isEmpty()) {
		p.setPen(Qt::NoPen);
		p.setBrush(st::activeButtonBg);
		p.drawEllipse(compose);
		st::telenokCardCompose.paintInCenter(p, compose);
	}
}

void FeedHeader::mouseMoveEvent(QMouseEvent *e) {
	const auto over = capsuleRect().contains(e->pos())
		|| composeRect().contains(e->pos());
	setCursor(over ? style::cur_pointer : style::cur_default);
}

void FeedHeader::mousePressEvent(QMouseEvent *e) {
	if (e->button() != Qt::LeftButton) {
		return;
	} else if (composeRect().contains(e->pos())) {
		_compose();
		return;
	}
	for (auto i = 0; i != int(_labels.size()); ++i) {
		if (sectionRect(i).contains(e->pos())) {
			_activated.fire_copy(i);
			return;
		}
	}
}

} // namespace Telenok::Feed
