import Cocoa
import Localization
import Postbox
import SwiftSignalKit
import TelegramContext
import TelegramCore
import TelegramUtils
import TGUIKit

/// The posts, the title of the screen, and what to do once Telegram has taken the report.
public extension AppAction where Input == ([MessageId], String, () -> Void), Output == Void {
    static var telenokFeedReport: Self { .init("telenok.feedReport") }
}

public extension AppAction where Input == PeerId, Output == Void {
    static var telenokFeedLeave: Self { .init("telenok.feedLeave") }
}

/// The posts the person put away with «Не показывать такое»: they stay out of the feed after a restart too.
enum TelenokFeedHiddenPosts {
    private static let key = "telenok.feed.hiddenPosts"
    private static let limit = 500

    static var current: Set<String> {
        return Set(UserDefaults.standard.stringArray(forKey: key) ?? [])
    }

    static func add(_ identity: String) {
        let stored = (UserDefaults.standard.stringArray(forKey: key) ?? []).filter { $0 != identity }
        UserDefaults.standard.set(Array((stored + [identity]).suffix(limit)), forKey: key)
    }
}

/// The app opens on the tab it was closed on, each account on its own. The place inside the feed is Telegram's own mark of
/// what was read.
public enum TelenokFeedTab {
    private static func key(_ peerId: PeerId) -> String {
        return "telenok.feed.open.\(peerId.toInt64())"
    }

    public static func isOpen(_ peerId: PeerId) -> Bool {
        return UserDefaults.standard.bool(forKey: key(peerId))
    }

    public static func set(_ peerId: PeerId, open: Bool) {
        if isOpen(peerId) != open {
            UserDefaults.standard.set(open, forKey: key(peerId))
        }
    }
}

/// What stands in the feed, newest first, and the lines under a post that open what is folded away.
struct TelenokFeedLayout {
    var posts: [NewsPost] = []
    var folded: [String: [NewsEmptyAction]] = [:]
}

private struct TelenokFeedStories {
    var inputs: [TelenokFeedStoryInput<Int64>] = []
    var groups: [Int: [Int]] = [:]
}

private let telenokFeedStories = Atomic<TelenokFeedStories>(value: TelenokFeedStories())

private func telenokFeedKeys(_ identities: Set<String>) -> Set<AnyHashable> {
    return Set(identities.map { AnyHashable($0) })
}

/// The feed without what the person put away, one post for a story several channels tell, and the rest of each story.
private func telenokFeedRepresentatives(_ state: NewsState, posts: [NewsPost]) -> (posts: [NewsPost], stories: [String: [NewsPost]], opened: Set<String>) {
    let visible = state.hiddenPosts.isEmpty ? posts : posts.filter { !state.hiddenPosts.contains($0.identity) }
    let inputs = visible.map { TelenokFeedStoryInput(channel: $0.peer.id.toInt64(), date: $0.timestamp, text: $0.message.text) }
    let known = telenokFeedStories.with { $0 }
    let groups: [Int: [Int]]
    if known.inputs == inputs {
        groups = known.groups
    } else {
        groups = telenokFeedStoryGroups(inputs)
        _ = telenokFeedStories.swap(TelenokFeedStories(inputs: inputs, groups: groups))
    }
    var stories: [String: [NewsPost]] = [:]
    var opened = Set<String>()
    var related = Set<Int>()
    for (index, group) in groups {
        let anchor = visible[index].identity
        var group = group
        if state.openedStories.contains(anchor) || group.contains(where: { state.openedStories.contains(visible[$0].identity) }) {
            opened.insert(anchor)
        } else {
            group.removeAll(where: { state.postsOnScreen.contains(visible[$0].identity) })
            if group.isEmpty {
                continue
            }
        }
        stories[anchor] = group.map { visible[$0] }
        related.formUnion(group)
    }
    return (visible.enumerated().compactMap { related.contains($0.offset) ? nil : $0.element }, stories, opened)
}

/// Three posts in a row from one channel, then a line that opens the rest; an opened story shows all its channels together.
func telenokFeedLayout(_ state: NewsState, posts: [NewsPost]) -> TelenokFeedLayout {
    let (representatives, stories, opened) = telenokFeedRepresentatives(state, posts: posts)
    var result = TelenokFeedLayout()
    for row in telenokFeedFoldRuns(representatives, peerId: { $0.peer.id }, key: { AnyHashable($0.identity) }, expanded: telenokFeedKeys(state.openedRuns), onScreen: telenokFeedKeys(state.postsOnScreen)) {
        switch row {
        case let .post(post):
            result.posts.append(post)
            guard let story = stories[post.identity] else {
                continue
            }
            if opened.contains(post.identity) {
                result.posts.append(contentsOf: story)
            } else {
                result.folded[post.identity, default: []].append(.openStory(posts: [post.identity] + story.map { $0.identity }))
            }
        case let .more(_, firstHidden, count):
            if let last = result.posts.last {
                result.folded[last.identity, default: []].append(.openRun(post: firstHidden.identity, count: count))
            }
        }
    }
    return result
}

extension NewsEmptyAction {
    var telenokTitle: String? {
        switch self {
        case let .openRun(_, count):
            return translate(key: "Telenok.FeedMore", []).replacingOccurrences(of: "{n}", with: String(count))
        case let .openStory(posts):
            return translate(key: "Telenok.FeedStory", []).replacingOccurrences(of: "{n}", with: String(posts.count - 1))
        default:
            return nil
        }
    }

    /// The line's own place in the list: a new post above does not make another line of it.
    var telenokStableId: String? {
        switch self {
        case let .openRun(post, _):
            return "run_" + post
        case let .openStory(posts):
            return "story_" + (posts.first ?? "")
        default:
            return nil
        }
    }
}

extension NewsFeedModel {
    func telenokOpen(_ action: NewsEmptyAction) {
        updateState { value in
            var state = value
            switch action {
            case let .openRun(post, _):
                state.openedRuns.insert(post)
                state.openedRuns = telenokOpenedRuns(state)
            case let .openStory(posts):
                state.openedStories.formUnion(posts)
            default:
                break
            }
            return state
        }
    }

    /// Every post of an opened run is remembered: it stays open when another channel's post comes between them.
    func telenokOpenedRuns(_ state: NewsState) -> Set<String> {
        let posts = telenokFeedRepresentatives(state, posts: state.added?.posts ?? []).posts
        let keys = telenokFeedOpenedRuns(posts, peerId: { $0.peer.id }, key: { AnyHashable($0.identity) }, expanded: telenokFeedKeys(state.openedRuns))
        return Set(keys.compactMap { $0.base as? String })
    }

    /// A post the person looks at is not folded away from under them.
    func telenokPostsOnScreen() -> Set<String> {
        guard isAttached else {
            return []
        }
        let list = readerList.flatMap { $0.view?.window != nil ? $0 : nil } ?? addedList.feed
        let top = list.contentInsets.top
        let viewport = NSMakeRect(0, list.documentOffset.y + top, list.frame.width, list.frame.height - top)
        var result = Set<String>()
        list.enumerateVisibleItems(with: { item in
            if let item = item as? NewsPostRowItem, list.rectOf(item: item).intersects(viewport) {
                result.insert(item.post.identity)
            }
            return true
        })
        return result
    }

    func telenokHide(_ post: NewsPost) {
        TelenokFeedHiddenPosts.add(post.identity)
        updateState { value in
            var state = value
            state.hiddenPosts.insert(post.identity)
            return state
        }
    }
}
