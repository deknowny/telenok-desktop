/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "mtproto/mtproto_proxy_data.h"

namespace MTP {
class DcOptions;
} // namespace MTP

// mthell as a local MTProxy inside the app (garvis docs/telenok/
// local-mtproxy.md, as Android's TelenokRouter). tdesktop's own MTProto core
// is not touched: without a proxy of the user's every session connects to
// 127.0.0.1:<port> as to an ordinary MTProxy, and mthell picks the route to
// the DC: direct, the public MTProxies of the signed connectivity config,
// Telenok's TLS gateway.
//
// - The user's proxy, their own or the system's, is used alone (OD-282).
// - The router is never written to the proxy settings, the proxy list and
//   the server do not see it.
// - When the library is not in the build or the router does not start, the
//   app connects as usual.
// - When it runs and Telegram does not answer, mthell is started anew, with
//   longer and longer pauses, and never during a call.
//
// All calls are from the main thread.
namespace Telenok::Net {

// Starts or stops the router for the current proxy settings. `changed` is
// called (later, on main) when the sessions have to reconnect.
void RefreshLocalRouter(Fn<void()> changed);

// What only the app knows of the connection.
struct ConnectionSigns {
	bool answered = false; // Telegram, to any of the accounts.
	bool busy = false; // A call goes on.
};
// Until FinishLocalRouter. `changed` as above.
void WatchLocalRouter(Fn<ConnectionSigns()> signs, Fn<void()> changed);

void FinishLocalRouter();

// Whether this build has the router at all.
[[nodiscard]] bool HasLocalRouter();

// What a session uses when the user has no proxy: the router's address, or
// no proxy at all while it does not run.
[[nodiscard]] MTP::ProxyData LocalRouterProxy();

// Any thread. The server must not be told about a proxy on this computer.
[[nodiscard]] bool IsLocalRouter(const MTP::ProxyData &proxy);

// The addresses Telegram gave.
void SetLocalRouterDcOptions(const MTP::DcOptions &options);

} // namespace Telenok::Net
