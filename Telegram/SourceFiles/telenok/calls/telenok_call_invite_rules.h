/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonObject>
#include <QtCore/QString>

#include <cstdint>
#include <map>
#include <optional>
#include <set>
#include <vector>

// The server's rules of the call invitation (garvis
// docs/telenok/call-invite-copy.md), as iOS's TelenokInviteRules and
// Android's CallInviteRules: at which point of an outgoing call a card is
// shown, with which texts and buttons. A rule that would send by itself
// (OD-399) or has anything unknown makes the whole assignment invalid, and
// the app's own behaviour stays. Pure rules, no network and no interface.
namespace Telenok::Calls {

enum class InvitePoint {
	Contact,
	Press,
	Dialing,
	Ringing,
	Active,
	Ended,
	Missed,
	Disconnected,
	Reconnecting,
};

enum class InviteAction {
	Send,
	Copy,
	Share,
	Open,
	Close,
};

enum class InviteSurface {
	Sheet,
	Banner,
	None,
};

enum class InviteIllustration {
	Telenok,
	Phone,
	Message,
};

[[nodiscard]] QString InvitePointKey(InvitePoint point);
[[nodiscard]] QString InviteActionKey(InviteAction action);
[[nodiscard]] bool InviteEndPoint(InvitePoint point);

struct InviteRule {
	struct Button {
		QString title;
		InviteAction action = InviteAction::Close;
	};

	InvitePoint point = InvitePoint::Ended;
	InviteSurface surface = InviteSurface::None;
	QString title;
	QString text;
	InviteIllustration illustration = InviteIllustration::Telenok;
	QString image;
	std::vector<Button> buttons;
	bool withoutTelenok = false;
	bool firstCall = false;
	int afterCalls = 0;
	int64_t cooldownMs = 0;
	int showDelayMs = 0;
	std::optional<bool> video; // Any call when not set.

	// `elapsedMs`: since this rule was last shown for the contact.
	[[nodiscard]] bool matches(
		InvitePoint at,
		int previous,
		bool videoCall,
		bool absent,
		std::optional<int64_t> elapsedMs) const;
};

struct InviteAssignment {
	static constexpr auto kMaxBytes = 65536;
	static constexpr auto kMaxRules = 32;

	int64_t version = 0;
	QString variant;
	QString start;
	std::vector<InviteRule> rules; // Empty: the control group, no cards.

	[[nodiscard]] QString link() const;

	// nullopt: not an assignment of `caller` the app fully understands.
	[[nodiscard]] static std::optional<InviteAssignment> Decode(
		const QByteArray &json,
		uint64_t caller);
};

// What is remembered about the calls to one contact, on this device only.
struct InviteHistory {
	int calls = 0;
	bool withoutTelenok = false;
	std::map<QString, int64_t> shown; // The rule's stamp, unix ms.

	void remember(const QString &stamp, int64_t nowMs);

	[[nodiscard]] QByteArray serialize() const;
	[[nodiscard]] static InviteHistory FromSerialized(const QByteArray &data);
};

// A name for the pair that does not tell who they are.
[[nodiscard]] QByteArray InviteHistoryKey(uint64_t caller, uint64_t peer);

// One call: each point shows a card once, the first rule that fits.
class InviteMatcher final {
public:
	InviteMatcher(int previous, bool video);

	struct Match {
		InviteRule rule;
		QString stamp;
	};
	[[nodiscard]] std::optional<Match> match(
		InvitePoint point,
		const InviteAssignment &assignment,
		const InviteHistory &history,
		int64_t nowMs);

	// A call that was not connected or was cut: `ended` when it has no rule.
	[[nodiscard]] std::optional<Match> matchEnd(
		bool connected,
		bool disconnected,
		const InviteAssignment &assignment,
		const InviteHistory &history,
		int64_t nowMs);

	[[nodiscard]] bool takeSend(); // Once in a call.
	[[nodiscard]] bool sent() const;

private:
	int _previous = 0;
	bool _video = false;
	bool _sent = false;
	std::set<InvitePoint> _visited;

};

// Whether a failed call was cut by the network, not refused.
[[nodiscard]] bool InviteConnectionFailed(const QString &error);

[[nodiscard]] QByteArray InviteAssignmentBody(
	const QString &language,
	int build);

// The events wait in the account's storage until the server settles them.
inline constexpr auto kInviteExposuresKept = 128;
inline constexpr auto kInviteExposuresBatch = 64;
[[nodiscard]] QJsonArray AppendInviteExposure(
	QJsonArray pending,
	const QString &eventId,
	int64_t version,
	const QString &variant,
	const QString &event);
// The first ones of one version and variant.
[[nodiscard]] QJsonArray InviteExposuresBatch(const QJsonArray &pending);
[[nodiscard]] QJsonArray WithoutInviteExposures(
	const QJsonArray &pending,
	const QJsonArray &sent);
[[nodiscard]] QByteArray InviteExposuresBody(const QJsonArray &batch);
[[nodiscard]] bool InviteExposuresSettled(int status);

} // namespace Telenok::Calls
