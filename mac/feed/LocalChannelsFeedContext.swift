import Foundation
import Postbox
import SwiftSignalKit

/// How many channels the local feed follows (the most recently active ones), and how many of each one's latest
/// posts it shows: the first window, each Load older step, and the most it ever asks for.
private let localFeedChannelLimit = 40
/// The first window is what the standalone filter judges a channel by: a smaller one would change its mind on scrolling.
private let localFeedInitialPostsPerChannel = telenokFeedProfileMessages
private let localFeedPostsPerChannelStep = 10
private let localFeedMaxPostsPerChannel = 60
/// How far back the feed reaches at least, by time: a channel whose loaded posts end inside this span loads
/// more of them, up to `localFeedMaxPostsPerChannelPerDay` per day of the span. Without it the busiest channel's 10th
/// post set the frontier, and a feed with a news agency in it reached back half an hour. Load older adds a day.
private let localFeedDay: Int32 = 86400
private let localFeedMaxPostsPerChannelPerDay = 200
private let localFeedMaxDays: Int32 = 7
/// The window the screen gets (the server feed's pages are this size too): the newest posts of the merged list,
/// grown by `localFeedOlderPage` on Load older. The rows beyond it stay merged but unlisted, so the list never holds every
/// channel's every loaded post at once.
private let localFeedWindowPage = 100
private let localFeedOlderPage = 40
/// Channel histories arrive one hole at a time: updates within this interval are merged into one window.
private let localFeedCoalesceInterval: Double = 0.4
/// The local feed's own read mark, apart from the server feed's filters (which are never negative).
let localChannelsFeedFilterId: Int32 = -1

/// One followed channel's latest posts.
private final class LocalFeedChannel {
    let disposable = MetaDisposable()
    /// Nil until its history view first arrives.
    var posts: [FeedPageMessage]?
    /// The history is still on its way: nothing of it is loaded, or only the newest message (the chat list brings it).
    var isLoading = false
    /// The view reaches the channel's first post: nothing older is left to load.
    var isExhausted = false
    /// How many posts its view asks for, whether it has answered since, and whether a part of its history is still to
    /// come from the network.
    var count = 0
    var isAsked = false
    var isWaiting = false
    /// Still waiting when a load of older posts ran out of time: the next loads do not wait for it.
    var isOverdue = false
    /// Its posts the feed leaves out (`telenokFeedHiddenPosts`): they do not read as posts on their own.
    var hidden: [MessageId: TelenokFeedHideReason] = [:]
    /// Older posts it had before its view passed them (new ones came to a full view) or was cut above them (much was
    /// missed, and that part is not loaded yet): those the feed shows stay.
    var kept: [FeedPageMessage] = []

    var older: FeedOlderChannel {
        return FeedOlderChannel(isExhausted: self.isExhausted, isAsked: self.isAsked, isWaiting: self.isWaiting, isOverdue: self.isOverdue)
    }
}

/// The Added feed built on the device, without the server's feed: the latest posts of the subscribed broadcast
/// channels (the chat list's, main and archived), merged by date, newest first. Each channel's history is a plain
/// Postbox view: its holes are filled with `messages.getHistory`, but the channel is never polled (these are the
/// chat list's channels, whose new posts arrive as the chat list's do), so 40 channels cost the server nothing
/// while the feed is open. "Older" asks every channel for more of its posts; there is never anything "newer" than
/// the window, which is live.
final class LocalChannelsFeedContextImpl {
    private let queue: Queue
    /// The chat lists' flattening and the posts' merge run here, off `queue` (the main queue).
    private let workQueue = Queue()
    private let account: Account

    private var state: AddedFeedContext.State
    private let statePromise = Promise<AddedFeedContext.State>()

