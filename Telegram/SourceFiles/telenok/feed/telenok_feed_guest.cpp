/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_guest.h"

#include "lang/lang_cloud_manager.h"
#include "lang/lang_keys.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_card.h"
#include "telenok/feed/telenok_feed_demo.h"
#include "telenok/feed/telenok_feed_thread.h"
#include "window/themes/window_theme.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "ui/painter.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/scroll_area.h"
#include "ui/wrap/vertical_layout.h"
#include "ui/ui_utility.h"
#include "styles/style_info.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"
#include "styles/style_window.h"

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
	void addPosts(const std::vector<PersonPost> &posts);
	void showTab(int index);
	void openThread(const CardData &card);
	void checkPreload();
	void showPopover(QRect global, QString text);
	void updateGeometries();

	const GuestCallbacks _callbacks;
	const std::unique_ptr<QNetworkAccessManager> _network;
	const bool _demo = false;

	object_ptr<Ui::IconButton> _menu;
	object_ptr<Ui::RpWidget> _card;
	object_ptr<Ui::FlatLabel> _title;
	object_ptr<Ui::FlatLabel> _about;
	object_ptr<Ui::RoundButton> _phone;
	object_ptr<Ui::RoundButton> _qr;

	object_ptr<FeedHeader> _header;
	object_ptr<Ui::ScrollArea> _scroll;
	QPointer<Ui::VerticalLayout> _posts;
	object_ptr<Ui::FlatLabel> _empty;
	object_ptr<Ui::RpWidget> _thread = { nullptr };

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
, _demo(Demo::Enabled())
, _menu(this, st::topBarMenuToggle)
, _card(this)
, _title(_card.data(), tr::lng_telenok_guest_title(), st::telenokGuestTitle)
, _about(_card.data(), tr::lng_telenok_guest_about(), st::telenokGuestAbout)
, _phone(_card.data(), tr::lng_telenok_guest_phone(), st::telenokGuestButton)
, _qr(_card.data(), tr::lng_telenok_guest_qr(), st::telenokGuestButtonLight)
, _header(this, 0, [=] {
	if (!_demo) {
		showPopover(
			QRect(
				_header->mapToGlobal(QPoint(_header->width(), 0)),
				QSize(1, _header->height())),
			tr::lng_telenok_guest_posts(tr::now));
	}
})
, _scroll(this, st::defaultScrollArea)
, _empty(this, tr::lng_telenok_feed_loading(), st::telenokGuestAbout) {
	if (_demo
		&& qEnvironmentVariable("TELENOK_THEME") == u"dark"_q
		&& !Window::Theme::IsNightMode()) {
		// The system's light mode would turn it back: off for the demo.
		Core::App().settings().setSystemDarkModeEnabled(false);
		crl::on_main(this, [] {
			Window::Theme::ToggleNightMode();
			// No «Keep this theme?» over the screenshots.
			Window::Theme::KeepApplied();
		});
	}
	// TELENOK_LANG (the CI screenshots): the language Telegram's pack is
	// downloaded for without logging in, kept in the work dir for the next
	// start, as the intro's «Продолжить на русском» does.
	if (const auto lang = qEnvironmentVariable("TELENOK_LANG")
		; !lang.isEmpty() && Lang::LanguageIdOrDefault(Lang::Id()) != lang) {
		crl::on_main(this, [=] {
			Lang::CurrentCloudManager().switchToLanguage(lang);
		});
	}
	setupLeft();
	setupRight();
	if (_demo) {
		showTab(Demo::StartTab());
		if (Demo::StartThread()) {
			const auto posts = Demo::New();
			if (!posts.empty()) {
				openThread(Demo::Card(posts.front()));
			}
		}
	} else {
		requestPage();
	}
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
	_header->activated(
	) | rpl::on_next([=](int index) {
		if (_demo) {
			showTab(index);
			return;
		} else if (!index) {
			return;
		}
		const auto rect = _header->sectionRect(index);
		showPopover(
			QRect(_header->mapToGlobal(rect.topLeft()), rect.size()),
			(index == 1)
				? tr::lng_telenok_guest_channels(tr::now)
				: tr::lng_telenok_guest_posts(tr::now));
	}, _header->lifetime());

	_posts = _scroll->setOwnedWidget(object_ptr<Ui::VerticalLayout>(this));
	_scroll->scrollTopValue(
	) | rpl::on_next([=] {
		checkPreload();
	}, _scroll->lifetime());
}

