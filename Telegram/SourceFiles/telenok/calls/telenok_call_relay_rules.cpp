/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_relay_rules.h"

#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtNetwork/QHostAddress>

#include <cmath>
#include <limits>

namespace Telenok::Calls {
namespace {

constexpr auto kHeaderSize = 3;
constexpr auto kOpensBeforeExpireMs = int64_t(15'000);

[[nodiscard]] QByteArray Header(RelayOp op, uint16_t channel) {
	auto result = QByteArray();
	result.append(char(op));
	result.append(char(channel >> 8));
	result.append(char(channel & 0xFF));
	return result;
}

} // namespace

QByteArray RelayModeKey(RelayMode mode) {
	switch (mode) {
	case RelayMode::Always: return "always";
	case RelayMode::Never: return "never";
	case RelayMode::Auto: break;
	}
	return "auto";
}

RelayMode RelayModeFromKey(const QByteArray &key) {
	return (key == "always")
		? RelayMode::Always
		: (key == "never")
		? RelayMode::Never
		: RelayMode::Auto;
}

RelayOutcome ChooseRelayOutcome(RelayMode mode, bool relayReady) {
	return (mode == RelayMode::Never)
		? RelayOutcome::Direct
		: relayReady
		? RelayOutcome::Relay
		: (mode == RelayMode::Always)
		? RelayOutcome::Blocked
		: RelayOutcome::Direct;
}

std::optional<int64_t> StartWithoutGrantAfter(RelayMode mode) {
	return (mode == RelayMode::Auto)
		? std::make_optional(int64_t(2'000))
		: std::nullopt;
}

bool RelayGrant::opens(int64_t nowMs) const {
	return !expiresAt || (expiresAt - nowMs > kOpensBeforeExpireMs);
}

std::optional<RelayGrant> RelayGrant::Parse(const QByteArray &json) {
	const auto object = QJsonDocument::fromJson(json).object();
	auto result = RelayGrant{
		.url = QUrl(object.value(QStringLiteral("url")).toString()),
		.token = object.value(QStringLiteral("token")).toString(),
		.expiresAt = int64_t(
			std::llround(object.value(QStringLiteral("exp")).toDouble() * 1000.)),
	};
	const auto scheme = result.url.scheme();
	for (const auto ch : result.token) {
		if (ch.unicode() <= 0x20 || ch.unicode() > 0x7E) {
			return std::nullopt; // It goes to a header.
		}
	}
	if ((scheme != QStringLiteral("wss") && scheme != QStringLiteral("https"))
		|| result.url.host().isEmpty()
		|| result.token.isEmpty()) {
		return std::nullopt;
	}
	return result;
}

std::optional<RelayServer> RelayServer::From(
		const std::string &host,
		int port) {
	const auto value = QString::fromStdString(host);
	if (port <= 0 || port > 65535 || value.count(QChar('.')) != 3) {
		return std::nullopt;
	}
	auto address = QHostAddress();
	if (!address.setAddress(value)
		|| address.protocol() != QAbstractSocket::IPv4Protocol) {
		return std::nullopt;
	}
	return RelayServer{ address.toIPv4Address(), uint16_t(port) };
}

QByteArray RelayOpenFrame(uint16_t channel, RelayServer server) {
	auto result = Header(RelayOp::Open, channel);
	result.append(char(4)); // IPv4.
	for (const auto shift : { 24, 16, 8, 0 }) {
		result.append(char((server.ip >> shift) & 0xFF));
	}
	result.append(char(server.port >> 8));
	result.append(char(server.port & 0xFF));
	return result;
}

QByteArray RelayDataFrame(uint16_t channel, const QByteArray &datagram) {
	return Header(RelayOp::Data, channel) + datagram;
}

std::optional<RelayFrame> ParseRelayFrame(const QByteArray &frame) {
	if (frame.size() < kHeaderSize) {
		return std::nullopt;
	}
	const auto op = uint8_t(frame[0]);
	if (op < uint8_t(RelayOp::Open) || op > uint8_t(RelayOp::Close)) {
		return std::nullopt;
	}
	auto result = RelayFrame{
		.op = RelayOp(op),
		.channel = uint16_t((uint8_t(frame[1]) << 8) | uint8_t(frame[2])),
		.body = frame.mid(kHeaderSize),
	};
	const auto data = (result.op == RelayOp::Data);
	if (data
		&& (result.body.isEmpty() || result.body.size() > kRelayMaxDatagram)) {
		return std::nullopt;
	}
	return result;
}

bool IsReflectorHello(const QByteArray &datagram) {
	constexpr auto kTag = 16;
	constexpr auto kMark = 12;
	return (datagram.size() >= kTag + kMark)
		&& (datagram.mid(kTag, kMark) == QByteArray(kMark, char(0xFF)));
}

auto RelayChannels::get(Source source)
-> std::optional<std::pair<uint16_t, bool>> {
	const auto i = _channels.find(source);
	if (i != end(_channels)) {
		return std::pair(i->second, false);
	} else if (_last == std::numeric_limits<uint16_t>::max()) {
		return std::nullopt;
	}
	const auto channel = ++_last;
	_channels.emplace(source, channel);
	_sources.emplace(channel, source);
	return std::pair(channel, true);
}

std::optional<RelayChannels::Source> RelayChannels::source(
		uint16_t channel) const {
	const auto i = _sources.find(channel);
	return (i != end(_sources)) ? std::make_optional(i->second) : std::nullopt;
}

void RelayChannels::close(uint16_t channel) {
	const auto i = _sources.find(channel);
	if (i != end(_sources)) {
		_channels.erase(i->second);
		_sources.erase(i);
	}
}

void RelayChannels::reset() {
	_channels.clear();
	_sources.clear();
	_last = 0;
}

} // namespace Telenok::Calls