    private var postsPerChannel = localFeedInitialPostsPerChannel
    /// The span the feed reaches back at least, in days, and how many posts each channel loads for it so far.
    private var days: Int32 = 1
    private var deepCounts: [PeerId: Int] = [:]
    private var windowSize = localFeedWindowPage
    private var channelIds: [PeerId] = []
    private var subscribedIds = Set<PeerId>()
    /// The main chat list or the archive is not whole yet (`FeedFirstWindowRule`).
    private var listHasHole = true
    private var channels: [PeerId: LocalFeedChannel] = [:]
    private var merged: [EngineFeedEntry] = []
    /// The load of older posts in progress: the last row before it, whether it still waits for the network, and its
    /// number (for its time limit).
    private var olderEdge: EngineFeedPosition?
    private var olderWaitsForNetwork = false
    private var olderGeneration = 0
    private var mergeGeneration = 0
    private var appliedGeneration = 0
    private var hasPendingPosts = false
    private var coalesceTimer: SwiftSignalKit.Timer?
    private var hasReadState = false
    /// The first window's wait (`FeedFirstWindowRule.timeLimit`).
    private var isOnline = false
    private var firstWindowTimer: SwiftSignalKit.Timer?
    private var isFirstWindowOverdue = false
    private var pendingReadPosition: EngineFeedPosition?
    private var readTimer: SwiftSignalKit.Timer?

    private let readStateDisposable = MetaDisposable()
    private let channelsDisposable = MetaDisposable()
    private let readWriteDisposable = MetaDisposable()
    private let modesDisposable = MetaDisposable()
    private let networkDisposable = MetaDisposable()
    /// The reader's word on channels (the post menu's «Показывать в ленте» / «Не показывать в ленте»).
    private var channelModes: [PeerId: TelenokFeedChannelMode] = TelenokFeedChannelModes.current
    /// Channels whose mode the reader changed since the last merge: only theirs of the posts shown may be left out.
    private var refiltered = Set<PeerId>()

    var stateSignal: Signal<AddedFeedContext.State, NoError> {
        return self.statePromise.get()
    }

    init(queue: Queue, account: Account) {
        self.queue = queue
        self.account = account
        self.state = AddedFeedContext.State(entries: [], hasNewer: false, hasOlder: true, readMaxPosition: nil, newestKnownPosition: nil, isLoadingInitial: true, isLoadingNewer: false, isLoadingOlder: false, hasError: false, windowGeneration: 0, windowAnchor: .readMark, windowReadMarkPosition: nil, didLoadSnapshot: false)
        self.pushState()

        self.modesDisposable.set((TelenokFeedChannelModes.signal
        |> deliverOn(queue)).start(next: { [weak self] modes in
            guard let self, modes != self.channelModes else {
                return
            }
            let previous = self.channelModes
            self.channelModes = modes
            for peerId in Set(modes.keys).union(previous.keys) where modes[peerId] != previous[peerId] {
                self.refiltered.insert(peerId)
                // Read no further back while it was hidden.
                if previous[peerId] == .hidden, let channel = self.channels[peerId], !channel.isExhausted, !channel.isAsked, !channel.isWaiting {
                    if channel.count < self.postsPerChannel {
                        self.follow(peerId: peerId, channel: channel, count: self.postsPerChannel)
                    } else {
                        self.deepenIfShort(peerId: peerId, channel: channel)
                    }
                }
            }
            self.postsUpdated()
        }))

        self.networkDisposable.set((account.networkState
        |> map { state -> Bool in
            // Updating too: the server answers then, and a long difference must not hold the outlines for good.
            switch state {
            case .online, .updating:
                return true
            default:
                return false
            }
        }
        |> distinctUntilChanged
        |> deliverOn(queue)).start(next: { [weak self] isOnline in
            guard let self else {
                return
            }
            self.isOnline = isOnline
            self.waitForFirstWindow()
            if isOnline && !self.state.isLoadingInitial {
                // The histories that did not come without a connection may come now.
                for channel in self.channels.values {
                    channel.isOverdue = false
                }
                self.mergePosts()
            }
        }))

        // The read mark first: the first window opens at it.
        let readStateKey = PostboxViewKey.cachedItem(feedReadStateEntryId(filterId: localChannelsFeedFilterId))
        self.readStateDisposable.set((account.postbox.combinedView(keys: [readStateKey])
        |> deliverOn(queue)).start(next: { [weak self] views in
            guard let self else {
                return
            }
            if let readState = (views.views[readStateKey] as? CachedItemView)?.value?.get(FeedReadState.self), let advanced = advancedFeedReadPosition(current: self.state.readMaxPosition, candidate: readState.maxPosition) {
                self.state.readMaxPosition = advanced
            }
            if !self.hasReadState {
                self.hasReadState = true
                // Nothing else is stored: the posts themselves are in the chats' own histories.
                self.state.didLoadSnapshot = true
                self.state.windowReadMarkPosition = self.state.readMaxPosition
                self.subscribeChannels()
            }
            self.pushState()
        }))
    }

