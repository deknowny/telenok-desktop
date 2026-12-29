/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>
#include <QtCore/QUrl>

#include <compare>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

// What a one-to-one call does with Telenok's relay and the relay's wire
// format, as Android's CallRelayDecision
// and CallRelayEndpoint. Pure rules, no network.
namespace Telenok::Calls {

enum class RelayMode {
	Auto, // Through the relay, directly when it is not available.
	Always, // Only through the relay, otherwise the call does not start.
	Never,
};
[[nodiscard]] QByteArray RelayModeKey(RelayMode mode);
[[nodiscard]] RelayMode RelayModeFromKey(const QByteArray &key);

enum class RelayOutcome {
	Direct,
	Relay, // Local stand-ins of the servers only, P2P off.
	RelayLater, // The token is late: stand-ins next to the direct way.
	Blocked,
};
[[nodiscard]] RelayOutcome ChooseRelayOutcome(
	RelayMode mode,
	bool relayReady);

// How long an answered call waits for the relay's token before it starts
// without one, as on iOS since 1.5. nullopt: it does not start without it.
[[nodiscard]] std::optional<int64_t> StartWithoutGrantAfter(RelayMode mode);

// `POST /v1/calls/relay`: the address of the call's WebSocket, its token.
struct RelayGrant {
	QUrl url;
	QString token;
	int64_t expiresAt = 0; // Unix ms, 0 when unknown.

	[[nodiscard]] bool opens(int64_t nowMs) const;
	[[nodiscard]] static std::optional<RelayGrant> Parse(
		const QByteArray &json);
};

// A Telegram call server, IPv4 and UDP: what the relay can carry.
struct RelayServer {
	uint32_t ip = 0;
	uint16_t port = 0;

	[[nodiscard]] static std::optional<RelayServer> From(
		const std::string &host,
		int port);

	friend inline auto operator<=>(RelayServer, RelayServer) = default;
};

enum class RelayOp : uint8_t {
	Open = 1,
	Opened = 2,
	Data = 3,
	Close = 4,
};
inline constexpr auto kRelayMaxDatagram = 2048;

struct RelayFrame {
	RelayOp op = RelayOp::Data;
	uint16_t channel = 0;
	QByteArray body;
};
[[nodiscard]] QByteArray RelayOpenFrame(uint16_t channel, RelayServer server);
[[nodiscard]] QByteArray RelayDataFrame(
	uint16_t channel,
	const QByteArray &datagram);
[[nodiscard]] std::optional<RelayFrame> ParseRelayFrame(
	const QByteArray &frame);

// The engine's hello to a Telegram reflector (tgcalls' ReflectorPort): by it
// the reflector learns the address to send to. Every 10 s on a ready port.
[[nodiscard]] bool IsReflectorHello(const QByteArray &datagram);

// One channel for each engine's socket and the server it talks to. A number
// is not used twice in one WebSocket.
class RelayChannels final {
public:
	struct Source {
		int index = 0; // Of the server.
		uint32_t ip = 0;
		uint16_t port = 0;

		friend inline auto operator<=>(Source, Source) = default;
	};

	// The channel, and whether it is a new one; nullopt: no numbers left.
	[[nodiscard]] std::optional<std::pair<uint16_t, bool>> get(Source source);
	[[nodiscard]] std::optional<Source> source(uint16_t channel) const;
	void close(uint16_t channel);
	void reset();

private:
	std::map<Source, uint16_t> _channels;
	std::map<uint16_t, Source> _sources;
	uint16_t _last = 0;

};

} // namespace Telenok::Calls