void GuestScreen::showTab(int index) {
	_header->setActive(index);
	_posts->clear();
	_scroll->scrollToY(0);
	addPosts((index == 1)
		? Demo::Following()
		: (index == 2)
		? Demo::Mine()
		: Demo::New());
	_exhausted = true;
	updateGeometries();
}

void GuestScreen::openThread(const CardData &card) {
	auto page = _demo ? Demo::Thread(card.key) : std::nullopt;
	if (!page) {
		page = CommentsPage{ .postId = card.key, .thread = u"telenok"_q };
	}
	_thread = CreateThreadScreen(this, _network.get(), ThreadDescriptor{
		.card = card,
		.postId = card.key,
		.page = std::move(page),
		.back = crl::guard(this, [=] {
			crl::on_main(this, [=] {
				_thread.destroy();
				updateGeometries();
			});
		}),
	});
	_thread->show();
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
		QString());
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
			auto posts = std::vector<PersonPost>();
			for (const auto &post : page->items) {
				posts.push_back(PersonPost::FromAny(post));
			}
			addPosts(posts);
		}
		_empty->setText(tr::lng_telenok_feed_empty_new(tr::now));
		updateGeometries();
	});
}

void GuestScreen::addPosts(const std::vector<PersonPost> &posts) {
	for (const auto &post : posts) {
		if (post.empty()) {
			continue;
		}
		auto data = _demo ? Demo::Card(post) : CardFromServer(post);
		// A guest is in no channel: «+» on a channel's avatar asks to log in.
		data.offerJoin = !_demo && post.channel;
		const auto first = !_posts->count();
		const auto ask = [=](QString text) {
			return [=] {
				showPopover(
					QRect(QCursor::pos(), QSize(1, 1)),
					text);
			};
		};
		auto callbacks = CardCallbacks{
			.join = ask(tr::lng_telenok_guest_subscribe(tr::now)),
			.react = [=](QString) {
				if (!_demo) {
					ask(tr::lng_telenok_guest_react(tr::now))();
				}
			},
		};
		const auto card = _posts->add(object_ptr<PostCard>(
			_posts.data(),
			_network.get(),
			data,
			CardCallbacks(),
			false));
		callbacks.openComments = crl::guard(card, [=] {
			if (_demo || card->data().appThread) {
				openThread(card->data());
			} else {
				ask(tr::lng_telenok_guest_comment(tr::now))();
			}
		});
		card->setCallbacks(std::move(callbacks));
		card->setFirst(first);
		if (qEnvironmentVariableIsSet("TELENOK_SCREENS_GUEST_POPOVER")
			&& data.offerJoin
			&& !_popover) {
			// The CI screenshot of the log-in ask, without clicking blind.
			crl::on_main(card, [=] {
				const auto bubble = card->bubbleRect();
				showPopover(
					QRect(
						card->mapToGlobal(bubble.topLeft()),
						QSize(
							st::telenokCardNameLeft,
							st::telenokCardHeaderTop + st::telenokCardAvatar)),
					tr::lng_telenok_guest_subscribe(tr::now));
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
	_header->setVisible(feedVisible);
	_scroll->setVisible(feedVisible);
	_empty->setVisible(feedVisible && _posts && !_posts->count());
	if (_thread) {
		_thread->setVisible(feedVisible);
	}
	if (!feedVisible) {
		return;
	}
	_header->resizeToWidth(right);
	_header->moveToLeft(left, 0);
	const auto feedTop = _header->height();
	_scroll->setGeometry(left, feedTop, right, height() - feedTop);
	_posts->resizeToWidth(right);
	_empty->resizeToWidth(std::min(right, st::telenokFeedEmptyWidth));
	_empty->moveToLeft(
		left + (right - _empty->width()) / 2,
		feedTop + (height() - feedTop) / 3);
	if (_thread) {
		_thread->setGeometry(left, 0, right, height());
		_thread->raise();
	}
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
}

} // namespace

object_ptr<Ui::RpWidget> CreateGuestScreen(
		not_null<QWidget*> parent,
		GuestCallbacks callbacks) {
	return object_ptr<GuestScreen>(parent.get(), std::move(callbacks));
}

} // namespace Telenok::Feed
