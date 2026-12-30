/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/net/telenok_stream_host.h"

#include "base/invoke_queued.h"

#include <QtCore/QTimer>
#include <QtNetwork/QNetworkProxy>
#include <QtNetwork/QSslConfiguration>
#include <QtNetwork/QSslSocket>

namespace Telenok::Net {
namespace {

constexpr auto kConnectTimeoutMs = 15'000;
constexpr auto kReadChunk = 256 * 1024;

[[nodiscard]] QString FromEngine(const MTString &value) {
	return QString::fromUtf8(value.data, qsizetype(value.length));
}

[[nodiscard]] MTString ToEngine(const QByteArray &value) {
	return { value.constData(), size_t(value.size()) };
}

} // namespace

StreamHost::StreamHost() {
	_context.moveToThread(&_thread);
	_thread.setObjectName(u"Telenok streams"_q);
	_thread.start();
}

void StreamHost::attach(not_null<MTEngine*> engine) {
	_engine = engine;
	const auto host = MTStreamHost{
		.open = &StreamHost::Open,
		.write = &StreamHost::Write,
		.close = &StreamHost::Close,
		.resume = &StreamHost::Resume,
	};
	mthell_mt_engine_set_stream_host(_engine, &host);
}

StreamHost::~StreamHost() {
	finish();
}

void StreamHost::finish() {
	if (!_thread.isRunning()) {
		return;
	}
	if (_engine) {
		mthell_mt_engine_set_stream_host(_engine, nullptr);
	}
	InvokeQueued(&_context, [=] {
		for (const auto &[id, stream] : base::take(_streams)) {
			stream.socket->disconnect();
			delete stream.socket;
		}
		_thread.quit();
	});
	_thread.wait();
}

void StreamHost::Open(
		void *context,
		uint64_t id,
		const MTStreamTarget *target) {
	const auto that = static_cast<StreamHost*>(context);
	const auto host = FromEngine(target->host);
	const auto port = target->port;
	const auto tls = (target->tls != 0);
	const auto name = FromEngine(target->server_name);
	const auto alpn = FromEngine(target->alpn).toUtf8();
	const auto carrier = target->carrier;
	InvokeQueued(&that->_context, [=] {
		if (carrier != MTStreamCarrierNone || host.isEmpty() || !port) {
			that->closed(id, "host carrier unavailable");
		} else {
			that->open(id, host, port, tls, name, alpn);
		}
	});
}

void StreamHost::Write(void *context, uint64_t id, MTBytes bytes) {
	const auto that = static_cast<StreamHost*>(context);
	const auto data = QByteArray(
		reinterpret_cast<const char*>(bytes.data),
		qsizetype(bytes.length));
	InvokeQueued(&that->_context, [=] {
		const auto i = that->_streams.find(id);
		if (i != end(that->_streams)) {
			i->second.socket->write(data);
		}
	});
}

void StreamHost::Close(void *context, uint64_t id) {
	const auto that = static_cast<StreamHost*>(context);
	InvokeQueued(&that->_context, [=] {
		that->drop(id);
	});
}

void StreamHost::Resume(void *context, uint64_t id) {
	const auto that = static_cast<StreamHost*>(context);
	InvokeQueued(&that->_context, [=] {
		const auto i = that->_streams.find(id);
		if (i != end(that->_streams)) {
			i->second.paused = false;
			that->read(id);
		}
	});
}

void StreamHost::open(
		uint64_t id,
		const QString &host,
		uint16_t port,
		bool tls,
		const QString &serverName,
		const QByteArray &alpn) {
	if (tls && serverName.isEmpty()) {
		closed(id, "TLS server name missing");
		return;
	}
	const auto socket = new QSslSocket();
	_streams.emplace(id, Stream{ .socket = socket });
	// Never through a proxy: the router only works without one.
	socket->setProxy(QNetworkProxy::NoProxy);
	socket->setReadBufferSize(kReadChunk);

	const auto opened = [=] {
		const auto i = _streams.find(id);
		if (i == end(_streams) || i->second.opened) {
			return;
		}
		i->second.opened = true;
		socket->setSocketOption(QAbstractSocket::LowDelayOption, 1);
		if (tls) {
			const auto chosen
				= socket->sslConfiguration().nextNegotiatedProtocol();
			mthell_mt_stream_opened_alpn(_engine, id, ToEngine(chosen));
		} else {
			mthell_mt_stream_opened(_engine, id);
		}
		read(id);
	};
	QObject::connect(socket, &QIODevice::readyRead, &_context, [=] {
		read(id);
	});
	QObject::connect(socket, &QIODevice::bytesWritten, &_context, [=](
			qint64 count) {
		if (_streams.contains(id)) {
			mthell_mt_stream_sent(_engine, id, size_t(count));
		}
	});
	QObject::connect(socket, &QAbstractSocket::errorOccurred, &_context, [=](
			QAbstractSocket::SocketError error) {
		if (error == QAbstractSocket::RemoteHostClosedError) {
			// What came before the end goes first.
			if (const auto i = _streams.find(id); i != end(_streams)) {
				i->second.paused = false;
				read(id);
			}
			closed(id, QByteArray());
		} else {
			fail(id, socket->errorString());
		}
	});
	QTimer::singleShot(kConnectTimeoutMs, socket, [=] {
		const auto i = _streams.find(id);
		if (i != end(_streams) && !i->second.opened) {
			fail(id, u"timeout"_q);
		}
	});
	if (tls) {
		auto config = QSslConfiguration::defaultConfiguration();
		auto protocols = QList<QByteArray>();
		for (const auto &protocol : alpn.split(',')) {
			if (!protocol.isEmpty()) {
				protocols.push_back(protocol);
			}
		}
		config.setAllowedNextProtocols(protocols);
		config.setPeerVerifyMode(QSslSocket::VerifyPeer);
		socket->setSslConfiguration(config);
		QObject::connect(socket, &QSslSocket::encrypted, &_context, opened);
		// The address to connect to, the name in the hello and to verify.
		socket->connectToHostEncrypted(host, port, serverName);
	} else {
		QObject::connect(
			socket,
			&QAbstractSocket::connected,
			&_context,
			opened);
		socket->connectToHost(host, port);
	}
}

void StreamHost::read(uint64_t id) {
	while (true) {
		const auto i = _streams.find(id);
		if (i == end(_streams) || !i->second.opened || i->second.paused) {
			return;
		}
		const auto data = i->second.socket->read(kReadChunk);
		if (data.isEmpty()) {
			return;
		}
		// A resume the engine asks for meanwhile is queued to this thread.
		i->second.paused = !mthell_mt_stream_received(_engine, id, {
			reinterpret_cast<const uint8_t*>(data.constData()),
			size_t(data.size()),
		});
	}
}

void StreamHost::fail(uint64_t id, const QString &error) {
	closed(id, error.isEmpty() ? QByteArray("error") : error.toUtf8());
}

void StreamHost::closed(uint64_t id, const QByteArray &error) {
	drop(id);
	mthell_mt_stream_closed(_engine, id, ToEngine(error));
}

void StreamHost::drop(uint64_t id) {
	const auto i = _streams.find(id);
	if (i == end(_streams)) {
		return;
	}
	const auto socket = i->second.socket;
	_streams.erase(i);
	socket->disconnect();
	socket->abort();
	socket->deleteLater();
}

} // namespace Telenok::Net