    deinit {
        self.readStateDisposable.dispose()
        self.channelsDisposable.dispose()
        for channel in self.channels.values {
            channel.disposable.dispose()
        }
        self.readWriteDisposable.dispose()
        self.modesDisposable.dispose()
        self.networkDisposable.dispose()
        self.readTimer?.invalidate()
        self.coalesceTimer?.invalidate()
        self.firstWindowTimer?.invalidate()
    }

    /// Something came for the first window, or the connection changed: its time limit starts over.
    private func waitForFirstWindow() {
        self.firstWindowTimer?.invalidate()
        self.firstWindowTimer = nil
        guard self.isOnline, self.state.isLoadingInitial, !self.isFirstWindowOverdue else {
            return
        }
        let timer = SwiftSignalKit.Timer(timeout: FeedFirstWindowRule.timeLimit, repeat: false, completion: { [weak self] in
            guard let self else {
                return
            }
            self.firstWindowTimer = nil
            guard self.state.isLoadingInitial else {
                return
            }
            self.isFirstWindowOverdue = true
            for channel in self.channels.values where channel.isWaiting {
                channel.isOverdue = true
            }
            self.mergePosts()
        }, queue: self.queue)
        self.firstWindowTimer = timer
        timer.start()
    }

    private var isAtLimit: Bool {
        return self.postsPerChannel >= localFeedMaxPostsPerChannel && self.days >= localFeedMaxDays
    }

    /// The channels the feed shows: those the reader hid are neither waited for nor read further back.
    private var readChannels: [PeerId: LocalFeedChannel] {
        return self.channels.filter { self.channelModes[$0.key] != .hidden }
    }

    private var olderChannels: [FeedOlderChannel] {
        return self.readChannels.map(\.value.older)
    }

    private func pushState() {
        self.statePromise.set(.single(self.state))
    }

    /// The subscribed broadcast channels, most recently active first, from the main and archived chat lists.
    private func subscribeChannels() {
        let account = self.account
        let summaryComponents = ChatListEntrySummaryComponents()
        let groupIds: [PeerGroupId] = [.root, Namespaces.PeerGroup.archive]
        let lists: Signal<[([(ChatListIndex, PeerId)], Bool)], NoError> = combineLatest(queue: self.workQueue, groupIds.map { groupId -> Signal<([(ChatListIndex, PeerId)], Bool), NoError> in
            return account.postbox.tailChatListView(groupId: groupId, filterPredicate: nil, count: 500, summaryComponents: summaryComponents, extractCachedData: nil, accountPeerId: account.peerId)
            |> map { view, _ -> ([(ChatListIndex, PeerId)], Bool) in
                var result: [(ChatListIndex, PeerId)] = []
                var hasHole = false
                for entry in view.entries {
                    if case .HoleEntry = entry {
                        hasHole = true
                    }
                    if case let .MessageEntry(data) = entry, let channel = data.renderedPeer.peer as? TelegramChannel, case .broadcast = channel.info {
                        result.append((data.index, channel.id))
                    }
                }
                return (result, hasHole)
            }
        })
        let channels: Signal<([PeerId], Set<PeerId>, Bool), NoError> = lists
        |> map { lists -> ([PeerId], Set<PeerId>, Bool) in
            var sorted: [(ChatListIndex, PeerId)] = []
            var hasHole = false
            for (list, listHasHole) in lists {
                sorted.append(contentsOf: list)
                hasHole = hasHole || listHasHole
            }
            sorted.sort(by: { $0.0 > $1.0 })
            let ids: [PeerId] = sorted.prefix(localFeedChannelLimit).map { $0.1 }
            let all: Set<PeerId> = Set(sorted.map { $0.1 })
            return (ids, all, hasHole)
        }
        |> distinctUntilChanged(isEqual: { (lhs: ([PeerId], Set<PeerId>, Bool), rhs: ([PeerId], Set<PeerId>, Bool)) -> Bool in
            return lhs.0 == rhs.0 && lhs.1 == rhs.1 && lhs.2 == rhs.2
        })
        self.channelsDisposable.set((channels
        |> deliverOn(self.queue)).start(next: { [weak self] channelIds, subscribedIds, listHasHole in
            guard let self else {
                return
            }
            self.channelIds = channelIds
            self.subscribedIds = subscribedIds
            self.listHasHole = listHasHole
            self.updateChannelSubscriptions(resubscribe: false)
            self.waitForFirstWindow()
        }))
    }

