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
#include "telenok/feed/telenok_feed_interests.h"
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
	_started = true;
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

FeedData::FeedData(not_null<Main::Session*> session, Tab tab)
: _session(session)
, _tab(tab) {
	loadHidden();
	if (_tab == Tab::Mine) {
		requestMine();
		return;
	}
	if (_tab == Tab::New) {
		requestServerPage(true);
		return;
	}
	_local = Subscriptions::For(session);
	_local->state(
	) | rpl::on_next([=](FeedState state) {
		_localState = std::move(state);
		combine();
	}, _lifetime);
	_local->ensureStarted();
}

Tab FeedData::tab() const {
	return _tab;
}

rpl::producer<FeedState> FeedData::state() const {
	return _state.value();
}

const FeedState &FeedData::current() const {
	return _state.current();
}

void FeedData::loadMore() {
	if (_tab == Tab::Mine) {
		return;
	} else if (_tab == Tab::New) {
		if (!_serverExhausted) {
			requestServerPage(false);
		}
		return;
	}
	_local->loadMore();
}

void FeedData::refresh() {
	if (_tab == Tab::Mine) {
		requestMine();
		return;
	}
	if (_tab == Tab::New) {
		_server.clear();
		_people.clear();
		_serverExhausted = false;
		requestServerPage(true);
		return;
	}
	_local->refresh();
}

void FeedData::requestServerPage(bool refresh) {
	if (_serverLoading && !refresh) {
		return;
	}
	const auto generation = refresh ? ++_generation : _generation;
	if (!ServerUrl()) {
		_serverExhausted = true;
		return;
	}
	_serverLoading = true;
	combine();
	const auto link = Link::For(_session);
	link->start();
	link->requestFeedPage(refresh, kPageLimit, crl::guard(this, [=](
			std::optional<std::vector<PostReference>> references) {
		if (generation != _generation) {
			return;
		} else if (!references) {
			_serverLoading = false;
			_serverExhausted = true;
			combine();
			return;
		}
		Link::For(_session)->resolvePosts(*references, crl::guard(this, [=](
				std::vector<ResolvedPost> posts) {
			if (generation != _generation) {
				return;
			}
			_serverLoading = false;
			_serverExhausted = Link::For(_session)->feedExhausted();
			for (auto &post : posts) {
				if (post.person && post.info) {
					_people.push_back({ *post.person, *post.info });
				} else if (!post.ids.empty()) {
					_server.push_back(std::move(post.ids));
				}
			}
			combine();
		}));
	}));
}

void FeedData::requestMine() {
	_mine.loading = true;
	combine();
	const auto link = Link::For(_session);
	link->start();
	link->requestMine(crl::guard(this, [=](MineResult result) {
		if (result.kind != MineResult::Kind::Page) {
			_mine = FeedState{
				.loading = false,
				.exhausted = true,
				.guest = (result.kind == MineResult::Kind::Guest),
			};
			combine();
			return;
		}
		auto references = std::vector<PostReference>();
		auto activities = std::map<int32_t, PostActivity>();
		for (const auto &item : result.page.items) {
			if (const auto person = PersonPost::From(item.post)) {
				references.push_back({
					.info = ServerPostInfo{
						.postId = item.post.id,
						.authorId = item.post.author.id,
						.score = item.post.score,
					},
					.person = person,
				});
				continue;
			}
			const auto messageId = item.post.messageId();
			if (!messageId
				|| (item.post.author.handle.isEmpty()
					&& !item.post.author.tgId)) {
				continue;
			}
			references.push_back({
				.handle = item.post.author.handle,
				.channelId = item.post.author.tgId.value_or(0),
				.messageId = *messageId,
				.info = ServerPostInfo{
					.postId = item.post.id,
					.authorId = item.post.author.id,
					.score = item.post.score,
				},
			});
			activities[*messageId] = item.activity;
		}
		const auto week = result.page.week;
		Link::For(_session)->resolvePosts(references, crl::guard(this, [=](
				std::vector<ResolvedPost> posts) {
			auto state = FeedState{
				.loading = false,
				.exhausted = true,
				.week = week,
			};
			for (auto &post : posts) {
				if (post.person && post.info) {
					state.people.push_back({ *post.person, *post.info });
					continue;
				}
				for (const auto &id : post.ids) {
					const auto i = activities.find(int32_t(id.msg.bare));
					if (i != end(activities)) {
						state.activity[post.ids.front()] = i->second;
					}
				}
				state.posts.push_back(std::move(post.ids));
			}
			_mine = std::move(state);
			combine();
		}));
	}));
}

void FeedData::combine() {
	auto state = FeedState();
	if (_tab == Tab::Mine) {
		state = _mine;
	} else if (_tab == Tab::Following) {
		state = _localState;
	} else {
		// Owner Q-440: «Новое» is the server's picks alone; a channel the
		// reader is in belongs to «Подписки».
		for (const auto &post : _server) {
			const auto item = _session->data().message(post.front());
			const auto channel = item ? item->history()->peer->asChannel() : nullptr;
			if (!channel || !channel->amIn()) {
				state.posts.push_back(post);
			}
		}
		state.people = _people;
		state.loading = _serverLoading;
		state.exhausted = _serverExhausted;
	}
	state.posts.erase(ranges::remove_if(state.posts, [&](const Post &post) {
		return hidden(post);
	}), end(state.posts));
	state.people.erase(ranges::remove_if(state.people, [&](
			const PersonEntry &entry) {
		return _hiddenPeople.contains(entry.post.id);
	}), end(state.people));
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

void FeedData::setTopic(std::optional<int> topicId) {
	if (_tab != Tab::New) {
		return;
	}
	Link::For(_session)->setTopic(topicId);
	_server.clear();
	_people.clear();
	_serverExhausted = false;
	_serverLoading = false;
	requestServerPage(true);
}

void FeedData::hidePerson(const QString &postId) {
	_hiddenPeople.emplace(postId);
	saveHidden();
	combine();
}

void FeedData::loadHidden() {
	const auto stored = _session->local().readPref<QByteArray>(kHiddenPref);
	for (const auto &value : QJsonDocument::fromJson(stored).array()) {
		const auto parts = value.toString().split(':');
		if (parts.size() != 2) {
			continue;
		} else if (parts[0] == u"s"_q) {
			_hiddenPeople.emplace(parts[1]);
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
	for (const auto &id : _hiddenPeople) {
		list.push_back(u"s:"_q + id);
	}
	_session->local().writePref<QByteArray>(
		kHiddenPref,
		QJsonDocument(list).toJson(QJsonDocument::Compact));
}

} // namespace Telenok::Feed
