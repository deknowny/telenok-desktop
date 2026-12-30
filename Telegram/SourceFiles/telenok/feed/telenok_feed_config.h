/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QString>

#include <cstdint>
#include <map>
#include <optional>
#include <vector>

// mthell's signed connectivity config (GET /v1/connectivity, or `t1 cfg`
// over the inline fallback): {"format":1,"key":"k1","payload":"{…}",
// "signature":"<128 hex>"}, Ed25519 over the payload's bytes by a pinned
// key, checked as mthell's connectivity.rs `verify`.
namespace Telenok::Feed {

struct MTProxyRoute {
	QString id;
	QString host; // An IP literal, never a name.
	int port = 0;
	QByteArray secret; // As the wire takes it, dd/ee prefix included.

	[[nodiscard]] static std::optional<MTProxyRoute> Parse(
		const QJsonObject &object);
	[[nodiscard]] static bool ValidSecret(const QByteArray &secret);

	friend inline bool operator==(
		const MTProxyRoute &,
		const MTProxyRoute &) = default;
};

struct ConnectivityConfig {
	static constexpr auto kFormat = 1;
	static constexpr auto kMaxBytes = 256 * 1024;

	uint64_t version = 0; // Only a higher one replaces the kept one.
	int64_t issuedAt = 0;
	uint64_t ttl = 0;
	int routeCount = 0;
	std::vector<MTProxyRoute> mtProxies;
	QByteArray signed_; // The envelope exactly as it came.

	[[nodiscard]] static std::map<QString, QByteArray> PinnedKeys();
	[[nodiscard]] static std::optional<ConnectivityConfig> Verify(
		const QByteArray &envelope,
		const std::map<QString, QByteArray> &keys = PinnedKeys());
	// A verified one with a higher version; anything beats nothing.
	[[nodiscard]] static bool Newer(
		const ConnectivityConfig &candidate,
		const QByteArray &current,
		const std::map<QString, QByteArray> &keys = PinnedKeys());
};

[[nodiscard]] std::optional<QByteArray> FromHex(const QString &text);

} // namespace Telenok::Feed