    /// Follows each channel in `channelIds`: a channel that leaves the list is dropped and one that joins it is
    /// added, the others keep their views (a reorder changes nothing). One pushed out by more active channels stays while
    /// the feed shows its posts. A chat list with a hole (after a long time offline) does not say which channels were
    /// left, so none that is shown goes until the hole is filled. `resubscribe` re-opens every view, for a new
    /// `postsPerChannel`.
    private func updateChannelSubscriptions(resubscribe: Bool) {
        let shown = Set(self.state.entries.map(\.position.peerId))
        let ids = Set(self.channelIds).union(self.listHasHole ? shown : self.subscribedIds.intersection(shown))
        for (peerId, channel) in self.channels where !ids.contains(peerId) || resubscribe {
            channel.disposable.dispose()
            self.channels.removeValue(forKey: peerId)
        }
        for peerId in self.channelIds where self.channels[peerId] == nil {
            let channel = LocalFeedChannel()
            self.channels[peerId] = channel
            self.follow(peerId: peerId, channel: channel, count: max(self.postsPerChannel, self.deepCounts[peerId] ?? 0))
        }
        self.postsUpdated()
    }

    private func follow(peerId: PeerId, channel: LocalFeedChannel, count: Int) {
        channel.count = count
        channel.isAsked = true
        channel.disposable.set((self.channelPosts(peerId: peerId, count: count)
        |> deliverOn(self.queue)).start(next: { [weak self, weak channel] posts, isExhausted, isWaiting, hidden, isLoading in
            guard let self, let channel else {
                return
            }
            channel.isAsked = false
            if isExhausted {
                channel.kept = []
            } else {
                let oldest = posts.first?.id.id ?? Int32.max
                channel.kept = (channel.kept + (channel.posts ?? [])).filter { $0.id.id < oldest }
            }
            channel.posts = posts
            channel.isExhausted = isExhausted
            channel.isWaiting = isWaiting
            if !isWaiting {
                channel.isOverdue = false
            }
            channel.isLoading = isLoading
            channel.hidden = hidden
            if !isExhausted && !isWaiting && channel.count < self.postsPerChannel {
                // It was late while the others were asked for more.
                self.follow(peerId: peerId, channel: channel, count: self.postsPerChannel)
            } else {
                self.deepenIfShort(peerId: peerId, channel: channel)
            }
            self.postsUpdated()
            self.waitForFirstWindow()
        }))
    }

    /// A channel whose loaded posts do not reach back `days` loads more of them (keeping what it shows meanwhile).
    /// Its new posts are older than its oldest loaded one, so below the frontier: they come in under the window,
    /// never above posts already read — the merge's rule holds.
    @discardableResult
    private func deepenIfShort(peerId: PeerId, channel: LocalFeedChannel) -> Bool {
        guard !channel.isExhausted, !channel.isAsked, !channel.isWaiting, let oldest = channel.posts?.first?.timestamp else {
            return false
        }
        let count = channel.count
        let since = Int32(Date().timeIntervalSince1970) - self.days * localFeedDay
        let cap = localFeedMaxPostsPerChannelPerDay * Int(self.days)
        guard oldest > since, count < cap else {
            return false
        }
        let deeper = min(cap, max(count * 2, count + localFeedPostsPerChannelStep))
        self.deepCounts[peerId] = deeper
        self.follow(peerId: peerId, channel: channel, count: deeper)
        return true
    }

    /// Reaches further back until some channel has more to load: a day at a time, then more posts of each channel.
    /// Channels keep what they show and only those that lack posts are read again. False at the limit, and when no channel
    /// has more to give (the limits stay for those whose histories are still to come).
    private func reachFurther() -> Bool {
        guard feedOlderCanAsk(self.olderChannels) else {
            return false
        }
        while !self.isAtLimit {
            var isLoading = false
            if self.days < localFeedMaxDays {
                self.days += 1
                for (peerId, channel) in self.readChannels where self.deepenIfShort(peerId: peerId, channel: channel) {
                    isLoading = true
                }
            } else {
                self.postsPerChannel = min(localFeedMaxPostsPerChannel, self.postsPerChannel + localFeedPostsPerChannelStep)
                for (peerId, channel) in self.readChannels where !channel.isExhausted && !channel.isAsked && !channel.isWaiting && channel.count < self.postsPerChannel {
                    self.follow(peerId: peerId, channel: channel, count: self.postsPerChannel)
                    isLoading = true
                }
            }
            if isLoading {
                return true
            }
        }
        return false
    }

