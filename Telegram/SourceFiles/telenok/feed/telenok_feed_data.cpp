/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_data.h"

#include "data/data_channel.h"
#include "data/data_session.h"
#include "data/data_types.h"
#include "history/history.h"
#include "history/history_item.h"
#include "history/view/history_view_element.h"
#include "main/main_session.h"
#include "storage/storage_account.h"
#include "telenok/feed/telenok_feed_link.h"

#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>

namespace Telenok::Feed {
namespace {

constexpr auto kChannelsPerPage = 10;
constexpr auto kPostsPerChannel = 10;
constexpr auto kMaxChannels = 200;
constexpr auto kHiddenLimit = 1000;
constexpr auto kHiddenPref = "telenok_feed_hidden";

[[nodiscard]] std::map<not_null<Main::Session*>, std::weak_ptr<Subscriptions>> &All() {
	static auto result = std::map<
		not_null<Main::Session*>,
		std::weak_ptr<Subscriptions>>();
	return result;
}

// The channel's loaded posts as cards, an album one card.
[[nodiscard]] std::vector<std::pair<TimeId, Post>> PostsOf(
		not_null<ChannelData*> channel,
		int limit) {
	auto result = std::vector<std::pair<TimeId, Post>>();
	const auto history = channel->owner().history(channel);
	auto group = MessageGroupId();
	for (auto i = history->blocks.rbegin(); i != history->blocks.rend(); ++i) {
		const auto &messages = (*i)->messages;
		for (auto j = messages.rbegin(); j != messages.rend(); ++j) {
			const auto item = (*j)->data();
			if (!item->isRegular() || item->isService()) {
				continue;
			}
			const auto groupId = item->groupId();
			if (groupId && groupId == group && !result.empty()) {
				auto &ids = result.back().second;
				ids.insert(ids.begin(), item->fullId());
				continue;
			}
			if (int(result.size()) >= limit) {
				return result;
			}
			group = groupId;
			result.emplace_back(item->date(), Post{ item->fullId() });
		}
	}
	return result;
}

} // namespace

Subscriptions::Subscriptions(not_null<Main::Session*> session)
: _session(session)
, _api(&session->mtp()) {
}

std::shared_ptr<Subscriptions> Subscriptions::For(
		not_null<Main::Session*> session) {
	auto &all = All();
	if (const auto existing = all[session].lock()) {
		return existing;
	}
	auto result = std::make_shared<Subscriptions>(session);
	all[session] = result;
	session->lifetime().add([=] {
		All().erase(session);
	});
	return result;
}

rpl::producer<FeedState> Subscriptions::state() const {
	return _state.value();
}

void Subscriptions::ensureStarted() {
	if (!_started) {
		_started = true;
		loadMore();
	}
}

void Subscriptions::refresh() {
	if (_refreshing) {
		return;
	}
	_started = true;
	_refreshing = true;
	_api.requestCancellingDiscard();
	_channels.clear();
	_next = 0;
	_pending = 0;
	_posts.clear();
	loadMore();
}

void Subscriptions::loadMore() {
	if (_pending) {
		return;
	}
	if (_channels.empty() && !_next) {
		_channels = FollowedChannels(_session, kMaxChannels);
	}
	const auto till = std::min(
		_next + kChannelsPerPage,
		int(_channels.size()));
	if (_next >= till) {
		push();
		return;
	}
	const auto from = _next;
	_next = till;
	_pending = till - from;
	push();
	for (auto i = from; i != till; ++i) {
		const auto channel = _channels[i];
		_api.request(MTPmessages_GetHistory(
			channel->input(),
			MTP_int(0), // offset_id
			MTP_int(0), // offset_date
			MTP_int(0), // add_offset
			MTP_int(kPostsPerChannel),
			MTP_int(0), // max_id
			MTP_int(0), // min_id
			MTP_long(0) // hash
		)).done([=](const MTPmessages_Messages &result) {
			_session->data().processExistingMessages(channel, result);
			auto ids = std::vector<MsgId>();
			result.match([&](const MTPDmessages_messagesNotModified &) {
			}, [&](const auto &data) {
				for (const auto &message : data.vmessages().v) {
					ids.push_back(IdFromMessage(message));
				}
			});
			auto group = MessageGroupId();
			for (const auto id : ranges::views::reverse(ids)) {
				const auto item = _session->data().message(channel->id, id);
				if (!item || !item->isRegular() || item->isService()) {
					continue;
				}
				const auto groupId = item->groupId();
				if (groupId && groupId == group && !_posts.empty()) {
					_posts.back().push_back(item->fullId());
				} else {
					group = groupId;
					_posts.push_back({ item->fullId() });
				}
			}
			--_pending;
			push();
		}).fail([=] {
			for (const auto &[date, post] : PostsOf(channel, kPostsPerChannel)) {
				_posts.push_back(post);
			}
			--_pending;
			push();
		}).send();
	}
}

void Subscriptions::push() {
	if (_refreshing) {
		if (_pending > 0) {
			auto state = _state.current();
			state.loading = true;
			_state = std::move(state);
			return;
		}
		_refreshing = false;
	}
	const auto dateOf = [&](const Post &post) {
		const auto item = _session->data().message(post.front());
		return item ? item->date() : TimeId();
	};
	auto posts = _posts;
	ranges::stable_sort(posts, [&](const Post &a, const Post &b) {
		return dateOf(a) > dateOf(b);
	});
	_state = FeedState{
		.posts = std::move(posts),
		.loading = (_pending > 0),
		.exhausted = (_next >= int(_channels.size())) && !_pending,
	};
}

FeedData::FeedData(not_null<Main::Session*> session)
: _session(session)
, _local(Subscriptions::For(session)) {
	ForgetServerData(session);
	loadHidden();
	_local->state(
	) | rpl::on_next([=](FeedState state) {
		_localState = std::move(state);
		combine();
	}, _lifetime);
	_local->ensureStarted();
}

rpl::producer<FeedState> FeedData::state() const {
	return _state.value();
}

const FeedState &FeedData::current() const {
	return _state.current();
}

void FeedData::loadMore() {
	_local->loadMore();
}

void FeedData::refresh() {
	_local->refresh();
}

void FeedData::combine() {
	auto state = _localState;
	state.posts.erase(ranges::remove_if(state.posts, [&](const Post &post) {
		// Left since the posts were read: no longer a subscription.
		const auto item = _session->data().message(post.front());
		const auto channel = item
			? item->history()->peer->asChannel()
			: nullptr;
		return hidden(post) || (channel && !channel->amIn());
	}), end(state.posts));
	_state = std::move(state);
}

bool FeedData::hidden(const Post &post) const {
	for (const auto &id : post) {
		if (_hidden.contains(id)) {
			return true;
		}
	}
	return false;
}

void FeedData::hide(const Post &post) {
	for (const auto &id : post) {
		if (_hidden.emplace(id).second) {
			_hiddenOrder.push_back(id);
		}
	}
	while (int(_hiddenOrder.size()) > kHiddenLimit) {
		_hidden.remove(_hiddenOrder.front());
		_hiddenOrder.erase(_hiddenOrder.begin());
	}
	saveHidden();
	combine();
}

void FeedData::loadHidden() {
	const auto stored = _session->local().readPref<QByteArray>(kHiddenPref);
	for (const auto &value : QJsonDocument::fromJson(stored).array()) {
		const auto parts = value.toString().split(':');
		if (parts.size() != 2 || !parts[0].toULongLong()) {
			continue;
		}
		const auto id = FullMsgId(
			PeerId(PeerIdHelper(parts[0].toULongLong())),
			MsgId(parts[1].toLongLong()));
		if (_hidden.emplace(id).second) {
			_hiddenOrder.push_back(id);
		}
	}
}

void FeedData::saveHidden() {
	auto list = QJsonArray();
	for (const auto &id : _hiddenOrder) {
		list.push_back(QString::number(id.peer.value)
			+ ':'
			+ QString::number(id.msg.bare));
	}
	_session->local().writePref<QByteArray>(
		kHiddenPref,
		QJsonDocument(list).toJson(QJsonDocument::Compact));
}

} // namespace Telenok::Feed
