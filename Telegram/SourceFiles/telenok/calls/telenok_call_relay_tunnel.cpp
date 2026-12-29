/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/calls/telenok_call_relay_tunnel.h"

#include "base/invoke_queued.h"
#include "core/websocket_client.h"

#include <QtCore/QDateTime>
#include <QtCore/QTimer>
#include <QtNetwork/QNetworkInterface>
#include <QtNetwork/QNetworkProxy>
#include <QtNetwork/QUdpSocket>

namespace Telenok::Calls {
namespace {

// A stalled connection must not become seconds of delay: what does not fit
// is dropped.
constexpr auto kMaxQueuedFrames = 128;
constexpr auto kMaxQueuedBytes = qint64(64 * 1024);
constexpr auto kMaxReconnects = 3;
constexpr auto kReconnectDelayMs = 500;
constexpr auto kConnectTimeoutMs = 10'000;
constexpr auto kStableConnectionMs = crl::time(30'000);
constexpr auto kUnauthorized = 401;

// The engine's sockets are bound to the addresses of the network interfaces.
// Windows does not send from such a socket to 127.0.0.1, so there the local
// ports are opened on an address of the computer's own.
[[nodiscard]] QHostAddress LocalAddress() {
#ifdef Q_OS_WIN
	for (const auto &network : QNetworkInterface::allInterfaces()) {
		const auto flags = network.flags();
		if (!(flags & QNetworkInterface::IsRunning)
			|| (flags & QNetworkInterface::IsLoopBack)) {
			continue;
		}
		for (const auto &entry : network.addressEntries()) {
			const auto ip = entry.ip();
			if (ip.protocol() == QAbstractSocket::IPv4Protocol
				&& !ip.isLinkLocal()) {
				return ip;
			}
		}
	}
#endif // Q_OS_WIN
	return QHostAddress(QHostAddress::LocalHost);
}

} // namespace

class RelayTunnel::Worker final : public QObject {
public:
	explicit Worker(Fn<void()> requestGrant);
	~Worker();

	[[nodiscard]] std::map<RelayServer, Local> bind(
		const std::vector<RelayServer> &servers);
	void connectToRelay();
	void applyGrant(std::optional<RelayGrant> grant);

private:
	struct Port {
		std::unique_ptr<QUdpSocket> socket;
		RelayServer server;
	};

	void readPort(int index);
	void send(const QByteArray &frame, bool droppable);
	void receive(const QByteArray &frame);
	void failed();
	void dropSocket();

	RelayGrant _grant;
	const Fn<void()> _requestGrant;
	std::vector<Port> _ports;
	RelayChannels _channels;

	// The last hello of each engine's socket. After a reconnect the relay
	// talks to the reflector from a new address, and until the next hello,
	// up to 10 s, nothing would come back: it is said again at once.
	std::map<RelayChannels::Source, QByteArray> _hellos;

