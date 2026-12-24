/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#include "telenok/feed/telenok_feed_data.h"

#include "base/unixtime.h"
#include "data/data_channel.h"
#include "data/data_document.h"
#include "data/data_media_types.h"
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
#include <QtCore/QJsonObject>

namespace Telenok::Feed {
namespace {

constexpr auto kDay = TimeId(86400);
constexpr auto kRequestsAtOnce = 10;
// The first request brings what a channel is judged by.
constexpr auto kPostsPerRequest = kProfileMessages;
constexpr auto kMaxPostsPerRequest = 100;
constexpr auto kMaxPostsPerChannel = 1400;
constexpr auto kMaxChannels = 200;
constexpr auto kHiddenLimit = 1000;
constexpr auto kHiddenPref = "telenok_feed_hidden";
constexpr auto kModesPref = "telenok_feed_channels";

[[nodiscard]] std::map<not_null<Main::Session*>, std::weak_ptr<Subscriptions>> &All() {
	static auto result = std::map<
		not_null<Main::Session*>,
		std::weak_ptr<Subscriptions>>();
	return result;
}

[[nodiscard]] StandaloneMedia MediaOf(not_null<HistoryItem*> item) {
	using Media = StandaloneMedia;
	const auto media = item->media();
	if (!media) {
		return Media::None;
	} else if (media->webpage()) {
		return Media::WebPage;
	} else if (media->poll()) {
		return Media::Poll;
	} else if (media->photo()) {
		return Media::Photo;
	}
	const auto document = media->document();
	if (!document) {
		return Media::Other;
	} else if (document->sticker()) {
		return Media::Sticker;
	} else if (document->isVideoMessage()) {
		return Media::Round;
	} else if (document->isVoiceMessage()) {
		return Media::Voice;
	} else if (document->isAnimation()) {
		return Media::Gif;
	} else if (document->isVideoFile()) {
		return Media::Video;
	} else if (document->isSong()) {
		return Media::Audio;
	}
	return Media::File;
}

[[nodiscard]] StandalonePost StandaloneFromItem(not_null<HistoryItem*> item) {
	const auto &text = item->originalText();
	const auto reply = item->replyTo().messageId;
	return {
		.id = item->id.bare,
		.date = item->date(),
		.groupedId = item->groupId().value,
		.text = text.text,
		.media = MediaOf(item),
		.replyInChannel = reply.msg && (reply.peer == item->history()->peer->id),
		.linkEntity = ranges::any_of(text.entities, [](const auto &entity) {
			return (entity.type() == EntityType::Url)
				|| (entity.type() == EntityType::CustomUrl);
		}),
		.buttons = (item->inlineReplyMarkup() != nullptr),
		.viaBot = (item->viaBot() != nullptr),
	};
}

// The channel's messages loaded by its chat, newest first.
[[nodiscard]] std::vector<MsgId> LoadedPosts(
		not_null<ChannelData*> channel,
		int limit) {
	auto result = std::vector<MsgId>();
	const auto history = channel->owner().history(channel);
	for (auto i = history->blocks.rbegin(); i != history->blocks.rend(); ++i) {
		const auto &messages = (*i)->messages;
		for (auto j = messages.rbegin(); j != messages.rend(); ++j) {
			if (int(result.size()) >= limit) {
				return result;
			}
			result.push_back((*j)->data()->id);
		}
	}
	return result;
}

} // namespace

Subscriptions::Subscriptions(not_null<Main::Session*> session)
: _session(session)
, _api(&session->mtp()) {
	loadModes();
}

std::shared_ptr<Subscriptions> Subscriptions::For(
		not_null<Main::Session*> session) {
	auto &all = All();
	auto i = all.find(session);
	if (i == end(all)) {
		// Once for a session: its entry outlives the object, which is created
		// again for every channel's menu while no feed holds it.
		i = all.emplace(session, std::weak_ptr<Subscriptions>()).first;
		session->lifetime().add([=] {
			All().erase(session);
		});
	} else if (const auto existing = i->second.lock()) {
		return existing;
	}
	auto result = std::make_shared<Subscriptions>(session);
	i->second = result;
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
	_sources.clear();
	_queue.clear();
	_pending = 0;
	_depth = 0;
	loadMore();
}

void Subscriptions::loadMore() {
	if (_pending || !_queue.empty()) {
		return;
	}
	if (!_depth) {
		for (const auto channel : FollowedChannels(_session, kMaxChannels)) {
			_sources.push_back({ .channel = channel });
		}
		_depth = base::unixtime::now() - kDay;
	} else if (const auto from = frontier()) {
		_depth = std::min(_depth, from) - kDay;
	}
	for (auto i = 0; i != int(_sources.size()); ++i) {
		if (needsMore(_sources[i])) {
			_queue.push_back(i);
		}
	}
	sendRequests();
	push();
}

bool Subscriptions::needsMore(const Source &source) const {
	return !source.exhausted && (!source.oldest || source.oldest > _depth);
}

// Posts older than this wait: a channel that holds some may have newer ones
// it has not read. Zero when every channel is read to its end.
TimeId Subscriptions::frontier() const {
	auto result = TimeId();
	for (const auto &source : _sources) {
		if (!source.exhausted) {
			result = std::max(result, source.oldest
				? source.oldest
				: source.channel->owner().history(
					source.channel)->chatListTimeId());
		}
	}
	return result;
}

void Subscriptions::sendRequests() {
	while (_pending < kRequestsAtOnce && !_queue.empty()) {
		const auto index = _queue.front();
		_queue.pop_front();
		++_pending;
		request(index);
	}
}

void Subscriptions::request(int index) {
	const auto &source = _sources[index];
	const auto channel = source.channel;
	// A frequent channel is read in growing pages, so a day of a news agency
	// takes a few requests.
	const auto limit = std::clamp(
		int(source.posts.size()),
		kPostsPerRequest,
		kMaxPostsPerRequest);
	_api.request(MTPmessages_GetHistory(
		channel->input(),
		MTP_int(int(source.offset)), // offset_id
		MTP_int(0), // offset_date
		MTP_int(0), // add_offset
		MTP_int(limit),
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
		received(index, ids, int(ids.size()) < limit);
	}).fail([=] {
		// What is loaded already, when nothing was read before.
		received(
			index,
			(_sources[index].offset
				? std::vector<MsgId>()
				: LoadedPosts(channel, kPostsPerRequest)),
			true);
	}).send();
}

void Subscriptions::received(
		int index,
		const std::vector<MsgId> &ids,
		bool last) {
	auto &source = _sources[index];
	auto bare = std::vector<int64>();
	bare.reserve(ids.size());
	for (const auto id : ids) {
		if (IsServerMsgId(id)) {
			bare.push_back(id.bare);
		}
	}
	const auto page = ReadHistoryPage(source.offset, bare, last);
	source.offset = page.offset;
	for (const auto id : page.ids) {
		const auto item = _session->data().message(
			source.channel->id,
			MsgId(id));
		if (!item || !item->isRegular()) {
			continue;
		}
		source.oldest = item->date();
		const auto judged = (source.read++ < kProfileMessages);
		if (!item->isService()) {
			source.judged += judged ? 1 : 0;
			source.posts.push_back(StandaloneFromItem(item));
		}
	}
	source.exhausted = page.exhausted
		|| (int(source.posts.size()) >= kMaxPostsPerChannel);
	source.hidden = StandaloneHidden(source.posts, source.judged);
	--_pending;
	if (needsMore(source)) {
		_queue.push_front(index);
	}
	sendRequests();
	push();
}

void Subscriptions::push() {
	const auto loading = (_pending > 0) || !_queue.empty();
	if (_refreshing) {
		if (loading) {
			auto state = _state.current();
			state.loading = true;
			_state = std::move(state);
			return;
		}
		_refreshing = false;
	}
	const auto from = frontier();
	auto dated = std::vector<std::pair<int64, Post>>();
	for (const auto &source : _sources) {
		const auto mode = this->mode(source.channel);
		if (mode == ChannelMode::Hidden) {
			continue;
		}
		auto group = uint64();
		for (const auto &post : source.posts) {
			if (post.date < from) {
				break;
			} else if (mode == ChannelMode::Auto
				&& source.hidden.contains(post.id)) {
				group = 0;
				continue;
			}
			const auto id = FullMsgId(source.channel->id, MsgId(post.id));
			if (post.groupedId && post.groupedId == group) {
				auto &ids = dated.back().second;
				ids.insert(begin(ids), id);
				continue;
			}
			group = post.groupedId;
			dated.emplace_back(post.date, Post{ id });
		}
	}
	ranges::stable_sort(
		dated,
		ranges::greater(),
		&std::pair<int64, Post>::first);
	auto posts = std::vector<Post>();
	posts.reserve(dated.size());
	for (auto &[date, post] : dated) {
		posts.push_back(std::move(post));
	}
	_state = FeedState{
		.posts = std::move(posts),
		.loading = loading,
		.exhausted = !loading && !from,
	};
}

ChannelMode Subscriptions::mode(not_null<ChannelData*> channel) const {
	const auto i = _modes.find(channel->id);
	return (i != end(_modes)) ? i->second : ChannelMode::Auto;
}

void Subscriptions::setMode(
		not_null<ChannelData*> channel,
		ChannelMode mode) {
	if (mode == ChannelMode::Auto) {
		_modes.remove(channel->id);
	} else {
		_modes[channel->id] = mode;
	}
	saveModes();
	if (_started) {
		push();
	}
}

void Subscriptions::loadModes() {
	const auto stored = _session->local().readPref<QByteArray>(kModesPref);
	const auto object = QJsonDocument::fromJson(stored).object();
	for (auto i = object.begin(); i != object.end(); ++i) {
		if (const auto id = i.key().toULongLong(); id && i.value().isBool()) {
			_modes.emplace(
				PeerId(PeerIdHelper(id)),
				i.value().toBool() ? ChannelMode::All : ChannelMode::Hidden);
		}
	}
}

void Subscriptions::saveModes() {
	auto object = QJsonObject();
	for (const auto &[id, mode] : _modes) {
		object.insert(QString::number(id.value), (mode == ChannelMode::All));
	}
	_session->local().writePref<QByteArray>(
		kModesPref,
		QJsonDocument(object).toJson(QJsonDocument::Compact));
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
