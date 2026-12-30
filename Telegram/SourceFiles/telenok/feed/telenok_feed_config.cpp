/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_config.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtNetwork/QHostAddress>

#include <openssl/evp.h>

#include <memory>

namespace Telenok::Feed {
namespace {

struct PkeyDeleter {
	void operator()(EVP_PKEY *value) {
		EVP_PKEY_free(value);
	}
};

struct MdCtxDeleter {
	void operator()(EVP_MD_CTX *value) {
		EVP_MD_CTX_free(value);
	}
};

[[nodiscard]] bool VerifyEd25519(
		const QByteArray &key,
		const QByteArray &signature,
		const QByteArray &message) {
	if (key.size() != 32 || signature.size() != 64) {
		return false;
	}
	const auto pkey = std::unique_ptr<EVP_PKEY, PkeyDeleter>(
		EVP_PKEY_new_raw_public_key(
			EVP_PKEY_ED25519,
			nullptr,
			reinterpret_cast<const unsigned char*>(key.constData()),
			key.size()));
	const auto context = std::unique_ptr<EVP_MD_CTX, MdCtxDeleter>(
		EVP_MD_CTX_new());
	if (!pkey
		|| !context
		|| EVP_DigestVerifyInit(
			context.get(),
			nullptr,
			nullptr,
			nullptr,
			pkey.get()) != 1) {
		return false;
	}
	return EVP_DigestVerify(
		context.get(),
		reinterpret_cast<const unsigned char*>(signature.constData()),
		signature.size(),
		reinterpret_cast<const unsigned char*>(message.constData()),
		message.size()) == 1;
}

[[nodiscard]] std::optional<QJsonObject> ParseObject(const QByteArray &json) {
	auto error = QJsonParseError();
	const auto document = QJsonDocument::fromJson(json, &error);
	if (error.error != QJsonParseError::NoError || !document.isObject()) {
		return std::nullopt;
	}
	return document.object();
}

[[nodiscard]] bool IsFormat(const QJsonValue &value) {
	return value.isDouble()
		&& value.toDouble() == double(ConnectivityConfig::kFormat);
}

} // namespace

std::optional<QByteArray> FromHex(const QString &text) {
	if (text.size() % 2) {
		return std::nullopt;
	}
	const auto nibble = [](QChar ch) -> int {
		const auto c = ch.unicode();
		if (c >= '0' && c <= '9') {
			return c - '0';
		} else if (c >= 'a' && c <= 'f') {
			return c - 'a' + 10;
		} else if (c >= 'A' && c <= 'F') {
			return c - 'A' + 10;
		}
		return -1;
	};
	auto result = QByteArray();
	result.reserve(text.size() / 2);
	for (auto i = 0; i < text.size(); i += 2) {
		const auto high = nibble(text[i]);
		const auto low = nibble(text[i + 1]);
		if (high < 0 || low < 0) {
			return std::nullopt;
		}
		result.append(char((high << 4) | low));
	}
	return result;
}

bool MTProxyRoute::ValidSecret(const QByteArray &secret) {
	if (secret.isEmpty()) {
		return false;
	}
	switch (uchar(secret[0])) {
	case 0xdd: if (secret.size() == 17) return true; break;
	case 0xee: if (secret.size() > 17) return true; break;
	}
	return secret.size() == 16;
}

std::optional<MTProxyRoute> MTProxyRoute::Parse(const QJsonObject &object) {
	const auto id = object.value(u"id"_q).toString();
	if (object.value(u"kind"_q).toString() != u"mtproxy"_q || id.isEmpty()) {
		return std::nullopt;
	}
	const auto portValue = object.value(u"port"_q);
	const auto port = portValue.isDouble() ? portValue.toInteger() : 0;
	if (port <= 0 || port > 65535) {
		return std::nullopt;
	}
	auto host = object.value(u"ip"_q).toString();
	if (host.startsWith('[') && host.endsWith(']')) {
		host = host.mid(1, host.size() - 2);
	}
	const auto address = QHostAddress(host);
	const auto protocol = address.protocol();
	if (address.isNull()
		|| (protocol != QAbstractSocket::IPv4Protocol
			&& protocol != QAbstractSocket::IPv6Protocol)
		|| (protocol == QAbstractSocket::IPv4Protocol
			&& host.count('.') != 3)) {
		return std::nullopt;
	}
	const auto secret = FromHex(object.value(u"secret"_q).toString());
	if (!secret || !ValidSecret(*secret)) {
		return std::nullopt;
	}
	return MTProxyRoute{
		.id = id,
		.host = host,
		.port = int(port),
		.secret = *secret,
	};
}

std::map<QString, QByteArray> ConnectivityConfig::PinnedKeys() {
	static const unsigned char k1[] = {
		0xfd, 0x0c, 0xfb, 0xf9, 0x3b, 0xc1, 0x69, 0x4e,
		0x49, 0x22, 0xd4, 0x13, 0x36, 0x5f, 0x5e, 0x61,
		0x7c, 0x46, 0x02, 0x3d, 0xf2, 0xbb, 0x65, 0xb0,
		0xc3, 0x82, 0xbe, 0xd9, 0x10, 0x83, 0x18, 0x93,
	};
	return {
		{ u"k1"_q, QByteArray(reinterpret_cast<const char*>(k1), 32) },
	};
}

std::optional<ConnectivityConfig> ConnectivityConfig::Verify(
		const QByteArray &envelope,
		const std::map<QString, QByteArray> &keys) {
	if (envelope.size() > kMaxBytes) {
		return std::nullopt;
	}
	const auto object = ParseObject(envelope);
	if (!object
		|| !IsFormat(object->value(u"format"_q))
		|| !object->value(u"key"_q).isString()
		|| !object->value(u"payload"_q).isString()
		|| !object->value(u"signature"_q).isString()) {
		return std::nullopt;
	}
	const auto key = keys.find(object->value(u"key"_q).toString());
	const auto signature = FromHex(object->value(u"signature"_q).toString());
	const auto payload = object->value(u"payload"_q).toString().toUtf8();
	if (key == end(keys)
		|| !signature
		|| !VerifyEd25519(key->second, *signature, payload)) {
		return std::nullopt;
	}
	const auto data = ParseObject(payload);
	if (!data || !IsFormat(data->value(u"format"_q))) {
		return std::nullopt;
	}
	const auto version = data->value(u"version"_q);
	const auto issuedAt = data->value(u"issued_at"_q);
	if (!version.isDouble() || !issuedAt.isDouble()) {
		return std::nullopt;
	}
	auto result = ConnectivityConfig{
		.version = uint64_t(version.toInteger()),
		.issuedAt = issuedAt.toInteger(),
		.ttl = uint64_t(data->value(u"ttl"_q).toInteger(0)),
		.signed_ = envelope,
	};
	const auto routes = data->value(u"routes"_q).toArray();
	result.routeCount = int(routes.size());
	for (const auto &route : routes) {
		if (auto parsed = MTProxyRoute::Parse(route.toObject())) {
			result.mtProxies.push_back(std::move(*parsed));
		}
	}
	return result;
}

bool ConnectivityConfig::Newer(
		const ConnectivityConfig &candidate,
		const QByteArray &current,
		const std::map<QString, QByteArray> &keys) {
	if (current.isEmpty()) {
		return true;
	}
	const auto kept = Verify(current, keys);
	return !kept || candidate.version > kept->version;
}

} // namespace Telenok::Feed
