/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QThread>

#include <mthell_engine.h>

class QSslSocket;

namespace Telenok::Net {

// The plain TCP and TLS streams mthell's engine asks the app for (the TLS
// gateway, the refresh of the connectivity config), over Qt's sockets in
// one thread, as Android's TelenokStreams. The engine names an address and
// the certificate's name; it speaks HTTP and WebSocket itself.
class StreamHost final {
public:
	StreamHost();
	~StreamHost(); // After the engine is destroyed.

	// The engine's context (mt_engine_create) has to be this object.
	void attach(not_null<MTEngine*> engine);

	// No stream calls the engine after this one: before destroying it.
	void finish();

private:
	struct Stream {
		QSslSocket *socket = nullptr;
		bool paused = false;
		bool opened = false;
	};

	static void Open(void *context, uint64_t id, const MTStreamTarget *target);
	static void Write(void *context, uint64_t id, MTBytes bytes);
	static void Close(void *context, uint64_t id);
	static void Resume(void *context, uint64_t id);

	void open(
		uint64_t id,
		const QString &host,
		uint16_t port,
		bool tls,
		const QString &serverName,
		const QByteArray &alpn);
	void read(uint64_t id);
	void fail(uint64_t id, const QString &error);
	void closed(uint64_t id, const QByteArray &error);
	void drop(uint64_t id);

	MTEngine *_engine = nullptr;
	QThread _thread;
	QObject _context; // Lives in the thread.
	base::flat_map<uint64_t, Stream> _streams; // Only in the thread.

};

} // namespace Telenok::Net
