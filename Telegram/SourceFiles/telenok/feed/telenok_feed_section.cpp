/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_section.h"

#include "data/data_chat_participant_status.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_button.h"
#include "telenok/feed/telenok_feed_card.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_list.h"
#include "ui/layers/generic_box.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/discrete_sliders.h"
#include "ui/widgets/fields/input_field.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/popup_menu.h"
#include "ui/widgets/shadow.h"
#include "ui/ui_utility.h"
#include "window/window_adaptive.h"
#include "window/window_session_controller.h"
#include "window/window_session_controller_link_info.h"
#include "styles/style_info.h"
#include "styles/style_layers.h"
#include "styles/style_menu_icons.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"
#include "styles/style_window.h"

#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {
namespace {

constexpr auto kVisualityPref = "telenok_feed_visuality_choice";
constexpr auto kTabPref = "telenok_feed_tab";

[[nodiscard]] int TabIndex(Tab tab) {
	return (tab == Tab::New) ? 0 : (tab == Tab::Following) ? 1 : 2;
}

[[nodiscard]] Tab TabFromIndex(int index) {
	return (index == 1) ? Tab::Following : (index == 2) ? Tab::Mine : Tab::New;
}

[[nodiscard]] double Visuality(not_null<Main::Session*> session) {
	const auto stored = session->local().readPref<QByteArray>(kVisualityPref);
	auto ok = false;
	const auto value = stored.toDouble(&ok);
	return ok ? value : 0.5;
}

} // namespace

Section::Section(
	QWidget *parent,
	not_null<Window::SessionController*> controller,
	Tab tab)
: Window::SectionWidget(parent, controller)
, _tab(tab)
, _topBar(this, TabIndex(tab), [=] { writePost(); })
, _shadow(this) {
	setupTopBar();
	showTab(tab);
	Link::For(&controller->session())->start(Visuality(&controller->session()));
	SetFeedShown(controller, true);
}

Section::~Section() {
	SetFeedShown(controller(), false);
}

void Section::setupTopBar() {
	_back.create(_topBar.data(), st::historyTopBarBack);
	_back->setClickedCallback([=] {
		controller()->showBackFromStack();
	});
	controller()->adaptive().oneColumnValue(
	) | rpl::on_next([=](bool one) {
		_back->setVisible(one);
		_topBar->setLeftSkip(one ? _back->width() : 0);
		updateControlsGeometry();
	}, lifetime());

	_topBar->activated(
	) | rpl::on_next([=](int index) {
		showTab(TabFromIndex(index));
	}, _topBar->lifetime());
}

void Section::showTab(Tab tab) {
	const auto index = TabIndex(tab);
	const auto session = &controller()->session();
	if (!_data[index]) {
		_data[index] = std::make_unique<FeedData>(session, tab);
	}
	if (!_lists[index]) {
		_lists[index] = Ui::CreateChild<FeedList>(
			this,
			controller(),
			_data[index].get(),
			crl::guard(this, [=](Tab tab) {
				showTab(tab);
			}));
	}
	_tab = tab;
	_topBar->setActive(index);
	session->local().writePref<QByteArray>(
		kTabPref,
		QByteArray::number(index));
	for (auto i = 0; i != int(_lists.size()); ++i) {
		if (const auto list = _lists[i].data()) {
			list->setVisible(i == index);
			list->setActive(_shown && i == index);
		}
	}
	updateControlsGeometry();
	_shadow->raise();
}

void Section::updateControlsGeometry() {
	_topBar->resizeToWidth(width());
	_topBar->moveToLeft(0, 0);
	if (_back) {
		_back->moveToLeft(0, (_topBar->height() - _back->height()) / 2);
	}
	const auto top = _topBar->height();
	_shadow->setGeometry(0, top, width(), st::lineWidth);
	const auto rect = QRect(
		0,
		top,
		width(),
		std::max(height() - top, 0));
	for (const auto &list : _lists) {
		if (list) {
			list->setGeometry(rect);
		}
	}
}

void Section::resizeEvent(QResizeEvent *e) {
	updateControlsGeometry();
}

void Section::showAnimatedHook(const Window::SectionSlideParams &params) {
	_shown = false;
}

void Section::showFinishedHook() {
	_shown = true;
	showTab(_tab);
}

