/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_guest.h"

#include "lang/lang_keys.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_person.h"
#include "ui/painter.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/discrete_sliders.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/scroll_area.h"
#include "ui/wrap/vertical_layout.h"
#include "ui/ui_utility.h"
#include "styles/style_info.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"
#include "styles/style_window.h"

#include <QtCore/QRegularExpression>
#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kPreloadScreens = 2;

class Popover final : public Ui::RpWidget {
public:
	Popover(QWidget *parent, QString text, Fn<void()> login);

private:
	void paintEvent(QPaintEvent *e) override;

	object_ptr<Ui::FlatLabel> _text;
	object_ptr<Ui::RoundButton> _notNow;
	object_ptr<Ui::RoundButton> _login;

};

Popover::Popover(QWidget *parent, QString text, Fn<void()> login)
: RpWidget(parent)
, _text(this, std::move(text), st::telenokGuestPopoverText)
, _notNow(
	this,
	tr::lng_telenok_guest_not_now(),
	st::telenokGuestPopoverButtonLight)
, _login(this, tr::lng_telenok_guest_login(), st::telenokGuestPopoverButton) {
	const auto &padding = st::telenokGuestPopoverPadding;
	const auto width = st::telenokGuestPopoverWidth;
	_text->resizeToWidth(width - padding.left() - padding.right());
	_text->moveToLeft(padding.left(), padding.top());
	const auto buttonsTop = padding.top()
		+ _text->height()
		+ st::telenokGuestSkip;
	_login->moveToRight(padding.right(), buttonsTop, width);
	_notNow->moveToRight(
		padding.right() + _login->width() + st::telenokFeedChipSkip,
		buttonsTop,
		width);
	resize(width, buttonsTop + _login->height() + padding.bottom());
	_notNow->setClickedCallback([=] { deleteLater(); });
	_login->setClickedCallback([=] {
		deleteLater();
		login();
	});
}

void Popover::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	PainterHighQualityEnabler hq(p);
	p.setPen(Qt::NoPen);
	p.setBrush(st::boxBg);
	const auto radius = st::telenokGuestPopoverRadius;
	p.drawRoundedRect(rect(), radius, radius);
}

class GuestScreen final : public Ui::RpWidget {
public:
	GuestScreen(QWidget *parent, GuestCallbacks callbacks);

private:
	void resizeEvent(QResizeEvent *e) override;
	void paintEvent(QPaintEvent *e) override;

	void setupLeft();
	void setupRight();
	void requestPage();
	void requestTopics();
	void refreshChips();
	void addPosts(const FeedPage &page);
	void checkPreload();
	void showPopover(QRect global, QString text);
	void updateGeometries();

	const GuestCallbacks _callbacks;
	const std::unique_ptr<QNetworkAccessManager> _network;

	object_ptr<Ui::IconButton> _menu;
	object_ptr<Ui::RpWidget> _card;
	object_ptr<Ui::FlatLabel> _title;
	object_ptr<Ui::FlatLabel> _about;
	object_ptr<Ui::RoundButton> _phone;
	object_ptr<Ui::RoundButton> _qr;

	object_ptr<Ui::SettingsSlider> _tabs;
	object_ptr<Ui::RpWidget> _chips;
	std::vector<std::pair<std::optional<int>, QString>> _topics;
	std::vector<object_ptr<Ui::RoundButton>> _chipButtons;
	std::optional<int> _topic;
	object_ptr<Ui::ScrollArea> _scroll;
	QPointer<Ui::VerticalLayout> _posts;
	object_ptr<Ui::FlatLabel> _empty;

	std::optional<QString> _cursor;
	bool _loading = false;
	bool _exhausted = false;
	int _generation = 0;
	QPointer<Popover> _popover;

};

GuestScreen::GuestScreen(QWidget *parent, GuestCallbacks callbacks)
: RpWidget(parent)
, _callbacks(std::move(callbacks))
, _network(std::make_unique<QNetworkAccessManager>())
, _menu(this, st::topBarMenuToggle)
, _card(this)
, _title(_card.data(), tr::lng_telenok_guest_title(), st::telenokGuestTitle)
, _about(_card.data(), tr::lng_telenok_guest_about(), st::telenokGuestAbout)
, _phone(_card.data(), tr::lng_telenok_guest_phone(), st::telenokGuestButton)
, _qr(_card.data(), tr::lng_telenok_guest_qr(), st::telenokGuestButtonLight)
, _tabs(this, st::telenokFeedTabs)
, _chips(this)
, _scroll(this, st::defaultScrollArea)
, _empty(this, tr::lng_telenok_feed_loading(), st::telenokGuestAbout) {
	setupLeft();
	setupRight();
	requestTopics();
	requestPage();
}

