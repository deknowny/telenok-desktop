/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/

// A real call between two clients in one process: the application's
// RelayTunnel and its tgcalls, a tone instead of the microphone. The servers
// are .github/scripts/telenok-call-stand.py's, which also starts this program
// and judges its output. The call's window and Telegram are not a part of it.
//
// With --side it is one client only: "S <hex>" lines on stdin and stdout are
// the signaling, "Q" ends the call (.github/scripts/telenok-call-table.py).

#include "telenok/calls/telenok_call_relay_tunnel.h"

#include <tgcalls/FakeAudioDeviceModule.h>
#include <tgcalls/Instance.h>

#include <modules/audio_device/include/audio_device.h>

#include <QtCore/QCommandLineParser>
#include <QtCore/QCoreApplication>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QTimer>
#include <QtNetwork/QSslCertificate>
#include <QtNetwork/QSslConfiguration>
#include <QtNetwork/QSslSocket>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <mutex>
#include <random>
#include <thread>

namespace tgcalls {
class InstanceV2Impl;
class InstanceV2ReferenceImpl;
} // namespace tgcalls

void CallStandLog(const QString &line) {
	std::fprintf(stderr, "%s\n", line.toUtf8().constData());
}

namespace {

using namespace Telenok::Calls;
using Clock = std::chrono::steady_clock;

constexpr auto kRate = 48000;
constexpr auto kFrame = kRate / 100;
constexpr auto kPi = 3.14159265358979323846;
// Telegram's servers take a while to pass a signaling packet.
constexpr auto kSignalingDelayMs = 100;

const auto RegisteredV2 = tgcalls::Register<tgcalls::InstanceV2Impl>();
const auto RegisteredV2Reference
	= tgcalls::Register<tgcalls::InstanceV2ReferenceImpl>();

// 300 ms of a tone, 200 ms of silence: a steady tone may be taken for noise.
class Tone final : public tgcalls::FakeAudioDeviceModule::Recorder {
public:
	explicit Tone(int frequency) : _frequency(frequency) {
	}

	tgcalls::AudioFrame Record() override {
		const auto loud = (_index % 50) < 30;
		for (auto i = 0; i != kFrame; ++i) {
			const auto time = double(_index * kFrame + i) / kRate;
			_samples[i] = loud
				? int16_t(10000 * std::sin(2 * kPi * _frequency * time))
				: int16_t(0);
		}
		++_index;
		auto result = tgcalls::AudioFrame();
		result.audio_samples = _samples.data();
		result.num_samples = kFrame;
		result.bytes_per_sample = sizeof(int16_t);
		result.num_channels = 1;
		result.samples_per_sec = kRate;
		return result;
	}

private:
	const int _frequency = 0;
	int64_t _index = 0;
	std::array<int16_t, kFrame> _samples = {};

};

// Counts the 10 ms frames where the other side's tone is heard, by seconds.
class Ear final : public tgcalls::FakeAudioDeviceModule::Renderer {
public:
	Ear(int frequency, Clock::time_point start)
	: _frequency(frequency)
	, _start(start) {
	}

	bool Render(const tgcalls::AudioFrame &frame) override {
		const auto count = int(frame.num_samples);
		const auto channels = std::max(int(frame.num_channels), 1);
		auto sine = 0.;
		auto cosine = 0.;
		auto energy = 0.;
		for (auto i = 0; i != count; ++i) {
			const auto value = double(frame.audio_samples[i * channels]);
			const auto angle = 2 * kPi * _frequency * i / kRate;
			sine += value * std::sin(angle);
			cosine += value * std::cos(angle);
			energy += value * value;
		}
		if (!count) {
			return true;
		}
		const auto loudness = std::sqrt(energy / count);
		const auto tone = 2. * (sine * sine + cosine * cosine) / count;
		const auto heard = (loudness > 300. && tone > energy / 2.);
		{
			const auto now = int(std::chrono::duration_cast<
				std::chrono::milliseconds>(Clock::now() - _start).count());
			const auto lock = std::lock_guard(_mutex);
			if (_frames.empty()) {
				_framesFromMs = now;
			}
			_framesTillMs = now;
			_frames.push_back(heard ? '1' : '0');
		}
		if (heard) {
			const auto second = size_t(std::chrono::duration_cast<
				std::chrono::seconds>(Clock::now() - _start).count());
			const auto lock = std::lock_guard(_mutex);
			if (_firstMs < 0) {
				_firstMs = int(std::chrono::duration_cast<
					std::chrono::milliseconds>(Clock::now() - _start).count());
			}
			if (_heard.size() <= second) {
				_heard.resize(second + 1);
			}
			_heard[second] += 10;
		}
		return true;
	}