    /// The same, or once at the limit the loaded posts are merged again, with no edge to leave some out.
    private func reachFurtherOrMergeAll() -> Bool {
        let wasAtLimit = self.isAtLimit
        if self.reachFurther() {
            return true
        }
        guard !wasAtLimit, self.isAtLimit else {
            return false
        }
        self.mergePosts()
        return true
    }

    /// A channel's latest `count` posts, newest last, whether they reach its first post, whether some are still to come
    /// from the network, which of them the feed leaves out (worked out here, off the main queue, from the same posts), and
    /// whether nothing of its history is loaded yet.
    private func channelPosts(peerId: PeerId, count: Int) -> Signal<([FeedPageMessage], Bool, Bool, [MessageId: TelenokFeedHideReason], Bool), NoError> {
        let postbox = self.account.postbox
        return postbox.aroundMessageHistoryViewForLocation(.peer(peerId: peerId, threadId: nil), anchor: .upperBound, ignoreMessagesInTimestampRange: nil, ignoreMessageIds: Set(), count: count, fixedCombinedReadStates: nil, topTaggedMessageIdNamespaces: [Namespaces.Message.Cloud], tag: nil, appendMessagesFromTheSameGroup: false, namespaces: .not(Namespaces.Message.allNonRegular), orderStatistics: [])
        // The view comes inside a transaction: reading the texts there keeps the database locked, and iOS ends an app that
        // falls asleep with a locked file.
        |> deliverOn(self.workQueue)
        // Only the newest view counts: an older one that still waits for its transaction must not come after it.
        |> map { view, _, _ -> Signal<([FeedPageMessage], Bool, Bool, [MessageId: TelenokFeedHideReason], Bool), NoError> in
            var result: [FeedPageMessage] = []
            var filterPosts: [TelenokFeedFilterPost] = []
            // Of the newest `telenokFeedProfileMessages` messages, service ones included: the same posts at any depth.
            var judged = 0
            let firstJudged = view.entries.count - telenokFeedProfileMessages
            for (index, entry) in view.entries.enumerated() {
                let message = entry.message
                guard message.id.namespace == Namespaces.Message.Cloud else {
                    continue
                }
                // Service messages (a pinned post, a changed photo) are no posts; nor is an empty message.
                if message.media.contains(where: { $0 is TelegramMediaAction }) {
                    continue
                }
                if message.text.isEmpty && message.media.isEmpty {
                    continue
                }
                result.append(FeedPageMessage(id: message.id, timestamp: message.timestamp, groupingKey: message.groupingKey))
                filterPosts.append(telenokFeedFilterPost(message))
                if index >= firstJudged {
                    judged += 1
                }
            }
            let hidden = telenokFeedHiddenPosts(filterPosts, judgedByNewest: judged)
            // Of a channel just learned of only the newest message is stored: the chat list brings it.
            let isLoading = view.isLoading || view.isLoadingEarlier
            guard view.earlierId == nil && !view.holeEarlier else {
                return .single((result, false, view.earlierId == nil, hidden, isLoading))
            }
            // All that is stored is here. The rest may still be on its way: such a channel is waited for, yet does not
            // hold back the others' posts meanwhile.
            let oldest = view.entries.first(where: { $0.message.id.namespace == Namespaces.Message.Cloud })?.message.id.id
            return postbox.transaction { transaction -> ([FeedPageMessage], Bool, Bool, [MessageId: TelenokFeedHideReason], Bool) in
                let holes = transaction.getHoles(peerId: peerId, namespace: Namespaces.Message.Cloud)
                return (result, true, feedHistoryHasGap(holes: holes, below: oldest), hidden, isLoading)
            }
        }
        |> switchToLatest
    }

    /// The first window goes out once every channel has answered; while channel histories keep arriving, later
    /// ones are merged a few times a second at most.
    private func postsUpdated() {
        if self.channels.values.contains(where: { $0.posts == nil }) {
            return
        }
        if self.state.isLoadingInitial || self.coalesceTimer == nil {
            self.mergePosts()
            self.coalesceTimer?.invalidate()
            let timer = SwiftSignalKit.Timer(timeout: localFeedCoalesceInterval, repeat: false, completion: { [weak self] in
                guard let self else {
                    return
                }
                self.coalesceTimer = nil
                if self.hasPendingPosts {
                    self.hasPendingPosts = false
                    self.postsUpdated()
                }
            }, queue: self.queue)
            self.coalesceTimer = timer
            timer.start()
        } else {
            self.hasPendingPosts = true
        }
    }