void GuestScreen::setupLeft() {
	_menu->setClickedCallback(_callbacks.settings);
	_card->paintRequest(
	) | rpl::on_next([=] {
		auto p = QPainter(_card.data());
		PainterHighQualityEnabler hq(p);
		p.setPen(Qt::NoPen);
		p.setBrush(st::windowBgOver);
		const auto radius = st::telenokGuestCardRadius;
		p.drawRoundedRect(_card->rect(), radius, radius);
		const auto size = st::telenokGuestIconSize;
		const auto icon = QRect(
			(_card->width() - size) / 2,
			st::telenokGuestCardPadding.top(),
			size,
			size);
		p.setBrush(st::lightButtonBg);
		p.drawEllipse(icon);
		st::telenokFeedButtonIcon.paintInCenter(p, icon);
	}, _card->lifetime());
	_phone->setTextTransform(Ui::RoundButtonTextTransform::NoTransform);
	_qr->setTextTransform(Ui::RoundButtonTextTransform::NoTransform);
	_phone->setClickedCallback(_callbacks.phone);
	_qr->setClickedCallback(_callbacks.qr);
}

void GuestScreen::setupRight() {
	_tabs->setSections({
		tr::lng_telenok_feed_new(tr::now),
		tr::lng_telenok_feed_following(tr::now),
		tr::lng_telenok_feed_mine(tr::now),
	});
	_tabs->setActiveSectionFast(0);
	_tabs->sectionActivated(
	) | rpl::on_next([=](int index) {
		if (!index) {
			return;
		}
		const auto rect = QRect(
			_tabs->mapToGlobal(QPoint(_tabs->lookupSectionLeft(index), 0)),
			QSize(_tabs->width() / 3, _tabs->height()));
		crl::on_main(this, [=] {
			_tabs->setActiveSection(0);
			showPopover(rect, (index == 1)
				? tr::lng_telenok_guest_channels(tr::now)
				: tr::lng_telenok_guest_posts(tr::now));
		});
	}, _tabs->lifetime());

	_posts = _scroll->setOwnedWidget(object_ptr<Ui::VerticalLayout>(this));
	_scroll->scrollTopValue(
	) | rpl::on_next([=] {
		checkPreload();
	}, _scroll->lifetime());
	_topics.push_back({
		std::nullopt,
		tr::lng_telenok_feed_all_topics(tr::now),
	});
	refreshChips();
}

void GuestScreen::requestTopics() {
	const auto server = ServerUrl();
	if (!server) {
		return;
	}
	const auto reply = _network->get(QNetworkRequest(
		TopicsRequest(*server).url));
	QObject::connect(reply, &QNetworkReply::finished, this, [=] {
		reply->deleteLater();
		const auto order = ParseTopicOrder(reply->readAll());
		if (!order) {
			return;
		}
		for (const auto &topic : order->topics) {
			if (int(_topics.size()) > st::telenokFeedChipsMax) {
				break;
			}
			auto label = topic.label.split(
				QRegularExpression(u"\\s*[·,/|]\\s*"_q),
				Qt::SkipEmptyParts).value(0).trimmed();
			while (label.startsWith('#')) {
				label.remove(0, 1);
			}
			if (!label.isEmpty()) {
				label[0] = label[0].toUpper();
				_topics.push_back({ topic.id, label });
			}
		}
		refreshChips();
	});
}

void GuestScreen::refreshChips() {
	_chipButtons.clear();
	for (const auto &[id, label] : _topics) {
		auto button = object_ptr<Ui::RoundButton>(
			_chips.data(),
			rpl::single(label),
			(id == _topic) ? st::telenokFeedChipActive : st::telenokFeedChip);
		const auto topic = id;
		button->setClickedCallback(crl::guard(this, [=] {
			if (_topic == topic) {
				return;
			}
			_topic = topic;
			_cursor = std::nullopt;
			_exhausted = false;
			_loading = false;
			++_generation;
			_posts->clear();
			requestPage();
			crl::on_main(this, [=] { refreshChips(); });
		}));
		button->show();
		_chipButtons.push_back(std::move(button));
	}
	updateGeometries();
}

