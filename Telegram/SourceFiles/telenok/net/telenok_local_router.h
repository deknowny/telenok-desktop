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

// mthell as a local MTProxy inside the app
// (as Android's TelenokRouter). tdesktop's own MTProto core
// is not touched: without a proxy of the user's every session connects to
// 127.0.0.1:<port> as to an ordinary MTProxy, and mthell picks the route to
// the DC: direct, the public MTProxies of the signed connectivity config,
// Telenok's TLS gateway.
//
// - The user's proxy, their own or the system's, is used alone.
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

// Servers other than Telegram's own (public MTProxies, the gateway) are not
// dialled until the person agrees. The answer is kept for the computer, for
// every account. Without the router in the build there is nothing to ask.
[[nodiscard]] bool OtherRoutesAllowed();
[[nodiscard]] rpl::producer<bool> OtherRoutesAllowedValue();
void SetOtherRoutesAllowed(bool allowed);

// Has the sessions connect anew, for a person who does not want to wait.
void ReconnectLocalRouter();

// Telegram's own addresses refuse or are silent, nobody agreed to the others
// yet and the user has no proxy: there is something to ask.
[[nodiscard]] bool OtherRoutesNeeded();
[[nodiscard]] rpl::producer<bool> OtherRoutesNeededValue();

// The data center somebody signs in to, 0 when the owner is done. It may be
// closed while the accounts that are there work in their own.
void SetSignInDc(not_null<const void*> owner, int dcId);

// The addresses Telegram gave.
void SetLocalRouterDcOptions(const MTP::DcOptions &options);

} // namespace Telenok::Net