    /// Merges the channels' posts on `workQueue`, down to the frontier: the newest of the oldest posts loaded from
    /// each channel that has older ones left. Below it a busier channel's posts are not loaded yet, so listing
    /// a quieter one's there would put them out of order (and Load older would insert rows above them). The rows shown
    /// already stay whatever the frontier becomes: a channel whose history came late puts its posts among them.
    private func mergePosts() {
        self.mergeGeneration += 1
        let generation = self.mergeGeneration
        let modes = self.channelModes
        let refiltered = self.refiltered
        let isWaiting = feedOlderIsWaiting(self.olderChannels, forNetwork: true)
        let shown = self.state.isLoadingInitial ? [] : self.state.entries
        let isAtLimit = self.isAtLimit
        let isOverdue = self.isFirstWindowOverdue
        // A channel the reader hid is out altogether; one he opened keeps every post; the others lose the posts
        // that do not read on their own. The frontier is still the loaded posts': hiding changes no order.
        var kept: [FeedPageMessage] = []
        for (peerId, channel) in self.channels where modes[peerId] != .hidden {
            kept += channel.kept
        }
        let keptPosts = kept
        let lists: [([FeedPageMessage], Bool, [MessageId: TelenokFeedHideReason])] = self.channels.compactMap { peerId, channel in
            switch modes[peerId] ?? .auto {
            case .hidden:
                return nil
            case .all:
                return (channel.posts ?? [], !channel.older.boundsFeed, [:])
            case .auto:
                return (channel.posts ?? [], !channel.older.boundsFeed, channel.hidden)
            }
        }
        self.workQueue.async { [weak self] in
            func position(_ message: FeedPageMessage) -> EngineFeedPosition {
                return EngineFeedPosition(date: message.timestamp, peerId: message.id.peerId, id: message.id.id)
            }
            var frontier: EngineFeedPosition?
            for (posts, isUnbound, _) in lists where !isUnbound {
                if let oldest = posts.map(position).min(), frontier.flatMap({ oldest <= $0 }) != true {
                    frontier = oldest
                }
            }
            // The verdict on a post changes with the posts loaded around it: one the feed shows already stays.
            let shownIds = Set(shown.flatMap(\.messageIds))
            var messages = lists.flatMap { posts, _, hidden in
                return hidden.isEmpty ? posts : posts.filter { hidden[$0.id] == nil || (shownIds.contains($0.id) && !refiltered.contains($0.id.peerId)) }
            }
            messages += keptPosts.filter { shownIds.contains($0.id) }
            // At the limit nothing more comes to lower the edge: every loaded post is shown.
            if !isAtLimit, let edge = feedLowerEdge(frontier: frontier, lastShown: shown.last?.position) {
                // An album's place is its newest message's: its other messages may lie below the edge.
                let above = messages.filter { position($0) >= edge || shownIds.contains($0.id) }
                // Nor is anything waited for once the first window's time is up: a channel whose posts are all left out
                // does not leave the feed empty while another has a post.
                if !above.isEmpty || !isOverdue {
                    messages = above
                }
            }
            let newestFirst = messages.sorted(by: { position($0) > position($1) })
            let merged = groupFeedMessages(newestFirst).sorted(by: { $0.position > $1.position })
            self?.queue.async {
                guard let self, self.mergeGeneration == generation else {
                    return
                }
                self.refiltered.subtract(refiltered)
                self.merged = merged
                self.appliedGeneration = generation
                self.applyWindow(isWaiting: isWaiting)
            }
        }
    }

