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
#include "data/data_web_page.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/history_item_components.h"
#include "history/history_item_reply_markup.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_link.h"
#include "ui/basic_click_handlers.h"
#include "ui/click_handler.h"
#include "ui/controls/swipe_handler.h"
#include "ui/empty_userpic.h"
#include "ui/grouped_layout.h"
#include "ui/image/image.h"
#include "ui/painter.h"
#include "ui/text/text_options.h"
#include "ui/text/text_utilities.h"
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
constexpr auto kMaxStrip = 4; // iOS placeStrip.
constexpr auto kMaxMosaic = 10; // The thread's whole album.
constexpr auto kMaxCutTries = 24;
// iOS's swipe to share: the action at 60 pt (tdesktop's own threshold is 50).
constexpr auto kSwipeThreshold = 60.;
constexpr auto kSwipeDefaultThreshold = 50.;
constexpr auto kSwipeMax = 180;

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

void PaintRoundedImage(
		QPainter &p,
		QRect rect,
		const QImage &image,
		int radius) {
	if (radius <= 0) {
		PaintRoundImage(p, rect, image);
		return;
	}
	auto path = QPainterPath();
	path.addRoundedRect(QRectF(rect), radius, radius);
	p.save();
	p.setClipPath(path);
	PaintRoundImage(p, rect, image);
	p.restore();
}

// Where a text may end before «Подробнее» (iOS telenokFeedCutAtSentence):
// a paragraph's end or a sentence's, followed by a space or a new line.
[[nodiscard]] std::vector<int> SentenceEnds(const QString &text) {
	auto result = std::vector<int>();
	const auto enders = QString::fromUtf8(".!?\xe2\x80\xa6\xc2\xbb)");
	for (auto i = 0; i != text.size(); ++i) {
		const auto c = text[i];
		if (c == '\n') {
			result.push_back(i);
		} else if (enders.contains(c) && i + 1 < text.size()) {
			const auto next = text[i + 1];
			if (next == ' ' || next == '\n') {
				result.push_back(i + 1);
			}
		}
	}
	return result;
}

[[nodiscard]] int TrimmedLength(const QString &text, int length) {
	while (length > 0 && text[length - 1].isSpace()) {
		--length;
	}
	return length;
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
		} else if (const auto page = media->webpage()) {
			// Telegram's link preview (iOS TelenokFeedPost.link): the site,
			// the title, the text and a picture.
			if (!result.link
				&& !page->failed
				&& !page->pendingTill
				&& !page->url.isEmpty()) {
				auto link = CardLink{
					.site = !page->siteName.isEmpty()
						? page->siteName
						: !QUrl(page->url).host().isEmpty()
						? QUrl(page->url).host()
						: page->displayUrl,
					.title = page->title,
					.text = page->description.text,
					.url = page->url,
				};
				if (const auto photo = page->photo) {
					link.picture = {
						.photo = photo,
						.context = item->fullId(),
						.width = photo->width(),
						.height = photo->height(),
					};
				}
				result.link = std::move(link);
			}
			continue;
		} else if (const auto photo = media->photo()) {
			result.pictures.push_back({
				.photo = photo,
				.context = item->fullId(),
				.width = photo->width(),
				.height = photo->height(),
			});
		} else if (result.mediaWord.isEmpty()) {
			const auto document = media->document();
			result.mediaWord = (document && document->isVideoFile())
				? tr::lng_in_dlg_video(tr::now)
				: tr::lng_telenok_feed_attachment(tr::now);
		}
	}
	if (!result.pictures.empty()) {
		result.link = std::nullopt;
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
	if (!_thread) {
		setupSwipe();
	}
}

PostCard::~PostCard() = default;

const CardData &PostCard::data() const {
	return _data;
}