	[[nodiscard]] QJsonArray heard() const {
		auto result = QJsonArray();
		const auto lock = std::lock_guard(_mutex);
		for (const auto ms : _heard) {
			result.push_back(ms);
		}
		return result;
	}

	// Each 10 ms frame since the first one: '1' where the tone is heard.
	[[nodiscard]] QJsonObject frames() const {
		const auto lock = std::lock_guard(_mutex);
		return {
			{ "from_ms", _framesFromMs },
			{ "till_ms", _framesTillMs },
			{ "heard", QString::fromStdString(_frames) },
		};
	}

	[[nodiscard]] int firstMs() const {
		const auto lock = std::lock_guard(_mutex);
		return _firstMs;
	}

private:
	const int _frequency = 0;
	const Clock::time_point _start;
	mutable std::mutex _mutex;
	int _firstMs = -1;
	std::vector<int> _heard;
	int _framesFromMs = 0;
	int _framesTillMs = 0;
	std::string _frames;

};

// Runs the fake device's tasks, each returns the seconds until its next run.
class Threads final {
public:
	void run(tgcalls::FakeAudioDeviceModule::Task task) {
		const auto lock = std::lock_guard(_mutex);
		_list.emplace_back([task = std::move(task)] {
			auto next = Clock::now();
			while (true) {
				const auto wait = task();
				if (wait < 0.) {
					return;
				}
				next += std::chrono::duration_cast<Clock::duration>(
					std::chrono::duration<double>(wait));
				std::this_thread::sleep_until(next);
			}
		});
	}

	void join() {
		for (auto &thread : _list) {
			thread.join();
		}
	}

private:
	std::mutex _mutex;
	std::vector<std::thread> _list;

};

struct Peer {
	std::unique_ptr<RelayTunnel> tunnel;
	std::shared_ptr<Ear> ear;
	webrtc::scoped_refptr<webrtc::AudioDeviceModule> device;
	std::mutex deviceMutex;
	std::unique_ptr<tgcalls::Instance> instance;
	std::atomic<int> connectedMs = -1;
	std::atomic<bool> connectedNow = false;
};

struct Address {
	std::string host;
	uint16_t port = 0;
};

[[nodiscard]] std::optional<Address> ParseAddress(const QString &value) {
	const auto parts = value.split(':');
	const auto port = parts.value(1).toUShort();
	return (parts.size() == 2 && port)
		? Address{ parts[0].toStdString(), port }
		: std::optional<Address>();
}

} // namespace