    /// `isWaiting`: a channel's history was still on its way when the rows were merged.
    private func applyWindow(isWaiting: Bool) {
        let before = self.state
        if !before.isLoadingInitial, let last = before.entries.last?.position {
            // Rows that joined above push none of those shown out of the window.
            self.windowSize = max(self.windowSize, self.merged.prefix(while: { $0.position >= last }).count)
        }
        let entries = Array(self.merged.prefix(self.windowSize))
        // A channel that joined while these rows were merged has not answered yet: it counts too.
        let unread = self.readChannels.values.filter { FeedFirstWindowRule.isUnread(hasAnswered: $0.posts != nil, isLoading: $0.isLoading, isWaiting: $0.isWaiting) }.count
        // Only the first window waits: a feed that has shown its posts, or that it has none, does not go back.
        var stillLoading = self.state.isLoadingInitial && FeedFirstWindowRule.isLoading(listHasHole: self.listHasHole, unread: unread, posts: entries.count, isOverdue: self.isFirstWindowOverdue)
        if self.state.isLoadingInitial && !stillLoading && entries.isEmpty && !self.isFirstWindowOverdue {
            // Every post loaded is left out: older ones may be shown before the feed is called empty.
            stillLoading = isWaiting || feedOlderIsWaiting(self.olderChannels, forNetwork: true) || self.reachFurtherOrMergeAll()
        }
        let isFirstWindow = self.state.isLoadingInitial && !stillLoading
        self.state.entries = entries
        self.state.isLoadingInitial = stillLoading
        if self.state.isLoadingOlder {
            // A channel asked since the merge began has not been heard either, and one that answered is merged next.
            let channels = self.olderChannels
            let isWaiting = self.hasPendingPosts || (isWaiting && self.olderWaitsForNetwork) || feedOlderIsWaiting(channels, forNetwork: self.olderWaitsForNetwork)
            let newRows = self.olderEdge.map { edge in entries.reversed().prefix(while: { $0.position < edge }).count } ?? entries.count
            switch feedOlderStep(newRows: newRows, isWaiting: isWaiting, canReach: !self.isAtLimit && feedOlderCanAsk(channels)) {
            case .finish:
                self.state.isLoadingOlder = false
            case .wait:
                break
            case .further:
                self.state.isLoadingOlder = self.reachFurtherOrMergeAll()
            }
        }
        self.state.isLoadingNewer = false
        self.state.hasError = FeedFirstWindowRule.hasFailed(listHasHole: self.listHasHole, unread: unread, posts: entries.count, isLoading: stillLoading)
        self.state.hasNewer = false
        self.state.hasOlder = feedOlderHasMore(shown: entries.count, merged: self.merged.count, isAtLimit: self.isAtLimit, channels: self.olderChannels)
        self.state.newestKnownPosition = entries.first?.position
        if isFirstWindow {
            self.state.windowGeneration += 1
            self.state.windowAnchor = .readMark
            self.state.windowReadMarkPosition = self.state.readMaxPosition
        }
        if entries.isEmpty && !self.state.isLoadingInitial && !self.state.isLoadingOlder && ((!self.isAtLimit && feedOlderCanAsk(self.olderChannels)) || feedOlderIsWaiting(self.olderChannels, forNetwork: true)) {
            // The channel shown was hidden or left, one that never answers held the first window, or a history came late
            // or with a new channel and its newest posts are left out: there may be posts further back.
            self.startOlder(waitsForNetwork: true)
        } else if self.state != before {
            self.pushState()
        }
    }

    func loadInitial() {
        self.state.isLoadingOlder = false
        self.state.isLoadingInitial = true
        self.state.hasError = false
        self.pushState()
        self.postsPerChannel = localFeedInitialPostsPerChannel
        self.days = 1
        self.deepCounts = [:]
        self.windowSize = localFeedWindowPage
        self.isFirstWindowOverdue = false
        self.waitForFirstWindow()
        if self.hasReadState {
            self.updateChannelSubscriptions(resubscribe: true)
        }
    }

    /// The window is live: a pull only shows its refresh and ends.
    func loadNewer(force: Bool) {
        guard !self.state.isLoadingInitial, !self.state.isLoadingNewer else {
            return
        }
        self.state.isLoadingNewer = true
        self.pushState()
        self.queue.after(0.35, { [weak self] in
            guard let self, self.state.isLoadingNewer else {
                return
            }
            self.state.isLoadingNewer = false
            self.pushState()
        })
    }

    func loadOlder() {
        self.loadOlder(waitsForNetwork: true)
    }

    func loadOlder(waitsForNetwork: Bool) {
        guard !self.state.isLoadingInitial, !self.state.isLoadingOlder, self.state.hasOlder else {
            return
        }
        self.startOlder(waitsForNetwork: waitsForNetwork)
    }

