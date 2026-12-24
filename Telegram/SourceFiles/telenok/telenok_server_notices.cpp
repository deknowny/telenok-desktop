/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/telenok_server_notices.h"

#include "base/qt_signal_producer.h"
#include "base/unixtime.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "core/version.h"
#include "lang/lang_keys.h"
#include "telenok/feed/telenok_feed_link.h"
#include "ui/emoji_config.h"
#include "ui/painter.h"
#include "ui/rp_widget.h"
#include "styles/style_basic.h"
#include "styles/style_menu_icons.h"
#include "styles/style_widgets.h"

#include <QtCore/QFile>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QUuid>
#include <QtGui/QGuiApplication>
#include <QtNetwork/QNetworkReply>
#include <QtNetwork/QNetworkRequest>

namespace Telenok {
namespace {

constexpr auto kSignedPref = "telenok_notices_signed";
constexpr auto kDismissedPref = "telenok_notices_dismissed";
constexpr auto kSeedPref = "telenok_notices_seed";
constexpr auto kFetchPause = 15 * crl::time(1000);
constexpr auto kLongestWait = int64_t(3600);
constexpr auto kIconSize = 36;

[[nodiscard]] QString Seed() {
	auto &settings = Core::App().settings();
	const auto stored = settings.readPref<QByteArray>(kSeedPref);
	if (!stored.isEmpty()) {
		return QString::fromLatin1(stored);
	}
	const auto created = QUuid::createUuid().toByteArray(
		QUuid::WithoutBraces);
	settings.writePref<QByteArray>(kSeedPref, created);
	return QString::fromLatin1(created);
}

[[nodiscard]] std::set<QString> ReadDismissed() {
	auto result = std::set<QString>();
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kDismissedPref);
	for (const auto &key : QJsonDocument::fromJson(stored).array()) {
		result.emplace(key.toString());
	}
	return result;
}

[[nodiscard]] std::optional<QUrl> Endpoint(const QString &tail) {
	auto result = Feed::ServerUrl();
	if (result) {
		auto path = result->path();
		while (path.endsWith(QChar('/'))) {
			path.chop(1);
		}
		result->setPath(path + u"/v1/chat-list-notices"_q + tail);
	}
	return result;
}

[[nodiscard]] bool Active() {
	return QGuiApplication::applicationState() == Qt::ApplicationActive;
}

[[nodiscard]] const style::icon &SymbolIcon(const ServerNotice &notice) {
	const auto &symbol = notice.symbol;
	if (symbol == u"bell.fill"_q) {
		return st::menuIconNotifications;
	} else if (symbol == u"arrow.down.circle.fill"_q) {
		return st::menuIconDownload;
	} else if (symbol == u"megaphone.fill"_q) {
		return st::menuIconChannel;
	} else if (symbol == u"sparkles"_q) {
		return st::menuIconPremium;
	} else if (symbol == u"gearshape.fill"_q) {
		return st::menuIconSettings;
	} else if (symbol == u"paintpalette.fill"_q) {
		return st::menuIconPalette;
	} else if (symbol == u"lock.shield.fill"_q
		|| symbol == u"exclamationmark.shield.fill"_q
		|| notice.style == ServerNotice::Style::Critical) {
		return st::menuIconLock;
	}
	return st::menuIconInfo;
}

} // namespace

std::shared_ptr<ServerNotices> ServerNotices::Instance() {
	static auto Weak = std::weak_ptr<ServerNotices>();
	auto result = Weak.lock();
	if (!result) {
		Weak = result = std::make_shared<ServerNotices>();
	}
	return result;
}

ServerNotices::ServerNotices()
: _dismissed(ReadDismissed())
, _boundaryTimer([=] { refresh(); })
, _pollTimer([=] { fetch(); }) {
	// The payload as published, from a file: to look at a notice without
	// publishing it. Nothing is asked from the server or sent to it.
	const auto fixture = qEnvironmentVariable("TELENOK_NOTICE_FIXTURE");
	if (!fixture.isEmpty()) {
		_fixture = true;
		auto file = QFile(fixture);
		if (file.open(QIODevice::ReadOnly)) {
			_package = ServerNoticesPackage::Parse(file.readAll());
		}
		refresh();
		return;
	}
	const auto stored = Core::App().settings().readPref<QByteArray>(
		kSignedPref);
	if (!stored.isEmpty()) {
		_package = ServerNoticesPackage::Verify(stored);
	}
	refresh();

	base::qt_signal_producer(
		static_cast<QGuiApplication*>(QCoreApplication::instance()),
		&QGuiApplication::applicationStateChanged
	) | rpl::on_next([=](Qt::ApplicationState state) {
		activeChanged(state == Qt::ApplicationActive);
	}, _lifetime);
	activeChanged(Active());
}

void ServerNotices::activeChanged(bool active) {
	if (!active) {
		_pollTimer.cancel();
		return;
	}
	refresh();
	fetch();
	_pollTimer.callEach((_package ? _package->pollSeconds() : 60)
		* crl::time(1000));
}

