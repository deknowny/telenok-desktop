/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/timer.h"
#include "base/weak_ptr.h"
#include "telenok/telenok_server_notices_rules.h"

#include <QtNetwork/QNetworkAccessManager>

namespace Ui {
class RpWidget;
} // namespace Ui

namespace Telenok {

// One for all accounts and windows, alive while some chats list needs it. The
// share of people and what was closed belong to this installation: requests
// say nothing about the account.
class ServerNotices final : public base::has_weak_ptr {
public:
	[[nodiscard]] static std::shared_ptr<ServerNotices> Instance();

	ServerNotices();

	[[nodiscard]] const std::optional<ServerNotice> &current() const {
		return _current.current();
	}
	[[nodiscard]] rpl::producer<std::optional<ServerNotice>> value() const {
		return _current.value();
	}
	[[nodiscard]] rpl::producer<> changes() const {
		return _current.changes() | rpl::to_empty;
	}

	void dismiss(const ServerNotice &notice);
	void shown(const ServerNotice &notice);
	void tapped(const ServerNotice &notice);

private:
	void activeChanged(bool active);
	void refresh();
	void fetch();
	void received(const QByteArray &signedJson);
	void record(const QString &id, const QString &event);

	QNetworkAccessManager _network;
	std::optional<ServerNoticesPackage> _package;
	std::set<QString> _dismissed;
	rpl::variable<std::optional<ServerNotice>> _current;
	base::Timer _boundaryTimer;
	base::Timer _pollTimer;
	crl::time _fetchedAt = 0;
	bool _fetching = false;
	bool _fixture = false;

	rpl::lifetime _lifetime;

};

[[nodiscard]] not_null<Ui::RpWidget*> CreateServerNoticeIcon(
	not_null<Ui::RpWidget*> parent,
	const ServerNotice &notice);

} // namespace Telenok