    private func startOlder(waitsForNetwork: Bool) {
        self.olderEdge = self.state.entries.last?.position
        self.olderWaitsForNetwork = waitsForNetwork
        self.windowSize = max(self.windowSize, self.state.entries.count + localFeedOlderPage)
        self.state.isLoadingOlder = true
        self.pushState()
        self.olderGeneration += 1
        let generation = self.olderGeneration
        self.queue.after(feedOlderTimeLimit, { [weak self] in
            guard let self, self.olderGeneration == generation, self.state.isLoadingOlder, self.olderWaitsForNetwork else {
                return
            }
            // The late ones hold the feed back no longer: the load ends with the posts there are.
            for channel in self.channels.values where channel.isWaiting {
                channel.isOverdue = true
            }
            self.olderWaitsForNetwork = false
            self.mergePosts()
        })
        // What is merged already may be enough; else the channels are asked for more, all within this load.
        if self.hasPendingPosts {
            self.hasPendingPosts = false
            self.mergePosts()
        } else if self.appliedGeneration == self.mergeGeneration {
            self.applyWindow(isWaiting: false)
        }
    }

    func jumpToNewest(completion: @escaping (Bool) -> Void) {
        self.state.windowGeneration += 1
        self.state.windowAnchor = .top
        self.state.windowReadMarkPosition = nil
        self.state.hasNewer = false
        self.pushState()
        completion(true)
    }

    func revalidate() {
    }

    /// Nothing is held: the histories are the chats' own.
    func releaseRequests() {
    }

    func markRead(upTo position: EngineFeedPosition) {
        guard let advanced = advancedFeedReadPosition(current: self.state.readMaxPosition, candidate: position) else {
            return
        }
        self.state.readMaxPosition = advanced
        self.pushState()
        self.pendingReadPosition = advanced
        if self.readTimer == nil {
            let timer = SwiftSignalKit.Timer(timeout: 0.5, repeat: false, completion: { [weak self] in
                guard let self else {
                    return
                }
                self.readTimer = nil
                self.commitRead()
            }, queue: self.queue)
            self.readTimer = timer
            timer.start()
        }
    }

    func markAllRead() {
        if let position = self.state.newestKnownPosition ?? self.state.entries.first?.position {
            self.markRead(upTo: position)
        }
    }

    private func commitRead() {
        guard let position = self.pendingReadPosition else {
            return
        }
        self.pendingReadPosition = nil
        self.readWriteDisposable.set(self.account.postbox.transaction({ transaction -> Void in
            applyFeedReadState(transaction: transaction, filterId: localChannelsFeedFilterId, maxPosition: position)
        }).start())
    }
}

/// A channel message as the feed's standalone filter reads it.
private func telenokFeedFilterPost(_ message: Message) -> TelenokFeedFilterPost {
    var media: TelenokFeedPostMediaKind = .none
    if let first = message.media.first {
        if first is TelegramMediaImage {
            media = .photo
        } else if let file = first as? TelegramMediaFile {
            if file.isInstantVideo {
                media = .round
            } else if file.isAnimated {
                media = .gif
            } else if file.isVideo {
                media = .video
            } else if file.isSticker {
                media = .sticker
            } else if file.isVoice {
                media = .voice
            } else if file.isMusic {
                media = .audio
            } else {
                media = .file
            }
        } else if first is TelegramMediaWebpage {
            media = .webpage
        } else if first is TelegramMediaPoll {
            media = .poll
        } else {
            media = .other
        }
    }
    var isReplyInChannel = false
    var hasLinkEntity = false
    var hasInlineButtons = false
    var isViaBot = false
    for attribute in message.attributes {
        if let reply = attribute as? ReplyMessageAttribute {
            isReplyInChannel = reply.messageId.peerId == message.id.peerId
        } else if let entities = attribute as? TextEntitiesMessageAttribute {
            hasLinkEntity = entities.entities.contains(where: { entity in
                switch entity.type {
                case .Url, .TextUrl:
                    return true
                default:
                    return false
                }
            })
        } else if let markup = attribute as? ReplyMarkupMessageAttribute {
            hasInlineButtons = markup.rows.contains(where: { !$0.buttons.isEmpty })
        } else if attribute is InlineBotMessageAttribute {
            isViaBot = true
        }
    }
    return TelenokFeedFilterPost(id: message.id, timestamp: message.timestamp, groupingKey: message.groupingKey, text: message.text, media: media, isReplyInChannel: isReplyInChannel, hasLinkEntity: hasLinkEntity, hasInlineButtons: hasInlineButtons, isViaBot: isViaBot)
}