void GuestScreen::requestPage() {
	const auto server = ServerUrl();
	if (_loading || _exhausted || !server) {
		if (!server) {
			_empty->setText(tr::lng_telenok_feed_empty_new(tr::now));
		}
		return;
	}
	_loading = true;
	const auto request = FeedRequest(
		*server,
		_cursor,
		kPageLimit,
		QString(),
		_topic);
	auto network = QNetworkRequest(request->url);
	network.setTransferTimeout(kRequestTimeoutMs);
	network.setRawHeader("Accept", "application/json");
	const auto reply = _network->get(network);
	const auto generation = _generation;
	QObject::connect(reply, &QNetworkReply::finished, this, [=] {
		reply->deleteLater();
		if (generation != _generation) {
			return;
		}
		_loading = false;
		const auto status = reply->attribute(
			QNetworkRequest::HttpStatusCodeAttribute).toInt();
		const auto page = (status == 200)
			? ParseFeedPage(reply->readAll())
			: std::nullopt;
		if (!page) {
			_exhausted = true;
		} else {
			_cursor = page->nextCursor;
			_exhausted = !page->nextCursor;
			addPosts(*page);
		}
		_empty->setText(tr::lng_telenok_feed_empty_new(tr::now));
		updateGeometries();
	});
}

void GuestScreen::addPosts(const FeedPage &page) {
	const auto loginPhone = _callbacks.phone;
	for (const auto &post : page.items) {
		auto entry = PersonEntry{
			.post = PersonPost::FromAny(post),
			.info = ServerPostInfo{
				.postId = post.id,
				.authorId = post.author.id,
				.score = post.score,
			},
		};
		if (entry.post.empty()) {
			continue;
		}
		auto guest = PersonCard::Guest{
			.comment = [=](QRect rect) {
				showPopover(rect, tr::lng_telenok_guest_comment(tr::now));
			},
			.react = [=](QRect rect) {
				showPopover(rect, tr::lng_telenok_guest_react(tr::now));
			},
		};
		if (!post.personPost()) {
			guest.subscribe = [=](QRect rect) {
				showPopover(rect, tr::lng_telenok_guest_subscribe(tr::now));
			};
		}
		const auto card = _posts->add(object_ptr<PersonCard>(
			_posts.data(),
			_network.get(),
			std::move(entry),
			[](bool) {},
			[] {},
			std::move(guest)));
		if (qEnvironmentVariableIsSet("TELENOK_SCREENS_GUEST_POPOVER")
			&& !post.personPost()
			&& !_popover) {
			// The CI screenshot of the log-in ask, without clicking blind.
			crl::on_main(card, [=] {
				const auto rect = card->subscribeGlobalRect();
				if (!rect.isEmpty()) {
					showPopover(rect, tr::lng_telenok_guest_subscribe(tr::now));
				}
			});
		}
	}
	_posts->resizeToWidth(_scroll->width());
}

void GuestScreen::checkPreload() {
	if (_loading || _exhausted) {
		return;
	}
	const auto left = _scroll->scrollTopMax() - _scroll->scrollTop();
	if (left < kPreloadScreens * _scroll->height()) {
		requestPage();
	}
}

void GuestScreen::showPopover(QRect global, QString text) {
	if (_popover) {
		_popover->deleteLater();
	}
	const auto popover = Ui::CreateChild<Popover>(
		this,
		std::move(text),
		_callbacks.phone);
	const auto local = mapFromGlobal(global.bottomRight());
	const auto x = std::clamp(
		local.x() - popover->width(),
		0,
		std::max(width() - popover->width(), 0));
	const auto y = std::min(
		local.y() + st::telenokFeedChipSkip,
		std::max(height() - popover->height(), 0));
	popover->moveToLeft(x, y);
	popover->show();
	popover->raise();
	_popover = popover;
}