void PostCard::setData(CardData data) {
	const auto samePictures = (data.pictures.size() == _data.pictures.size())
		&& (data.link.has_value() == _data.link.has_value())
		&& (data.key == _data.key);
	auto pictures = std::move(_pictures);
	_data = std::move(data);
	prepare();
	if (samePictures) {
		const auto count = std::min(pictures.size(), _pictures.size());
		for (auto i = 0; i != int(count); ++i) {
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
	_cut = Cut();
	if (const auto &link = _data.link) {
		_linkTitle.setText(st::webPageTitleStyle, link->title);
		_linkText.setText(st::webPageDescriptionStyle, link->text);
	}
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
	// The link preview's picture goes after the post's own.
	auto all = _data.pictures;
	if (_data.link) {
		all.push_back(_data.link->picture);
	}
	for (auto i = 0; i != int(all.size()); ++i) {
		const auto &picture = all[i];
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

bool PostCard::strip() const {
	// iOS at the default visuality (TelenokFeedAdaptiveLayout, v 0.2): an
	// album is one row of tiles under the text; its thread shows it whole.
	return !_thread && (_data.pictures.size() > 1);
}

int PostCard::lineHeight() const {
	const auto &style = st::messageTextStyle;
	return std::max(style.lineHeight, style.font->height);
}

int PostCard::mediaHeight(int width) const {
	if (_data.pictures.empty()) {
		return 0;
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

int PostCard::layoutPictures(
		Layout &layout,
		int left,
		int top,
		int width) const {
	const auto count = int(_data.pictures.size());
	layout.pictures.assign(count, QRect());
	if (!count) {
		return 0;
	}
	const auto skip = st::telenokCardMediaSkip;
	if (strip()) {
		// iOS placeStrip: four square slots in the text column.
		const auto inset = st::telenokCardInset;
		const auto inner = width - 2 * inset;
		const auto tile = std::max((inner - (kMaxStrip - 1) * skip) / kMaxStrip, 1);
		const auto shown = std::min(count, kMaxStrip);
		for (auto i = 0; i != shown; ++i) {
			layout.pictures[i] = QRect(
				left + inset + i * (tile + skip),
				top,
				tile,
				tile);
		}
		return tile;
	} else if (count == 1) {
		const auto height = mediaHeight(width);
		layout.pictures[0] = QRect(left, top, width, height);
		return height;
	}
	// The thread: Telegram's album (iOS chatMessageBubbleMosaicLayout).
	const auto shown = std::min(count, kMaxMosaic);
	auto sizes = std::vector<QSize>();
	for (auto i = 0; i != shown; ++i) {
		const auto &picture = _data.pictures[i];
		auto size = QSize(picture.width, picture.height);
		if (size.isEmpty()) {
			size = pictureImage(i).size();
		}
		sizes.push_back(size.isEmpty() ? QSize(1000, 1000) : size);
	}
	const auto group = Ui::LayoutMediaGroup(
		sizes,
		width,
		st::historyGroupWidthMin,
		skip);
	auto right = 1;
	auto bottom = 0;
	for (const auto &entry : group) {
		right = std::max(right, entry.geometry.x() + entry.geometry.width());
	}
	const auto scale = double(width) / right;
	for (auto i = 0; i != int(group.size()); ++i) {
		const auto &g = group[i].geometry;
		const auto x1 = int(std::round(g.x() * scale));
		const auto y1 = int(std::round(g.y() * scale));
		const auto x2 = int(std::round((g.x() + g.width()) * scale));
		const auto y2 = int(std::round((g.y() + g.height()) * scale));
		layout.pictures[i] = QRect(left + x1, top + y1, x2 - x1, y2 - y1);
		bottom = std::max(bottom, y2);
	}
	return bottom;
}

int PostCard::layoutLink(
		Layout &layout,
		int left,
		int top,
		int width) const {
	// Telegram's link preview (iOS placeLink, the thumbnail variant): the
	// block in the channel's colour, site, title and text, a small picture
	// top right.
	const auto &link = *_data.link;
	const auto &padding = st::telenokCardLinkPadding;
	const auto block = QRect(
		left + st::telenokCardInset,
		top,
		width - 2 * st::telenokCardInset,
		0);
	const auto picture = (link.picture.photo
		|| !link.picture.image.isNull()
		|| !link.picture.url.isEmpty());
	const auto size = st::telenokCardLinkPicture;
	const auto innerWidth = block.width() - padding.left() - padding.right();
	const auto textWidth = std::max(
		picture ? (innerWidth - size - padding.right()) : innerWidth,
		1);
	auto y = top + padding.top();
	y += st::webPageTitleFont->height;
	layout.linkTitleTop = y;
	if (!link.title.isEmpty()) {
		const auto line = st::webPageTitleFont->height;
		y += std::min(
			_linkTitle.countHeight(textWidth),
			st::telenokCardLinkTitleLines * line);
	}
	layout.linkTextTop = y;
	if (!link.text.isEmpty()) {
		const auto line = st::webPageDescriptionFont->height;
		y += std::min(
			_linkText.countHeight(textWidth),
			st::telenokCardLinkTextLines * line);
	}
	layout.linkTextWidth = textWidth;
	if (picture) {
		layout.linkPicture = QRect(
			block.x() + block.width() - padding.right() + 2 - size,
			top + padding.top(),
			size,
			size);
		y = std::max(y, layout.linkPicture.y() + size);
	} else {
		layout.linkPicture = QRect();
	}
	y += padding.bottom();
	layout.link = QRect(block.x(), top, block.width(), y - top);
	return y;
}

void PostCard::countCut(int width) {
	if (_cut.width == width) {
		return;
	}
	_cut = Cut{ .width = width };
	const auto lines = maxLines();
	if (!lines || _data.text.text.isEmpty()) {
		return;
	}
	const auto line = lineHeight();
	if (_text.countHeight(width) <= lines * line) {
		return;
	}
	_cut.cut = true;

	// The text can end no later than where the full one's last shown line
	// does.
	const auto last = _text.getState(
		QPoint(width - 1, lines * line - (line / 2)),
		width);
	const auto text = Drawable(_data.text);
	const auto limit = std::clamp(int(last.symbol) + 1, 1, int(text.text.size()));
	const auto &font = st::messageTextStyle.font;
	const auto space = font->spacew;
	const auto moreWidth = font->width(
		tr::lng_telenok_feed_read_more(tr::now));
	const auto context = Ui::Text::MarkedContext{
		.repaint = crl::guard(this, [=] { update(); }),
	};
	// Lines the shown part takes with «Подробнее» after it, and where the
	// word goes.
	const auto measure = [&](int length, bool dots) {
		auto shown = Ui::Text::Mid(text, 0, length);
		if (dots) {
			shown.text.append(QChar(0x2026));
		}
		_cutText.setMarkedText(
			st::messageTextStyle,
			shown,
			Ui::ItemTextDefaultOptions(),
			context);
		const auto widths = _cutText.countLineWidths(width);
		auto count = int(widths.size());
		const auto right = widths.empty() ? 0 : widths.back();
		auto more = QPoint(right + space, (count - 1) * line);
		if (!count || right + space + moreWidth > width) {
			more = QPoint(0, count * line);
			++count;
		}
		return std::make_pair(count, more);
	};
	const auto accept = [&](int length, bool dots) {
		const auto [count, more] = measure(length, dots);
		_cut.lines = count;
		_cut.more = more;
	};

	// Where a sentence or a paragraph ends, with «Подробнее» after it.
	const auto minLines = std::max(2, int(std::round(lines * 0.6)));
	auto ends = SentenceEnds(text.text);
	std::sort(ends.begin(), ends.end(), std::greater<>());
	ends.erase(std::unique(ends.begin(), ends.end()), ends.end());
	auto tries = 0;
	for (const auto position : ends) {
		if (position > limit) {
			continue;
		}
		const auto length = TrimmedLength(text.text, position);
		if (!length) {
			continue;
		}
		const auto [count, more] = measure(length, false);
		if (count <= lines) {
			if (count >= minLines) {
				_cut.lines = count;
				_cut.more = more;
				return;
			}
			break;
		} else if (++tries > kMaxCutTries) {
			break;
		}
	}

	// Else the chat's «… Подробнее»: as many words as fit.
	auto bounds = std::vector<int>();
	for (auto i = 1; i < limit; ++i) {
		if (text.text[i].isSpace() && !text.text[i - 1].isSpace()) {
			bounds.push_back(i);
		}
	}
	if (bounds.empty()) {
		for (auto i = 1; i <= limit; ++i) {
			bounds.push_back(i);
		}
	}
	auto from = 0;
	auto till = int(bounds.size()) - 1;
	auto found = 0;
	while (from <= till) {
		const auto middle = (from + till) / 2;
		const auto length = TrimmedLength(text.text, bounds[middle]);
		if (length > 0 && measure(length, true).first <= lines) {
			found = length;
			from = middle + 1;
		} else {
			till = middle - 1;
		}
	}
	accept(std::max(found, 1), true);
}

const Ui::Text::String &PostCard::shownText() const {
	return _cut.cut ? _cutText : _text;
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
	const auto pictures = !_data.pictures.empty();
	const auto stripped = strip();
	if (pictures && !stripped) {
		y += st::telenokCardMediaTop;
		y += layoutPictures(result, left, y, bubbleWidth);
	}
	const auto hasText = !_data.text.text.isEmpty();
	if (hasText) {
		y += (pictures && !stripped)
			? st::telenokCardTextAfterMedia
			: st::telenokCardTextTop;
		result.textCut = _cut.cut;
		result.textHeight = _cut.cut
			? (_cut.lines * lineHeight())
			: _text.countHeight(inner);
		result.textTop = y;
		y += result.textHeight;
	}
	if (stripped) {
		y += hasText ? st::telenokCardStripTop : st::telenokCardMediaTop;
		y += layoutPictures(result, left, y, bubbleWidth);
	}
	if (_data.link) {
		y += hasText ? st::telenokCardLinkTop : st::telenokCardMediaTop;
		y = layoutLink(result, left, y, bubbleWidth);
	}
	// The time goes at the end of the text when the text is the last thing.
	result.dateInText = hasText
		&& _chips.empty()
		&& !result.textCut
		&& !stripped
		&& !_data.link;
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
	const auto bubbleWidth = std::min(
		newWidth - 2 * st::telenokCardSide,
		st::telenokCardMaxWidth);
	countCut(std::max(bubbleWidth - 2 * st::telenokCardInset, 1));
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
	if (const auto shift = swipeShift()) {
		paintSwipe(p, layout);
		p.translate(shift, 0);
	}
	p.setPen(Qt::NoPen);
	p.setBrush(st::msgInShadow);
	p.drawRoundedRect(bubble.translated(0, st::lineWidth), radius, radius);
	p.setBrush(st::msgInBg);
	p.drawRoundedRect(bubble, radius, radius);

	paintHeader(p, layout);
	paintPictures(p, layout);

	if (const auto text = textRect(layout); !text.isEmpty()) {
		p.setPen(st::historyTextInFg);
		shownText().draw(p, {
			.position = text.topLeft(),
			.outerWidth = width(),
			.availableWidth = text.width(),
			.palette = &st::inTextPalette,
			.spoiler = Ui::Text::DefaultSpoilerCache(),
			.now = crl::now(),
		});
		paintMore(p, layout);
	}
	paintLink(p, layout);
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
	const auto count = int(layout.pictures.size());
	if (!count) {
		return;
	}
	const auto stripped = strip();
	auto shown = 0;
	auto row = QRect();
	for (auto i = 0; i != count; ++i) {
		const auto &rect = layout.pictures[i];
		if (!rect.isEmpty()) {
			shown = i + 1;
			row = row.united(rect);
		}
	}
	if (stripped) {
		// The row's outer corners rounded (iOS innerRadius).
		auto path = QPainterPath();
		const auto radius = st::telenokCardStripRadius;
		path.addRoundedRect(QRectF(row), radius, radius);
		p.save();
		p.setClipPath(path);
	}
	for (auto i = 0; i != shown; ++i) {
		const auto &rect = layout.pictures[i];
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
	if (stripped) {
		p.restore();
	}
}

void PostCard::paintMore(Painter &p, const Layout &layout) {
	if (!layout.textCut) {
		return;
	}
	const auto text = textRect(layout);
	const auto &font = st::messageTextStyle.font;
	const auto line = lineHeight();
	p.setFont(font);
	p.setPen(st::historyLinkInFg);
	p.drawText(
		text.x() + _cut.more.x(),
		text.y() + _cut.more.y() + (line - font->height) / 2 + font->ascent,
		tr::lng_telenok_feed_read_more(tr::now));
}

void PostCard::paintLink(Painter &p, const Layout &layout) {
	if (!_data.link || layout.link.isEmpty()) {
		return;
	}
	const auto &link = *_data.link;
	const auto &block = layout.link;
	const auto &color = NameColor(_data.colorIndex);
	auto cache = Ui::Text::QuotePaintCache();
	cache.bg = color->c;
	cache.bg.setAlphaF(0.12);
	cache.outlines[0] = color->c;
	cache.outlines[0].setAlphaF(0.9);
	cache.outlines[1] = cache.outlines[2] = QColor(0, 0, 0, 0);
	cache.header = cache.icon = cache.bg;
	Ui::Text::ValidateQuotePaintCache(cache, st::messageQuoteStyle);
	Ui::Text::FillQuotePaint(p, block, cache, st::messageQuoteStyle);

	const auto &padding = st::telenokCardLinkPadding;
	const auto left = block.x() + padding.left();
	const auto available = layout.linkTextWidth;
	p.setFont(st::webPageTitleFont);
	p.setPen(color);
	p.drawText(
		left,
		block.y() + padding.top() + st::webPageTitleFont->ascent,
		st::webPageTitleFont->elided(link.site, available));
	p.setPen(st::historyTextInFg);
	if (!link.title.isEmpty()) {
		_linkTitle.draw(p, {
			.position = QPoint(left, layout.linkTitleTop),
			.outerWidth = width(),
			.availableWidth = available,
			.palette = &st::inTextPalette,
			.elisionLines = st::telenokCardLinkTitleLines,
		});
	}
	if (!link.text.isEmpty()) {
		_linkText.draw(p, {
			.position = QPoint(left, layout.linkTextTop),
			.outerWidth = width(),
			.availableWidth = available,
			.palette = &st::inTextPalette,
			.elisionLines = st::telenokCardLinkTextLines,
		});
	}
	if (!layout.linkPicture.isEmpty()) {
		PaintRoundedImage(
			p,
			layout.linkPicture,
			pictureImage(int(_data.pictures.size())),
			st::telenokCardLinkPictureRadius);
	}
}

int PostCard::swipeShift() const {
	if (!_swipe.translation) {
		return 0;
	}
	// As a chat's message follows the swipe to answer.
	const auto shift = _swipe.inverted
		? _swipe.translation
		: -_swipe.translation;
	const auto max = style::ConvertScale(kSwipeMax);
	return std::clamp(shift, -max, max);
}

void PostCard::paintSwipe(Painter &p, const Layout &layout) {
	// iOS ChatMessageSwipeToReplyNode(action: .share), as tdesktop draws
	// the chat's swipe to answer: a round share icon in the room the card
	// leaves, its ring filling up to the threshold.
	constexpr auto kBouncePart = 0.25;
	const auto shift = swipeShift();
	const auto ratio = std::min(_swipe.ratio, 1.);
	const auto reach = _swipe.reachRatio;
	const auto size = st::historyFastShareSize;
	const auto bubble = layout.bubble;
	const auto skip = st::telenokCardSide;
	const auto x = (shift < 0)
		? (bubble.x() + bubble.width() + shift + skip)
		: (bubble.x() + shift - skip - size);
	const auto rect = QRect(
		x,
		bubble.y() + (bubble.height() - size) / 2,
		size,
		size);
	const auto center = QRectF(rect).center();
	const auto reachScale = std::clamp(
		(reach > kBouncePart) ? (kBouncePart * 2 - reach) : reach,
		0.,
		1.);
	const auto stroke = style::ConvertFloatScale(2.);
	p.save();
	p.setOpacity(ratio);
	p.translate(center);
	p.scale(1. + reachScale, 1. + reachScale);
	p.translate(-center);
	p.setPen(Qt::NoPen);
	p.setBrush(st::msgServiceBg);
	p.drawEllipse(rect);
	st::historyFastShareIcon.paintInCenter(p, rect);
	auto pen = QPen(st::msgServiceFg->c);
	pen.setWidthF(stroke);
	p.setPen(pen);
	p.setBrush(Qt::NoBrush);
	p.drawArc(
		QRectF(rect).marginsRemoved({ stroke, stroke, stroke, stroke }),
		90 * 16,
		-int(ratio * 360 * 16));
	p.restore();
}

void PostCard::setupSwipe() {
	Ui::Controls::SetupSwipeHandler({
		.widget = this,
		.scroll = v::null,
		.update = [=](Ui::Controls::SwipeContextData data) {
			_swipe = data;
			update();
		},
		.init = [=](Ui::Controls::SwipeHandlerInitData data) {
			auto result = Ui::Controls::SwipeHandlerFinishData();
			// The other way is the chat's swipe back: not the card's.
			if (data.direction == Qt::RightToLeft
				|| !_callbacks.share
				|| !_layout.bubble.contains(data.cursorPosition)) {
				return result;
			}
			result.msgBareId = 1;
			result.speedRatio = kSwipeThreshold / kSwipeDefaultThreshold;
			result.callback = [=] {
				if (_callbacks.share) {
					_callbacks.share();
				}
			};
			return result;
		},
	});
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
	for (const auto &rect : _layout.pictures) {
		over = over || rect.contains(pos);
	}
	over = over || _layout.link.contains(pos);
	if (const auto text = textRect(_layout); text.contains(pos)) {
		over = over
			|| _layout.textCut
			|| (shownText().getState(pos - text.topLeft(), text.width()).link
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
	for (auto i = 0; i != int(_layout.pictures.size()); ++i) {
		if (_layout.pictures[i].contains(pos)) {
			call(_callbacks.openPicture, i);
			return;
		}
	}
	if (_data.link && _layout.link.contains(pos)) {
		UrlClickHandler::Open(_data.link->url);
		return;
	}
	if (_layout.open.contains(pos)) {
		call(_callbacks.open);
		return;
	} else if (_layout.bar.contains(pos)) {
		call(_callbacks.openComments);
		return;
	}
	if (const auto text = textRect(_layout); text.contains(pos)) {
		const auto state = shownText().getState(
			pos - text.topLeft(),
			text.width());
		if (state.link) {
			ActivateClickHandler(this, state.link, ClickContext{
				.button = Qt::LeftButton,
			});
			return;
		} else if (_layout.textCut) {
			_expanded = true;
			_cut = Cut();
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
