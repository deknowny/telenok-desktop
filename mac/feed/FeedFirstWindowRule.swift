import Foundation

/// Whether the device-built feed is still reading the subscriptions, so an empty one is not an answer yet. Right after
/// a sign-in the chat list has not come (its view holds a hole and no channel), then the channels' histories have not:
/// until 1.4.5 the feed called both «Подпишитесь на каналы» within 0.1 s of the sign-in.
enum FeedFirstWindowRule {
    /// Online, with nothing new of the list or the histories for so long, the wait is over: the server refuses a part
    /// of them, and the outlines would stay for good. Without a connection the feed says so itself and goes on waiting.
    static let timeLimit: Double = 20.0

    /// `listHasHole`: a part of the main chat list or of the archive is not loaded, so more channels may come; `unread`: how many of the
    /// followed channels known so far are `isUnread`; `posts`: the posts to show now;
    /// `isOverdue`: `timeLimit` has passed.
    static func isLoading(listHasHole: Bool, unread: Int, posts: Int, isOverdue: Bool) -> Bool {
        return posts == 0 && !isOverdue && (listHasHole || unread > 0)
    }

    /// The wait ended, at first or later on, with a part of the list or of the histories still missing and no post to
    /// show: that is no empty feed, the reader is offered to try again. What comes later ends it.
    static func hasFailed(listHasHole: Bool, unread: Int, posts: Int, isLoading: Bool) -> Bool {
        return posts == 0 && !isLoading && (listHasHole || unread > 0)
    }

    /// A channel's history view has not answered at all, has answered that nothing is loaded yet, or a part of its history is still to
    /// come from the network (`isWaiting`: the stored posts may all be left out, and the next one shown).
    static func isUnread(hasAnswered: Bool, isLoading: Bool, isWaiting: Bool) -> Bool {
        return !hasAnswered || isLoading || isWaiting
    }
}