void GuestScreen::updateGeometries() {
	const auto wide = (width() >= st::telenokGuestColumnMin);
	const auto left = wide ? st::telenokGuestColumnWidth : width();
	const auto top = st::telenokGuestTopHeight;
	_menu->moveToLeft(0, 0);

	const auto &margin = st::telenokGuestCardMargin;
	const auto &padding = st::telenokGuestCardPadding;
	const auto cardWidth = left - margin.left() - margin.right();
	const auto inner = cardWidth - padding.left() - padding.right();
	auto y = padding.top() + st::telenokGuestIconSize + st::telenokGuestSkip;
	_title->resizeToWidth(inner);
	_title->moveToLeft(padding.left(), y);
	y += _title->height() + st::telenokGuestSkip / 2;
	_about->resizeToWidth(inner);
	_about->moveToLeft(padding.left(), y);
	y += _about->height() + st::telenokGuestSkip;
	_phone->setFullWidth(inner);
	_phone->moveToLeft(padding.left(), y);
	y += _phone->height() + st::telenokGuestSkip / 2;
	_qr->setFullWidth(inner);
	_qr->moveToLeft(padding.left(), y);
	y += _qr->height() + padding.bottom();
	_card->setGeometry(margin.left(), margin.top(), cardWidth, y);

	const auto right = width() - left;
	const auto feedVisible = wide && right > 0;
	_tabs->setVisible(feedVisible);
	_chips->setVisible(feedVisible);
	_scroll->setVisible(feedVisible);
	_empty->setVisible(feedVisible && _posts && !_posts->count());
	if (!feedVisible) {
		return;
	}
	const auto tabsWidth = std::min(right, st::telenokFeedTabsWidth);
	_tabs->resizeToWidth(tabsWidth);
	_tabs->moveToLeft(left + (right - tabsWidth) / 2, 0);
	_chips->setGeometry(left, top, right, st::telenokFeedChipsHeight);
	const auto skip = st::telenokFeedChipSkip;
	const auto available = right - 2 * st::telenokFeedChipsLeft;
	auto total = 0;
	auto count = 0;
	for (const auto &button : _chipButtons) {
		const auto next = total + (count ? skip : 0) + button->width();
		if (next > available) {
			break;
		}
		total = next;
		++count;
	}
	auto chipLeft = (right - total) / 2;
	for (auto i = 0; i != int(_chipButtons.size()); ++i) {
		const auto &button = _chipButtons[i];
		button->setVisible(i < count);
		button->moveToLeft(chipLeft, st::telenokFeedChipsTop);
		chipLeft += button->width() + skip;
	}
	const auto feedTop = top + st::telenokFeedChipsHeight;
	_scroll->setGeometry(left, feedTop, right, height() - feedTop);
	_posts->resizeToWidth(right);
	_empty->resizeToWidth(std::min(right, st::telenokFeedEmptyWidth));
	_empty->moveToLeft(
		left + (right - _empty->width()) / 2,
		feedTop + (height() - feedTop) / 3);
}

void GuestScreen::resizeEvent(QResizeEvent *e) {
	updateGeometries();
}

void GuestScreen::paintEvent(QPaintEvent *e) {
	auto p = QPainter(this);
	const auto wide = (width() >= st::telenokGuestColumnMin);
	const auto left = wide ? st::telenokGuestColumnWidth : width();
	p.fillRect(QRect(0, 0, left, height()), st::dialogsBg);
	p.fillRect(QRect(left, 0, width() - left, height()), st::windowBgOver);
	p.fillRect(QRect(left, 0, st::lineWidth, height()), st::shadowFg);

	const auto &search = st::telenokGuestSearch;
	const auto searchRect = QRect(
		search.left(),
		search.top(),
		left - search.left() - search.right(),
		st::telenokGuestTopHeight - search.top() - search.bottom());
	PainterHighQualityEnabler hq(p);
	p.setPen(Qt::NoPen);
	p.setBrush(st::windowBgOver);
	const auto radius = searchRect.height() / 2.;
	p.drawRoundedRect(searchRect, radius, radius);

	const auto photo = st::telenokGuestSkeletonPhoto;
	const auto line = st::telenokGuestSkeletonLine;
	const auto x = st::telenokGuestSkeletonLeft;
	for (auto i = 0; i != 2; ++i) {
		const auto y = st::telenokGuestSkeletonTop
			+ i * st::telenokGuestSkeletonRow;
		p.drawEllipse(x, y, photo, photo);
		const auto textLeft = x + photo + x;
		const auto textWidth = left - textLeft - 3 * x;
		p.drawRoundedRect(
			QRect(textLeft, y + line, textWidth / 2, line),
			line / 2.,
			line / 2.);
		p.drawRoundedRect(
			QRect(textLeft, y + 3 * line, textWidth * 3 / 4, line),
			line / 2.,
			line / 2.);
	}
	if (wide) {
		p.fillRect(QRect(left, 0, width() - left, st::telenokGuestTopHeight + st::telenokFeedChipsHeight), st::topBarBg);
	}
}

} // namespace

object_ptr<Ui::RpWidget> CreateGuestScreen(
		not_null<QWidget*> parent,
		GuestCallbacks callbacks) {
	return object_ptr<GuestScreen>(parent.get(), std::move(callbacks));
}

} // namespace Telenok::Feed