	std::unique_ptr<Core::WebSocketClient> _socket;
	QTimer _connectTimeout;
	std::vector<QByteArray> _pending;
	crl::time _openedAt = 0;
	int _reconnects = 0;
	int64 _sent = 0;
	int64 _received = 0;
	int64 _dropped = 0;

};

RelayTunnel::Worker::Worker(Fn<void()> requestGrant)
: _requestGrant(std::move(requestGrant))
, _connectTimeout(this) {
	_connectTimeout.setSingleShot(true);
	QObject::connect(&_connectTimeout, &QTimer::timeout, this, [=] {
		failed();
	});
}

RelayTunnel::Worker::~Worker() {
	_ports.clear();
	if (_socket) {
		_socket->onClosed = nullptr;
		_socket->close();
	}
	LOG(("Telenok Call: relay closed, datagrams sent %1, received %2, "
		"dropped %3.").arg(_sent).arg(_received).arg(_dropped));
}

auto RelayTunnel::Worker::bind(const std::vector<RelayServer> &servers)
-> std::map<RelayServer, Local> {
	auto result = std::map<RelayServer, Local>();
	const auto address = LocalAddress();
	for (const auto &server : servers) {
		auto socket = std::make_unique<QUdpSocket>();
		socket->setProxy(QNetworkProxy::NoProxy);
		if (!socket->bind(address, 0)) {
			LOG(("Telenok Call: a local port did not open, %1."
				).arg(socket->errorString()));
			_ports.clear();
			return {};
		}
		result.emplace(server, Local{
			.host = address.toString().toStdString(),
			.port = socket->localPort(),
		});
		const auto index = int(_ports.size());
		QObject::connect(socket.get(), &QUdpSocket::readyRead, this, [=] {
			readPort(index);
		});
		_ports.push_back({ std::move(socket), server });
	}
	return result;
}

void RelayTunnel::Worker::readPort(int index) {
	const auto &port = _ports[index];
	const auto raw = port.socket.get();
	while (raw->hasPendingDatagrams()) {
		auto datagram = QByteArray(
			int(std::max(raw->pendingDatagramSize(), qint64(1))),
			Qt::Uninitialized);
		auto sender = QHostAddress();
		auto senderPort = quint16();
		const auto size = raw->readDatagram(
			datagram.data(),
			datagram.size(),
			&sender,
			&senderPort);
		if (size <= 0 || size > kRelayMaxDatagram) {
			continue;
		}
		datagram.truncate(size);
		const auto source = RelayChannels::Source{
			.index = index,
			.ip = sender.toIPv4Address(),
			.port = senderPort,
		};
		const auto channel = _channels.get(source);
		if (!channel) {
			continue;
		} else if (channel->second) {
#ifdef Q_OS_WIN
			// The port is not on the loopback: only this computer's sockets.
			if (!QNetworkInterface::allAddresses().contains(sender)) {
				_channels.close(channel->first);
				continue;
			}
#endif // Q_OS_WIN
			send(RelayOpenFrame(channel->first, port.server), false);
			const auto hello = _hellos.find(source);
			if (hello != end(_hellos) && !IsReflectorHello(datagram)) {
				send(RelayDataFrame(channel->first, hello->second), false);
			}
		}
		if (IsReflectorHello(datagram)) {
			_hellos[source] = datagram;
		}
		++_sent;
		send(RelayDataFrame(channel->first, datagram), true);
	}
}

void RelayTunnel::Worker::send(const QByteArray &frame, bool droppable) {
	if (!_openedAt) {
		if (droppable && _pending.size() >= kMaxQueuedFrames) {
			++_dropped;
		} else {
			_pending.push_back(frame);
		}
	} else if (droppable && _socket->bytesToWrite() > kMaxQueuedBytes) {
		++_dropped;
	} else {
		_socket->sendBinary(frame);
	}
}

void RelayTunnel::Worker::receive(const QByteArray &bytes) {
	const auto frame = ParseRelayFrame(bytes);
	if (!frame) {
		return;
	} else if (frame->op == RelayOp::Close) {
		_channels.close(frame->channel);
	} else if (frame->op == RelayOp::Data) {
		if (const auto source = _channels.source(frame->channel)) {
			++_received;
			_ports[source->index].socket->writeDatagram(
				frame->body,
				QHostAddress(source->ip),
				source->port);
		}
	}
}

void RelayTunnel::Worker::connectToRelay() {
	_socket = std::make_unique<Core::WebSocketClient>();
	_socket->setAuthorization("Bearer " + _grant.token.toLatin1());
	_socket->onConnected = [=] {
		LOG(("Telenok Call: relay connected."));
		_connectTimeout.stop();
		_openedAt = crl::now();
		for (const auto &frame : base::take(_pending)) {
			_socket->sendBinary(frame);
		}
	};
	_socket->onBinary = [=](QByteArray frame) {
		receive(frame);
	};
	_socket->onClosed = [=] {
		failed();
	};
	_connectTimeout.start(kConnectTimeoutMs);
	const auto path = _grant.url.path(QUrl::FullyEncoded);
	const auto query = _grant.url.query(QUrl::FullyEncoded);
	_socket->connectTo(
		_grant.url.host(QUrl::FullyEncoded),
		_grant.url.port(443),
		(path.isEmpty() ? u"/"_q : path)
			+ (query.isEmpty() ? QString() : ('?' + query)),
		QString());
}

void RelayTunnel::Worker::dropSocket() {
	_connectTimeout.stop();
	if (const auto socket = _socket.release()) {
		// It may be calling us right now.
		socket->onClosed = nullptr;
		socket->close();
		socket->deleteLater();
	}
}

void RelayTunnel::Worker::failed() {
	const auto status = _socket ? _socket->httpStatus() : 0;
	if (_openedAt && crl::now() - _openedAt >= kStableConnectionMs) {
		_reconnects = 0;
	}
	dropSocket();
	_openedAt = 0;
	_pending.clear();
	_channels.reset();
	if (++_reconnects > kMaxReconnects) {
		LOG(("Telenok Call: relay lost, HTTP %1.").arg(status));
		return;
	}
	LOG(("Telenok Call: relay reconnect %1, HTTP %2."
		).arg(_reconnects
		).arg(status));
	const auto now = QDateTime::currentMSecsSinceEpoch();
	const auto renew = (status == kUnauthorized) || !_grant.opens(now);
	QTimer::singleShot(kReconnectDelayMs * _reconnects, this, [=] {
		if (renew) {
			_requestGrant();
		} else {
			connectToRelay();
		}
	});
}

void RelayTunnel::Worker::applyGrant(std::optional<RelayGrant> grant) {
	if (grant) {
		_grant = std::move(*grant);
		connectToRelay();
	} else {
		LOG(("Telenok Call: no token for the relay."));
	}
}

RelayTunnel::RelayTunnel(
	const std::vector<RelayServer> &servers,
	std::optional<RelayGrant> grant,
	Fn<void(GrantCallback)> requestGrant)
: _requestGrant(std::move(requestGrant)) {
	_thread.setObjectName(u"Telenok relay"_q);
	const auto weak = base::make_weak(this);
	const auto renew = [=] {
		crl::on_main(weak, [=] {
			_requestGrant(crl::guard(weak, [=](
					std::optional<RelayGrant> grant) {
				InvokeQueued(_worker, [=, worker = _worker] {
					worker->applyGrant(grant);
				});
			}));
		});
	};
	_worker = new Worker(renew);
	_worker->moveToThread(&_thread);
	QObject::connect(
		&_thread,
		&QThread::finished,
		_worker,
		&QObject::deleteLater);
	_thread.start();
	QMetaObject::invokeMethod(_worker, [&] {
		_locals = _worker->bind(servers);
		if (grant && !_locals.empty()) {
			_worker->applyGrant(std::move(grant));
		}
	}, Qt::BlockingQueuedConnection);
}

void RelayTunnel::connect(std::optional<RelayGrant> grant) {
	InvokeQueued(_worker, [=, worker = _worker] {
		worker->applyGrant(grant);
	});
}

RelayTunnel::~RelayTunnel() {
	_thread.quit();
	_thread.wait();
}

} // namespace Telenok::Calls