QPixmap Section::grabForShowAnimation(
		const Window::SectionSlideParams &params) {
	if (params.withTopBarShadow) {
		_shadow->hide();
	}
	auto result = Ui::GrabWidget(this);
	if (params.withTopBarShadow) {
		_shadow->show();
	}
	return result;
}

bool Section::showInternal(
		not_null<Window::SectionMemento*> memento,
		const Window::SectionShow &params) {
	if (const auto feed = dynamic_cast<Memento*>(memento.get())) {
		showTab(feed->tab());
		return true;
	}
	return false;
}

std::shared_ptr<Window::SectionMemento> Section::createMemento() {
	for (const auto &list : _lists) {
		if (list) {
			list->setActive(false);
		}
	}
	return std::make_shared<Memento>(_tab);
}

bool Section::floatPlayerHandleWheelEvent(QEvent *e) {
	return false;
}

QRect Section::floatPlayerAvailableRect() {
	return mapToGlobal(rect());
}

void Section::writePost() {
	controller()->showPeerByLink(Window::PeerByLinkInfo{
		.usernameOrId = BotUsername(),
		.resolveType = Window::ResolveType::BotStart,
		.startToken = u"post"_q,
	});
}

Memento::Memento(Tab tab) : _tab(tab) {
}

object_ptr<Window::SectionWidget> Memento::createWidget(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		Window::Column column,
		const QRect &geometry) {
	if (column == Window::Column::Third) {
		return nullptr;
	}
	auto result = object_ptr<Section>(parent, controller, _tab);
	result->setGeometry(geometry);
	return result;
}

void ShowFeed(not_null<Window::SessionController*> controller) {
	const auto stored = controller->session().local().readPref<QByteArray>(
		kTabPref);
	controller->showSection(
		std::make_shared<Memento>(TabFromIndex(stored.toInt())));
}

void ShowServerBox(not_null<Window::SessionController*> controller) {
	controller->show(Box([=](not_null<Ui::GenericBox*> box) {
		box->setTitle(tr::lng_telenok_feed_server());
		const auto field = box->addRow(object_ptr<Ui::InputField>(
			box,
			st::defaultInputField,
			rpl::single(DefaultServer().toString()),
			ServerAddress()));
		field->setInputMethodHints(Qt::ImhUrlCharactersOnly
			| Qt::ImhNoAutoUppercase
			| Qt::ImhNoPredictiveText);
		box->addRow(object_ptr<Ui::FlatLabel>(
			box,
			tr::lng_telenok_feed_server_about(
				lt_address,
				rpl::single(DefaultServer().toString())),
			st::telenokFeedServerAbout));
		const auto status = box->addRow(object_ptr<Ui::FlatLabel>(
			box,
			QString(),
			st::telenokFeedServerAbout));
		const auto network = box->lifetime().make_state<
			QNetworkAccessManager>();
		box->addButton(tr::lng_settings_save(), [=] {
			SetServerAddress(field->getLastText());
			box->closeBox();
		});
		box->addLeftButton(tr::lng_telenok_feed_server_check(), [=] {
			const auto value = field->getLastText().trimmed();
			const auto base = QUrl(value);
			if (!base.isValid()
				|| (base.scheme() != u"http"_q && base.scheme() != u"https"_q)
				|| base.host().isEmpty()) {
				status->setText(tr::lng_telenok_feed_server_bad(tr::now));
				return;
			}
			auto path = value;
			while (path.endsWith('/')) {
				path.chop(1);
			}
			auto request = QNetworkRequest(QUrl(path + u"/healthz"_q));
			request.setTransferTimeout(10000);
			const auto reply = network->get(request);
			QObject::connect(reply, &QNetworkReply::finished, status, [=] {
				reply->deleteLater();
				const auto code = reply->attribute(
					QNetworkRequest::HttpStatusCodeAttribute).toInt();
				status->setText(!code
					? tr::lng_telenok_feed_server_fail(
						tr::now,
						lt_error,
						reply->errorString())
					: (code == 200)
					? tr::lng_telenok_feed_server_ok(tr::now)
					: tr::lng_telenok_feed_server_status(
						tr::now,
						lt_status,
						QString::number(code)));
			});
		});
		box->addButton(tr::lng_cancel(), [=] {
			box->closeBox();
		});
	}));
}

} // namespace Telenok::Feed
