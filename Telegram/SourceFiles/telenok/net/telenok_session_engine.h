/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

// SKELETON (track 2, not built yet: not in Telegram/CMakeLists.txt).
//
// Full replacement of tdesktop's MTProto transport by mthell, as on iOS
// (OD-280: mthell is the main engine; OD-291: tdesktop's own MTProto stays
// as the spare, with a switch and an automatic fallback).
//
// The seam. MTP::details::Session (mtproto/session.cpp) owns one
// SessionPrivate per DC session, created in Session::start() (~line 230)
// on its own QThread. Everything above Session (MTP::Instance, Sender,
// requests, updates, auth keys in DcOptions/Dcenter) stays as is.
// SessionPrivate is what mthell's engine does (msg_id/seqno, salts, acks,
// resends, ping, containers, auth key creation and binding, transports,
// proxies), and its public surface is small. So:
//   1. SessionPrivate implements SessionEngine below (no behaviour change);
//   2. MthellSessionPrivate implements it over mtproto_engine.h ABI 5
//      (garvis crates/telegram/mthell-engine-ffi, staticlib, symbols
//      prefixed mthell_mt_*), reading the same SessionData queues:
//      - toSend -> mt_session_send (body = the serialized TL request,
//        invoke_after, flags: quick ack, flood wait, without updates);
//      - Completed/Failed -> SessionData received queue (the response
//        bytes, by request id); Update -> the same path as server updates;
//      - AuthKeyCreated/AuthKeyInvalid/TemporaryKey* -> Dcenter keys
//        (MTP::AuthKey), SaltsUpdated, TimeDifferenceUpdated -> unixtime;
//      - ConnectionState -> getState()/transport();
//      - ProxyData (Socks5/Http/Mtproto/Web) -> MTProxy;
//   3. Session::start() picks the engine once per launch: Telenok setting
//      "Network engine: mthell / built-in" (Advanced, plus a hidden debug
//      switch). Fallback as on iOS: two silent launches in a row, or 20 s
//      with network and no answer -> record the fallback, restart the
//      sessions on SessionPrivate.
//
// mthell is Telenok's own code (not GPL) linked as a library; no tdesktop
// code is copied into it. Build: cargo staticlib per target in the same
// toolchain as the app (centos_env image for Linux, MSVC runner with
// +crt-static for Windows).

namespace MTP::details {

class SessionEngine {
public:
	virtual ~SessionEngine() = default;

	virtual void dcOptionsChanged() = 0;
	virtual void cdnConfigChanged() = 0;

	[[nodiscard]] virtual int32 getState() const = 0;
	[[nodiscard]] virtual QString transport() const = 0;

	virtual void updateAuthKey() = 0;
	virtual void restartNow(uint64 reInitGeneration) = 0;
	virtual void sendPingForce() = 0;
	virtual void tryToSend() = 0;

};

enum class SessionEngineKind {
	Mthell,
	BuiltIn,
};

} // namespace MTP::details