int main(int argc, char *argv[]) {
	auto app = QCoreApplication(argc, argv);

	auto parser = QCommandLineParser();
	const auto option = [&](const char *name, const char *value) {
		parser.addOption({ QString(name), QString(), QString(value) });
	};
	option("relay", "wss url, without it the servers are used directly");
	option("token", "the relay's token");
	option("late", "ms until the token comes, the servers are used meanwhile");
	option("keys", "ms from the answer until the call may start, as in the app");
	option("ca", "PEM file with the relay's certificate authority");
	option("reflector", "ip:port");
	option("peer-tag", "32 hex digits");
	option("turn", "ip:port");
	option("turn-user", "name");
	option("turn-password", "password");
	option("protocol", "tgcalls version");
	option("seconds", "duration");
	option("side", "caller or callee: only this client, see above");
	option("key", "with --side, the call's key: 512 hex digits");
	option("p2p", "1: the clients may connect directly");
	parser.process(app);

	if (parser.isSet("ca")) {
		const auto list = QSslCertificate::fromPath(parser.value("ca"));
		if (list.isEmpty()) {
			std::fprintf(stderr, "no certificate in --ca\n");
			return 2;
		}
		auto configuration = QSslConfiguration::defaultConfiguration();
		configuration.addCaCertificates(list);
		QSslConfiguration::setDefaultConfiguration(configuration);

		// The tunnel does not say why TLS failed.
		const auto relay = QUrl(parser.value("relay"));
		auto probe = QSslSocket();
		probe.connectToHostEncrypted(relay.host(), relay.port(443));
		CallStandLog(probe.waitForEncrypted(5000)
			? QString("TLS to the relay is fine.")
			: QString("TLS to the relay: %1.").arg(probe.errorString()));
	}

	auto servers = std::vector<tgcalls::RtcServer>();
	if (const auto address = ParseAddress(parser.value("reflector"))) {
		auto server = tgcalls::RtcServer();
		server.id = 1;
		server.host = address->host;
		server.port = address->port;
		server.login = "reflector";
		server.password = parser.value("peer-tag").toStdString();
		server.isTurn = true;
		servers.push_back(server);
	}
	if (const auto address = ParseAddress(parser.value("turn"))) {
		auto server = tgcalls::RtcServer();
		server.host = address->host;
		server.port = address->port;
		server.login = parser.value("turn-user").toStdString();
		server.password = parser.value("turn-password").toStdString();
		server.isTurn = true;
		servers.push_back(server);
	}
	const auto seconds = parser.value("seconds").toInt();
	if (servers.empty() || seconds <= 0) {
		std::fprintf(stderr, "a server and --seconds are needed\n");
		return 2;
	}
	const auto version = parser.value("protocol").toStdString();

	auto random = std::random_device();
	auto key = std::make_shared<
		std::array<uint8_t, tgcalls::EncryptionKey::kSize>>();
	for (auto &byte : *key) {
		byte = uint8_t(random());
	}
	const auto side = parser.value("side");
	const auto single = !side.isEmpty();
	const auto mine = (side == "callee") ? 1 : 0;
	if (single) {
		const auto given = QByteArray::fromHex(parser.value("key").toLatin1());
		if ((side != "caller" && side != "callee")
			|| size_t(given.size()) != key->size()) {
			std::fprintf(stderr, "wrong --side or --key\n");
			return 2;
		}
		std::copy(given.begin(), given.end(), key->begin());
	}
	const auto enableP2P = (parser.value("p2p") == "1");

	// With --keys the start is the answer, and the engine waits for the token
	// as PrepareRelay() of telenok_call_relay.cpp does. Without it the engine
	// starts at once.
	const auto lateMs = parser.value("late").toInt();
	const auto keysMs = parser.value("keys").toInt();
	const auto engineMs = parser.isSet("keys")
		? std::clamp(
			lateMs,
			keysMs,
			keysMs + int(*StartWithoutGrantAfter(RelayMode::Auto)))
		: 0;

	auto threads = Threads();
	const auto start = Clock::now();
	auto peers = std::array<Peer, 2>();
	const auto frequencies = std::array<int, 2>{ 500, 1000 };

	const auto create = [&](int index) {
		auto &peer = peers[index];
		auto own = servers;
		if (parser.isSet("relay")) {
			auto list = std::vector<RelayServer>();
			for (const auto &server : servers) {
				list.push_back(*RelayServer::From(server.host, server.port));
			}
			const auto grant = RelayGrant{
				.url = QUrl(parser.value("relay")),
				.token = parser.value("token"),
			};
			const auto late = (lateMs > engineMs);
			peer.tunnel = std::make_unique<RelayTunnel>(
				list,
				late ? std::nullopt : std::make_optional(grant),
				[](RelayTunnel::GrantCallback done) { done(std::nullopt); });
			// As RelayedServers() of telenok_call_relay.cpp, which needs a
			// session.
			for (auto &server : own) {
				const auto value = *RelayServer::From(server.host, server.port);
				const auto i = peer.tunnel->locals().find(value);
				if (i == peer.tunnel->locals().end()) {
					std::fprintf(stderr, "local ports did not open\n");
					return false;
				}
				if (server.login == "reflector") {
					server.publicPort = server.port;
				}
				server.host = i->second.host;
				server.port = i->second.port;
			}
			if (late) {
				// As the call does while its token is on the way.
				own.insert(end(own), begin(servers), end(servers));
				const auto tunnel = peer.tunnel.get();
				const auto left = lateMs - engineMs;
				QTimer::singleShot(left, Qt::PreciseTimer, &app, [=] {
					tunnel->connect(grant);
				});
			}
		}
		peer.ear = std::make_shared<Ear>(frequencies[1 - index], start);
		const auto raw = &peer;
		const auto other = &peers[1 - index];
		auto options = tgcalls::FakeAudioDeviceModule::Options();
		options.samples_per_sec = kRate;
		options.num_channels = 1;
		options.scheduler_ = [&](tgcalls::FakeAudioDeviceModule::Task task) {
			threads.run(std::move(task));
		};
		const auto creator = tgcalls::FakeAudioDeviceModule::Creator(
			peer.ear,
			std::make_shared<Tone>(frequencies[index]),
			options);
		tgcalls::Descriptor descriptor = {
			.version = version,
			.config = tgcalls::Config{
				.initializationTimeout = 30.,
				.receiveTimeout = 10.,
				.dataSaving = tgcalls::DataSaving::Never,
				.enableP2P = enableP2P,
				.enableAEC = false,
				.enableNS = false,
				.enableAGC = false,
				.enableVolumeControl = true,
				.maxApiLayer = 92,
			},
			.rtcServers = own,
			.encryptionKey = tgcalls::EncryptionKey(key, index == 0),
			.stateUpdated = [=](tgcalls::State state) {
				const auto connected = (state == tgcalls::State::Established);
				raw->connectedNow = connected;
				auto never = -1;
				if (connected) {
					raw->connectedMs.compare_exchange_strong(
						never,
						int(std::chrono::duration_cast<
							std::chrono::milliseconds>(
								Clock::now() - start).count()));
				}
			},
			.signalingDataEmitted = [=, &app](
					const std::vector<uint8_t> &data) {
				if (single) {
					const auto bytes = QByteArray(
						reinterpret_cast<const char*>(data.data()),
						data.size());
					std::printf("S %s\n", bytes.toHex().constData());
					std::fflush(stdout);
					return;
				}
				QMetaObject::invokeMethod(&app, [=, &app] {
					QTimer::singleShot(kSignalingDelayMs, &app, [=] {
						if (other->instance) {
							other->instance->receiveSignalingData(data);
						}
					});
				}, Qt::QueuedConnection);
			},
			.createAudioDeviceModule = [=](webrtc::TaskQueueFactory *factory) {
				auto result = creator(factory);
				const auto lock = std::lock_guard(raw->deviceMutex);
				raw->device = result;
				return result;
			},
		};
		peer.instance = tgcalls::Meta::Create(version, std::move(descriptor));
		if (!peer.instance) {
			auto known = std::string();
			for (const auto &one : tgcalls::Meta::Versions()) {
				known += ' ' + one;
			}
			std::fprintf(stderr, "no such version, there are:%s\n", known.c_str());
			return false;
		}
		peer.instance->setNetworkType(tgcalls::NetworkType::WiFi);
		peer.instance->setMuteMicrophone(false);
		return true;
	};
	const auto createBoth = [&] {
		if (single ? !create(mine) : (!create(0) || !create(1))) {
			// The first engine may be running already: no orderly way out.
			std::_Exit(2);
		}
	};
	if (engineMs > 0) {
		QTimer::singleShot(engineMs, Qt::PreciseTimer, &app, createBoth);
	} else {
		createBoth();
	}

	auto finished = false;
	const auto finish = [&] {
		if (std::exchange(finished, true)) {
			return;
		}
		auto list = QJsonArray();
		for (const auto &peer : peers) {
			if (!peer.ear) {
				if (single) {
					continue;
				}
				std::_Exit(2);
			}
			auto one = QJsonObject{
				{ "connected_ms", peer.connectedMs.load() },
				{ "connected_at_end", peer.connectedNow.load() },
				{ "first_heard_ms", peer.ear->firstMs() },
				{ "heard_ms", peer.ear->heard() },
				// Of the tone in a second.
				{ "full", 600 },
			};
			if (single) {
				one.insert("frames", peer.ear->frames());
			}
			list.push_back(one);
		}
		const auto result = single
			? list.first().toObject()
			: QJsonObject{ { "peers", list } };
		std::printf(
			"%s\n",
			QJsonDocument(result).toJson(QJsonDocument::Compact).constData());
		std::fflush(stdout);

		const auto left = std::make_shared<std::atomic<int>>(single ? 1 : 2);
		for (auto &peer : peers) {
			if (!peer.instance) {
				continue;
			}
			peer.instance->stop([=, &app](tgcalls::FinalState) {
				if (!--*left) {
					QMetaObject::invokeMethod(
						&app,
						[] { QCoreApplication::quit(); },
						Qt::QueuedConnection);
				}
			});
		}
		QTimer::singleShot(10'000, &app, [] {
			std::fprintf(stderr, "the engines did not stop in 10 s\n");
			std::_Exit(3);
		});
	};
	QTimer::singleShot(seconds * 1000, &app, finish);
	if (single) {
		// Never joined: the process ends with _Exit().
		std::thread([&] {
			auto line = std::string();
			while (std::getline(std::cin, line)) {
				if (line == "Q") {
					break;
				} else if (!line.starts_with("S ")) {
					continue;
				}
				const auto bytes = QByteArray::fromHex(
					QByteArray::fromStdString(line.substr(2)));
				QMetaObject::invokeMethod(&app, [&, bytes] {
					if (!finished && peers[mine].instance) {
						peers[mine].instance->receiveSignalingData(
							std::vector<uint8_t>(bytes.begin(), bytes.end()));
					}
				}, Qt::QueuedConnection);
			}
			QMetaObject::invokeMethod(&app, finish, Qt::QueuedConnection);
		}).detach();
	}
	const auto code = app.exec();
	// The fake device does not stop recording when it is destroyed.
	for (auto &peer : peers) {
		const auto lock = std::lock_guard(peer.deviceMutex);
		if (peer.device) {
			peer.device->StopRecording();
			peer.device->StopPlayout();
		}
	}
	threads.join();
	for (auto &peer : peers) {
		peer.instance = nullptr;
		peer.tunnel = nullptr;
	}
	// tgcalls finishes on its own threads after an instance is gone, they must
	// not meet the process's static destructors.
	std::this_thread::sleep_for(std::chrono::seconds(1));
	std::fflush(stderr);
	std::_Exit(code);
}
