/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

// SKELETON (track 1, not built yet: not in Telegram/CMakeLists.txt).
//
// mthell as a local MTProxy inside the app. tdesktop's own MTProto core is
// not touched: when the user has no proxy of their own, every session
// connects to 127.0.0.1:<port> as to an ordinary MTProxy (padded
// intermediate, obfuscated2 with a per-launch random secret), and mthell's
// route planner carries the bytes to the DC: direct v6/v4, the public
// MTProxies of the signed connectivity config, Telenok's TLS gateway.
//
// mthell is Telenok's own code (garvis crates/telegram, not GPL) linked as a
// static library through a C ABI; no tdesktop code goes into it.
//
// The C side (to add to mthell-engine-ffi, beside mtproto_engine.h ABI 5):
//   MTLocalRouter *mt_router_start(const MTRouterSetup *setup,
//                                  void *context, MTLogCallback on_log);
//   uint16_t mt_router_port(const MTLocalRouter *router);
//   MTBytes mt_router_secret(const MTLocalRouter *router);   // 16 bytes
//   void mt_router_set_dc_options(MTLocalRouter *router,
//                                 const MTAddress *addresses, size_t count);
//   void mt_router_set_connectivity_config(MTLocalRouter *router, MTBytes config);
//   void mt_router_set_network_available(MTLocalRouter *router, uint8_t available);
//   void mt_router_stop(MTLocalRouter *router);
// The obfuscated2 header the router strips carries the dc id (negative for
// media, +10000 for test), so the planner knows where each line goes.
//
// Where it plugs in:
// - mtproto/session.cpp, Session::refreshOptions(): with no proxy of the
//   user's (settings.isEnabled() == false) and the router running, the
//   options get ProxyData{ Type::Mtproto, "127.0.0.1", port, secret }.
// - mtproto/session_private.cpp (initConnection, ~line 720): no f_proxy /
//   inputClientProxy for the local router (127.0.0.1 means nothing to the
//   server and must not turn on the proxy sponsor channel).
// - mtproto/mtp_instance.cpp: dcOptions changes -> setDcOptions().
// - core/application.cpp: start with the app, stop on quit; the proxy
//   settings UI does not show the local router as a user proxy.
// - A user proxy (OD-282) is used alone: the router is not in the path.

namespace Telenok::Net {

struct LocalRouterEndpoint {
	QString host; // "127.0.0.1"
	uint16 port = 0;
	QByteArray secret; // 16 bytes, MTProxy "dd" style
};

class LocalRouter final {
public:
	// Starts mthell's router on a free loopback port; nullptr when the
	// library failed to start (tdesktop then connects as usual).
	[[nodiscard]] static std::unique_ptr<LocalRouter> Start();
	~LocalRouter();

	[[nodiscard]] LocalRouterEndpoint endpoint() const;
	void setDcOptions(/* const MTP::DcOptions &options */);
	void setNetworkAvailable(bool available);

private:
	LocalRouter() = default;

	void *_router = nullptr; // MTLocalRouter*

};

} // namespace Telenok::Net
