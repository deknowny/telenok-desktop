/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/net/telenok_local_router.h"

#ifdef TELENOK_MTHELL

#include "base/openssl_help.h"
#include "base/random.h"
#include "base/timer.h"
#include "core/application.h"
#include "core/core_settings.h"
#include "mtproto/connection_abstract.h"
#include "mtproto/facade.h"
#include "mtproto/mtproto_config.h"
#include "mtproto/mtproto_dc_options.h"
#include "telenok/net/telenok_router_watch.h"
#include "telenok/net/telenok_stream_host.h"

#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QSaveFile>
#include <QtNetwork/QNetworkInterface>
#include <QtNetwork/QNetworkProxyFactory>
#include <QtNetwork/QUdpSocket>

#include <atomic>
#include <optional>
#include <set>
#include <utility>

namespace Telenok::Net {
namespace {

constexpr auto kWorkerThreads = 2;
constexpr auto kNetworkCheckInterval = crl::time(10'000);
constexpr auto kDirectCheckInterval = crl::time(500);
constexpr auto kAnswersInterval = crl::time(1000);
constexpr auto kNetworkKeySize = 16;
constexpr auto kSaltSize = 16;
constexpr auto kMaxStateFile = qint64(4 * 1024 * 1024);

const auto kRouterHost = u"127.0.0.1"_q;
const auto kRouteMemoryFile = u"route-memory.bin"_q;
const auto kConfigFile = u"connectivity.json"_q;
const auto kSaltFile = u"network-salt.bin"_q;
const auto kOtherRoutesFile = u"other-routes"_q;

[[nodiscard]] QString StatePath(const QString &name) {
	return cWorkingDir() + u"tdata/telenok_net/"_q + name;
}

[[nodiscard]] QByteArray ReadState(const QString &name) {
	auto file = QFile(StatePath(name));
	return (file.open(QIODevice::ReadOnly) && file.size() <= kMaxStateFile)
		? file.readAll()
		: QByteArray();
}

void WriteState(const QString &name, const QByteArray &data) {
	QDir().mkpath(StatePath(QString()));
	auto file = QSaveFile(StatePath(name));
	if (!file.open(QIODevice::WriteOnly)
		|| file.write(data) != data.size()
		|| !file.commit()) {
		LOG(("Telenok Net: could not keep %1.").arg(name));
	}
}

[[nodiscard]] MTBytes ToEngine(const QByteArray &value) {
	return {
		reinterpret_cast<const uint8_t*>(value.constData()),
		size_t(value.size()),
	};
}

[[nodiscard]] QString RouteName(int32_t route) {
	switch (route) {
	case MTRouterRouteDirect: return u"direct"_q;
	case MTRouterRoutePublic: return u"public"_q;
	case MTRouterRouteGateway: return u"gateway"_q;
	}
	return u"none"_q;
}

void CheckDirectRoute();

void OnEvent(void *, MTSessionHandle session, const MTEvent *event) {
	const auto payload = event->payload;
	const auto guard = gsl::finally([&] {
		if (payload) {
			mthell_mt_buffer_free(payload);
		}
	});
	if (session) {
		return;
	}
	const auto kept = payload
		? QByteArray(
			reinterpret_cast<const char*>(mthell_mt_buffer_data(payload)),
			qsizetype(mthell_mt_buffer_length(payload)))
		: QByteArray();
	switch (event->kind) {
	case MTEventKindRouteMemoryChanged:
		if (!kept.isEmpty()) {
			WriteState(kRouteMemoryFile, kept);
		}
		break;
	case MTEventKindConnectivityConfig:
		if (!kept.isEmpty()) {
			WriteState(kConfigFile, kept);
		}
		break;
	case MTEventKindRouterRoute:
		LOG(("Telenok Net: route %1, dc %2."
			).arg(RouteName(event->code)
			).arg(event->integer1));
		break;
	case MTEventKindRouterError:
		LOG(("Telenok Net: router error %1, dc %2."
			).arg(event->code
			).arg(event->integer1));
		break;
	case MTEventKindDirectRoute:
		DEBUG_LOG(("Telenok Net: the direct way turned %1.").arg(event->code));
		// At once: a short silence may be over by the next look.
		crl::on_main([] { CheckDirectRoute(); });
		break;
	default:
		break;
	}
}

void OnLog(void *, int32_t level, MTString message) {
	DEBUG_LOG(("Telenok Net: [%1] %2"
		).arg(level
		).arg(QString::fromUtf8(message.data, qsizetype(message.length))));
}

// Whether the system says that there is no way out. The adapters do not tell:
// a virtual one of Hyper-V, WSL or Docker keeps running with no network. A
// datagram socket is only told where to, nothing is sent; the addresses are
// of no one. An answer other than "unreachable" is not taken for no network.
[[nodiscard]] bool NoWayOut() {
	const auto told = [](const QString &address) {
		auto socket = QUdpSocket();
		socket.setProxy(QNetworkProxy::NoProxy);
		socket.connectToHost(QHostAddress(address), 443);
		return (socket.state() == QAbstractSocket::ConnectedState)
			? std::optional<QAbstractSocket::SocketError>()
			: std::make_optional(socket.error());
	};
	const auto ipv4 = told(u"192.0.2.1"_q);
	return (ipv4 == QAbstractSocket::NetworkError)
		&& told(u"2001:db8::1"_q).has_value();
}

// The computer's networks as a salted hash, the key of the routes that
// worked: neither the engine nor the file sees an address.
[[nodiscard]] QByteArray NetworkKey(const QByteArray &salt) {
	if (NoWayOut()) {
		return QByteArray();
	}
	auto parts = std::set<QByteArray>();
	for (const auto &network : QNetworkInterface::allInterfaces()) {
		const auto flags = network.flags();
		if (!(flags & QNetworkInterface::IsRunning)
			|| (flags & QNetworkInterface::IsLoopBack)) {
			continue;
		}
		for (const auto &entry : network.addressEntries()) {
			const auto ip = entry.ip();
			if (ip.isLinkLocal() || ip.isLoopback()) {
				continue;
			}
			const auto ipv6 = (ip.protocol() == QAbstractSocket::IPv6Protocol);
			const auto prefix = ipv6 ? 64 : entry.prefixLength();
			if (prefix < 0) {
				continue;
			}
			const auto subnet = QHostAddress::parseSubnet(
				ip.toString().section('%', 0, 0)
				+ '/'
				+ QString::number(prefix)).first;
			parts.emplace((network.name()
				+ ' '
				+ subnet.toString()
				+ '/'
				+ QString::number(prefix)).toUtf8());
		}
	}
	if (parts.empty()) {
		return QByteArray();
	}
	auto full = salt;
	for (const auto &part : parts) {
		full += part + '\n';
	}
	const auto hash = openssl::Sha256(bytes::make_span(full));
	return QByteArray(
		reinterpret_cast<const char*>(hash.data()),
		kNetworkKeySize);
}

[[nodiscard]] QByteArray NetworkSalt() {
	auto result = ReadState(kSaltFile);
	if (result.size() != kSaltSize) {
		result = QByteArray(kSaltSize, Qt::Uninitialized);
		base::RandomFill(result.data(), result.size());
		WriteState(kSaltFile, result);
	}
	return result;
}

class Router final {
public:
	Router();
	~Router();

	[[nodiscard]] bool start();
	void stop();
	[[nodiscard]] const MTP::ProxyData &proxy() const {
		return _proxy;
	}
	void setDcOptions(const MTP::DcOptions &options);
	void setOthersAllowed(bool allowed);
	void setSignInDc(int dcId);
	[[nodiscard]] uint8_t directRoute() const;
	[[nodiscard]] const QByteArray &network() const {
		return _network;
	}

private:
	void checkNetwork();

	MTEngine *_engine = nullptr;
	const std::unique_ptr<StreamHost> _streams;
	MTP::ProxyData _proxy;
	QByteArray _salt;
	QByteArray _network;
	base::Timer _networkTimer;

};

std::atomic<uint32> RunningPort = 0;
int SignInDc = 0;

struct Consent {
	rpl::variable<bool> allowed = false;
	rpl::variable<bool> needed = false;
	base::Timer timer;
};

// Lives as long as the process: the windows may ask after the router is over.
[[nodiscard]] Consent &TheConsent() {
	static const auto result = [] {
		const auto consent = new Consent();
		consent->allowed = (ReadState(kOtherRoutesFile) == "1");
		return consent;
	}();
	return *result;
}

Router::Router()
: _streams(std::make_unique<StreamHost>())
, _networkTimer([=] { checkNetwork(); }) {
	if (mthell_mt_engine_abi_version() != MTHELL_ENGINE_ABI_VERSION
		|| mthell_mt_router_abi_version() != MTHELL_ROUTER_ABI_VERSION) {
		LOG(("Telenok Net: the engine's version is not the header's."));
		return;
	}
	_engine = mthell_mt_engine_create(
		kWorkerThreads,
		_streams.get(),
		OnEvent,
		OnLog);
	if (!_engine) {
		LOG(("Telenok Net: the engine did not start."));
		return;
	}
	// Before anything is dialled.
	setOthersAllowed(TheConsent().allowed.current());
	setSignInDc(SignInDc);
	_streams->attach(_engine);
	_salt = NetworkSalt();
	_network = NetworkKey(_salt);
	// Started with no network: no change of it will come to say so.
	mthell_mt_engine_set_network_available(_engine, !_network.isEmpty());
	mthell_mt_engine_set_network(_engine, ToEngine(_network));
	if (const auto memory = ReadState(kRouteMemoryFile); !memory.isEmpty()) {
		mthell_mt_engine_set_route_memory(_engine, ToEngine(memory));
	}
	// The engine checks the signature and takes only a newer one.
	if (const auto config = ReadState(kConfigFile); !config.isEmpty()) {
		mthell_mt_engine_set_connectivity_config(_engine, ToEngine(config));
	}
}

Router::~Router() {
	if (_engine) {
		stop();
		_streams->finish();
		mthell_mt_engine_destroy(_engine);
	}
}

bool Router::start() {
	if (!_engine) {
		return false;
	} else if (_proxy) {
		return true;
	}
	const auto config = MTRouterConfig();
	auto endpoint = MTRouterEndpoint();
	if (!mthell_mt_router_start(_engine, &config, &endpoint)) {
		LOG(("Telenok Net: the router did not start."));
		return false;
	}
	// "dd": frames with their length in bytes. With a plain secret it is
	// in words of four bytes, and answers that come through a proxy have
	// a random tail: after the first odd one nothing could be read.
	_proxy = MTP::ProxyData{
		.type = MTP::ProxyData::Type::Mtproto,
		.host = kRouterHost,
		.port = endpoint.port,
		.password = u"dd"_q + QString::fromLatin1(QByteArray(
			reinterpret_cast<const char*>(endpoint.secret),
			sizeof(endpoint.secret)).toHex()),
	};
	RunningPort = endpoint.port;
	_networkTimer.callEach(kNetworkCheckInterval);
	LOG(("Telenok Net: the router runs."));
	return true;
}

void Router::stop() {
	if (_proxy) {
		_networkTimer.cancel();
		_proxy = MTP::ProxyData();
		RunningPort = 0;
		mthell_mt_router_stop(_engine);
	}
}

void Router::setOthersAllowed(bool allowed) {
	if (_engine) {
		mthell_mt_engine_set_other_routes_allowed(_engine, allowed ? 1 : 0);
	}
}

void Router::setSignInDc(int dcId) {
	if (_engine) {
		mthell_mt_engine_set_sign_in_dc(_engine, dcId);
	}
}

uint8_t Router::directRoute() const {
	return _engine
		? mthell_mt_engine_direct_route(_engine)
		: uint8_t(MTDirectRouteUnknown);
}

void Router::checkNetwork() {
	auto now = NetworkKey(_salt);
	if (_network == now) {
		return;
	}
	_network = std::move(now);
	mthell_mt_engine_set_network_available(_engine, !_network.isEmpty());
	mthell_mt_engine_set_network(_engine, ToEngine(_network));
	mthell_mt_engine_network_path_changed(_engine);
}

void Router::setDcOptions(const MTP::DcOptions &options) {
	if (!_engine || options.isTestMode()) {
		return; // Their built-in addresses are given with the production ones.
	}
	auto endpoints = std::vector<std::pair<int32_t, MTP::DcOptions::Endpoint>>();
	const auto add = [&](
			const MTP::DcOptions &from,
			MTP::DcId dcId,
			MTP::DcType type,
			int32_t id) {
		using Variants = MTP::DcOptions::Variants;
		const auto variants = from.lookup(dcId, type, false);
		for (const auto &address : variants.data) {
			for (const auto &endpoint : address[Variants::Tcp]) {
				if (endpoint.secret.empty()) {
					endpoints.emplace_back(id, endpoint);
				}
			}
		}
	};
	for (const auto dcId : options.configEnumDcIds()) {
		add(options, dcId, MTP::DcType::Regular, dcId);
		add(options, dcId, MTP::DcType::MediaCluster, -int32_t(dcId));
	}
	if (!endpoints.empty()) {
		// The list replaces all the addresses the engine knows.
		auto test = MTP::DcOptions(MTP::Environment::Test);
		test.constructFromBuiltIn();
		for (const auto dcId : test.configEnumDcIds()) {
			const auto id = MTP::details::kTestModeDcIdShift + dcId;
			add(test, dcId, MTP::DcType::Regular, id);
		}
	}
	auto list = std::vector<MTRouterDcAddress>();
	list.reserve(endpoints.size());
	for (const auto &[id, endpoint] : endpoints) {
		list.push_back({
			.dc_id = id,
			.address = {
				.host = { endpoint.ip.data(), endpoint.ip.size() },
				.port = uint16_t(endpoint.port),
			},
		});
	}
	if (!list.empty()) {
		mthell_mt_router_set_dc_addresses(_engine, list.data(), list.size());
	}
}

std::unique_ptr<Router> Instance;
int Generation = 0;
bool Finished = false;
bool Allowed = false; // By the proxy settings, whether it runs or not.
Fn<void()> Reconnect;
const void *SignInOwner = nullptr;

struct Watching {
	RouterWatch watch;
	crl::time checkedAt = 0;
	bool answered = false; // Since then.
	QByteArray network;
	base::Timer timer;
};
std::unique_ptr<Watching> Watcher;

// A computer that goes out through the system's proxy keeps doing so.
[[nodiscard]] bool SystemHasProxy() {
	const auto query = QNetworkProxyQuery(
		QUrl(u"https://telegram.org"_q));
	for (const auto &proxy : QNetworkProxyFactory::systemProxyForQuery(query)) {
		if (proxy.type() != QNetworkProxy::NoProxy
			&& proxy.type() != QNetworkProxy::DefaultProxy) {
			return true;
		}
	}
	return false;
}

// Read, not listened to: what another network changes comes without an event.
void CheckDirectRoute() {
	auto &consent = TheConsent();
	const auto asks = Allowed
		&& Instance
		&& Instance->proxy()
		&& !consent.allowed.current();
	if (!asks) {
		consent.needed = false;
		return;
	}
	const auto state = int(Instance->directRoute());
	static auto Logged = -1;
	if (Logged != state) {
		Logged = state;
		DEBUG_LOG(("Telenok Net: the direct way's state is %1.").arg(state));
	}
	switch (state) {
	case MTDirectRouteRefused:
	case MTDirectRouteSilent: consent.needed = true; break;
	case MTDirectRouteAnswered:
	case MTDirectRouteNoNetwork: consent.needed = false; break;
	default: break; // Not known yet: what was said last stays.
	}
}

void WatchDirectRoute() {
	auto &consent = TheConsent();
	CheckDirectRoute();
	if (Finished || consent.allowed.current()) {
		consent.timer.cancel();
	} else if (!consent.timer.isActive()) {
		consent.timer.setCallback(CheckDirectRoute);
		consent.timer.callEach(kDirectCheckInterval);
	}
}

void Apply(bool allowed, const Fn<void()> &changed) {
	Allowed = allowed;
	const auto was = LocalRouterProxy();
	if (!allowed) {
		if (Instance) {
			Instance->stop();
		}
	} else {
		if (!Instance) {
			Instance = std::make_unique<Router>();
		}
		if (Instance->start()) {
			SetLocalRouterDcOptions(
				Core::App().fallbackProductionConfig().dcOptions());
		}
	}
	if (LocalRouterProxy() != was) {
		changed();
	}
	WatchDirectRoute();
}

void CheckAnswers(
		const Fn<ConnectionSigns()> &signs,
		const Fn<void()> &changed) {
	const auto running = Allowed && Instance;
	const auto network = running ? Instance->network() : QByteArray();
	if (running && Watcher->network != network) {
		Watcher->network = network;
		Watcher->watch.networkChanged();
	}
	const auto now = signs();
	const auto time = crl::now();
	// An answer may be over by the check: the sign in goes to another data
	// center right after the first one answered.
	Watcher->answered |= now.answered;
	if (time - Watcher->checkedAt < RouterWatch::kCheckInterval) {
		return;
	}
	Watcher->checkedAt = time;
	const auto answered = std::exchange(Watcher->answered, false);
	if (!Watcher->watch.check(time, {
		// mthell waits for the person: starting anew would not help.
		.running = running && !TheConsent().needed.current(),
		.online = !network.isEmpty(),
		.answered = answered,
		.busy = now.busy,
	})) {
		return;
	}
	LOG(("Telenok Net: Telegram does not answer, starting mthell anew."));
	// The old engine goes first: both would write the same files.
	Instance = nullptr;
	Apply(true, changed);
	if (!LocalRouterProxy()) {
		changed(); // It did not start: the sessions still have its address.
	}
}

} // namespace

void WatchLocalRouter(Fn<ConnectionSigns()> signs, Fn<void()> changed) {
	if (Finished) {
		return;
	}
	Watcher = std::make_unique<Watching>();
	Watcher->timer.setCallback([=] { CheckAnswers(signs, changed); });
	Watcher->timer.callEach(kAnswersInterval);
}

void RefreshLocalRouter(Fn<void()> changed) {
	const auto &settings = Core::App().settings().proxy();
	const auto generation = ++Generation;
	Reconnect = changed;
	if (Finished) {
		return;
	} else if (settings.isEnabled()) {
		Apply(false, changed);
	} else if (!settings.isSystem()) {
		Apply(true, changed);
	} else {
		// The system may look for its proxy in the network: not on main.
		crl::async([=] {
			const auto allowed = !SystemHasProxy();
			crl::on_main([=] {
				if (!Finished && generation == Generation) {
					Apply(allowed, changed);
				}
			});
		});
	}
}

void FinishLocalRouter() {
	Finished = true;
	Watcher = nullptr;
	Instance = nullptr;
	Reconnect = nullptr;
	WatchDirectRoute();
}

bool HasLocalRouter() {
	return true;
}

void SetSignInDc(not_null<const void*> owner, int dcId) {
	if (!dcId && SignInOwner != owner.get()) {
		return; // Another window signs in already.
	}
	SignInOwner = dcId ? owner.get() : nullptr;
	if (SignInDc == dcId) {
		return;
	}
	SignInDc = dcId;
	if (Instance) {
		Instance->setSignInDc(dcId);
	}
}

bool OtherRoutesAllowed() {
	return TheConsent().allowed.current();
}

rpl::producer<bool> OtherRoutesAllowedValue() {
	return TheConsent().allowed.value();
}

void SetOtherRoutesAllowed(bool allowed) {
	auto &consent = TheConsent();
	if (consent.allowed.current() == allowed) {
		return;
	}
	WriteState(kOtherRoutesFile, allowed ? "1" : "0");
	if (Instance) {
		Instance->setOthersAllowed(allowed);
	}
	consent.allowed = allowed;
	WatchDirectRoute();
	ReconnectLocalRouter();
}

void ReconnectLocalRouter() {
	if (Reconnect && Allowed && Instance) {
		Reconnect();
	}
}

bool OtherRoutesNeeded() {
	return TheConsent().needed.current();
}

rpl::producer<bool> OtherRoutesNeededValue() {
	return TheConsent().needed.value();
}

MTP::ProxyData LocalRouterProxy() {
	return Instance ? Instance->proxy() : MTP::ProxyData();
}

bool IsLocalRouter(const MTP::ProxyData &proxy) {
	return (proxy.type == MTP::ProxyData::Type::Mtproto)
		&& (proxy.host == kRouterHost)
		&& (proxy.port == RunningPort.load());
}

void SetLocalRouterDcOptions(const MTP::DcOptions &options) {
	if (Instance) {
		Instance->setDcOptions(options);
	}
}

} // namespace Telenok::Net

#else // TELENOK_MTHELL

namespace Telenok::Net {

void RefreshLocalRouter(Fn<void()> changed) {
}

void WatchLocalRouter(Fn<ConnectionSigns()> signs, Fn<void()> changed) {
}

void FinishLocalRouter() {
}

bool HasLocalRouter() {
	return false;
}

void SetSignInDc(not_null<const void*> owner, int dcId) {
}

bool OtherRoutesAllowed() {
	return true;
}

rpl::producer<bool> OtherRoutesAllowedValue() {
	return rpl::single(true);
}

void SetOtherRoutesAllowed(bool allowed) {
}

void ReconnectLocalRouter() {
}

bool OtherRoutesNeeded() {
	return false;
}

rpl::producer<bool> OtherRoutesNeededValue() {
	return rpl::single(false);
}

MTP::ProxyData LocalRouterProxy() {
	return MTP::ProxyData();
}

bool IsLocalRouter(const MTP::ProxyData &proxy) {
	return false;
}

void SetLocalRouterDcOptions(const MTP::DcOptions &options) {
}

} // namespace Telenok::Net

#endif // TELENOK_MTHELL
