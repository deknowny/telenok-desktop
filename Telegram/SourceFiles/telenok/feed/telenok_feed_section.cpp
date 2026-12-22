/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_section.h"

#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "telenok/feed/telenok_feed_api.h"
#include "telenok/feed/telenok_feed_button.h"
#include "telenok/feed/telenok_feed_card.h"
#include "telenok/feed/telenok_feed_link.h"
#include "telenok/feed/telenok_feed_list.h"
#include "ui/layers/generic_box.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/fields/input_field.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/shadow.h"
#include "ui/ui_utility.h"
#include "window/window_adaptive.h"
#include "window/window_session_controller.h"
#include "styles/style_info.h"
#include "styles/style_layers.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_widgets.h"
#include "styles/style_window.h"

#include <QtNetwork/QNetworkAccessManager>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok::Feed {

Section::Section(
	QWidget *parent,
	not_null<Window::SessionController*> controller)
: Window::SectionWidget(parent, controller)
, _topBar(this)
, _shadow(this)
, _data(std::make_unique<FeedData>(&controller->session()))
, _list(this, controller, _data.get()) {
	setupTopBar();
	_shadow->raise();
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
	_refresh.create(_topBar.data(), st::telenokFeedRefresh);
	_refresh->setAccessibleName(tr::lng_telenok_feed_refresh(tr::now));
	_refresh->setClickedCallback([=] {
		_list->refresh();
	});
	_data->state(
	) | rpl::on_next([=](const FeedState &state) {
		_refresh->setDisabled(state.loading);
	}, _refresh->lifetime());
	controller()->adaptive().oneColumnValue(
	) | rpl::on_next([=](bool one) {
		_back->setVisible(one);
		updateControlsGeometry();
	}, lifetime());
}

void Section::updateControlsGeometry() {
	_topBar->resizeToWidth(width());
	_topBar->moveToLeft(0, 0);
	if (_back) {
		_back->moveToLeft(0, (_topBar->height() - _back->height()) / 2);
	}
	if (_refresh) {
		_refresh->moveToRight(
			0,
			(_topBar->height() - _refresh->height()) / 2,
			width());
	}
	const auto top = _topBar->height();
	_shadow->setGeometry(0, top, width(), st::lineWidth);
	_list->setGeometry(0, top, width(), std::max(height() - top, 0));
}

void Section::keyPressEvent(QKeyEvent *e) {
	if (e->matches(QKeySequence::Refresh)) {
		_list->refresh();
	} else {
		SectionWidget::keyPressEvent(e);
	}
}

void Section::resizeEvent(QResizeEvent *e) {
	updateControlsGeometry();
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
	return (dynamic_cast<Memento*>(memento.get()) != nullptr);
}

std::shared_ptr<Window::SectionMemento> Section::createMemento() {
	return std::make_shared<Memento>();
}

bool Section::floatPlayerHandleWheelEvent(QEvent *e) {
	return false;
}

QRect Section::floatPlayerAvailableRect() {
	return mapToGlobal(rect());
}

object_ptr<Window::SectionWidget> Memento::createWidget(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		Window::Column column,
		const QRect &geometry) {
	if (column == Window::Column::Third) {
		return nullptr;
	}
	auto result = object_ptr<Section>(parent, controller);
	result->setGeometry(geometry);
	return result;
}

void ShowFeed(not_null<Window::SessionController*> controller) {
	controller->showSection(std::make_shared<Memento>());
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