void ServerNotices::refresh() {
	_boundaryTimer.cancel();
	if (!_package) {
		return;
	}
	const auto now = int64_t(base::unixtime::now());
	auto selection = _package->select(now, {
		.language = NoticeLanguage(Lang::Id()),
		.version = QString::fromLatin1(TelenokVersionStr),
		.build = TelenokVersion,
		.seed = Seed(),
	}, _dismissed);
	if (const auto boundary = selection.nextBoundary) {
		_boundaryTimer.callOnce(crl::time(1000)
			* std::clamp(*boundary - now, int64_t(1), kLongestWait));
	}
	_current = std::move(selection.notice);
}

void ServerNotices::fetch() {
	const auto now = crl::now();
	const auto url = Endpoint(QString());
	if (!url
		|| _fetching
		|| (_fetchedAt && now - _fetchedAt < kFetchPause)) {
		return;
	}
	_fetching = true;
	_fetchedAt = now;
	auto request = QNetworkRequest(*url);
	request.setTransferTimeout(
		(_package ? _package->timeoutSeconds() : 15) * 1000);
	request.setRawHeader("Accept", "application/json");
	const auto reply = _network.get(request);
	QObject::connect(reply, &QNetworkReply::downloadProgress, reply, [=](
			qint64 ready,
			qint64) {
		if (ready > ServerNoticesPackage::kMaxBytes) {
			reply->abort();
		}
	});
	QObject::connect(
		reply,
		&QNetworkReply::finished,
		&_network,
		crl::guard(this, [=] {
			reply->deleteLater();
			_fetching = false;
			const auto status = reply->attribute(
				QNetworkRequest::HttpStatusCodeAttribute).toInt();
			if (reply->error() == QNetworkReply::NoError && status == 200) {
				received(reply->readAll());
			}
		}));
}

void ServerNotices::received(const QByteArray &signedJson) {
	auto package = ServerNoticesPackage::Verify(signedJson);
	if (!package || (_package && package->version() <= _package->version())) {
		return;
	}
	_package = std::move(package);
	Core::App().settings().writePref<QByteArray>(kSignedPref, signedJson);
	if (_pollTimer.isActive()) {
		_pollTimer.callEach(_package->pollSeconds() * crl::time(1000));
	}
	refresh();
}

void ServerNotices::dismiss(const ServerNotice &notice) {
	const auto id = notice.id;
	if (!notice.dismissible
		|| !_dismissed.emplace(notice.dismissKey()).second) {
		return;
	}
	if (!_fixture) {
		auto list = QJsonArray();
		for (const auto &key : _dismissed) {
			list.push_back(key);
		}
		Core::App().settings().writePref<QByteArray>(
			kDismissedPref,
			QJsonDocument(list).toJson(QJsonDocument::Compact));
	}
	record(id, u"dismiss"_q);

	// Later: this is called by the close button the change can delete.
	crl::on_main(this, [=] { refresh(); });
}

void ServerNotices::shown(const ServerNotice &notice) {
	static auto Once = std::set<QString>(); // One for a launch.
	if (Once.emplace(notice.id).second) {
		record(notice.id, u"impression"_q);
	}
}

void ServerNotices::tapped(const ServerNotice &notice) {
	record(notice.id, u"tap"_q);
}

void ServerNotices::record(const QString &id, const QString &event) {
	const auto url = Endpoint(u"/events"_q);
	if (!url || _fixture) {
		return;
	}
	auto request = QNetworkRequest(*url);
	request.setTransferTimeout(15 * 1000);
	request.setHeader(
		QNetworkRequest::ContentTypeHeader,
		u"application/json"_q);
	const auto reply = _network.post(
		request,
		QJsonDocument(QJsonObject{
			{ u"id"_q, id },
			{ u"event"_q, event },
		}).toJson(QJsonDocument::Compact));
	QObject::connect(
		reply,
		&QNetworkReply::finished,
		reply,
		&QObject::deleteLater);
}

not_null<Ui::RpWidget*> CreateServerNoticeIcon(
		not_null<Ui::RpWidget*> parent,
		const ServerNotice &notice) {
	const auto result = Ui::CreateChild<Ui::RpWidget>(parent);
	const auto size = style::ConvertScale(kIconSize);
	result->resize(size, size);
	const auto emoji = notice.emoji.isEmpty()
		? nullptr
		: Ui::Emoji::Find(notice.emoji);
	const auto icon = &SymbolIcon(notice);
	const auto style = notice.style;
	result->paintOn([=](QPainter &p) {
		if (emoji) {
			const auto full = Ui::Emoji::GetSizeLarge();
			const auto side = full / style::DevicePixelRatio();
			const auto shift = (size - side) / 2;
			Ui::Emoji::Draw(p, emoji, full, shift, shift);
			return;
		}
		auto hq = PainterHighQualityEnabler(p);
		p.setPen(Qt::NoPen);
		p.setBrush((style == ServerNotice::Style::Critical)
			? st::attentionButtonFg->c
			: (style == ServerNotice::Style::Important)
			? QColor(0xff, 0x95, 0x00)
			: st::windowBgActive->c);
		p.drawEllipse(0, 0, size, size);
		icon->paint(
			p,
			(size - icon->width()) / 2,
			(size - icon->height()) / 2,
			size,
			st::windowFgActive->c);
	});
	return result;
}

} // namespace Telenok
