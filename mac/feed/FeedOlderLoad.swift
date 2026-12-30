import Foundation

/// Loading older posts of the feed built on the device. A step asks the channels for more of their
/// histories; what is stored answers at once and the rest comes from the network, so "answered" is not "loaded".

/// So many new rows are worth showing before every channel has answered.
let feedOlderEnoughRows = 20
/// A history that has not come by then is not waited for: the load goes on with the posts there are.
let feedOlderTimeLimit: Double = 8.0

/// Whether a channel's history has a part not loaded yet under its oldest stored message (nil: none is stored). A
/// history view says nothing of a gap that lies wholly below what it shows.
func feedHistoryHasGap(holes: IndexSet, below oldest: Int32?) -> Bool {
    guard let oldest else {
        return !holes.isEmpty
    }
    return oldest > 1 && holes.intersects(integersIn: 1 ..< Int(oldest))
}

/// What a load of older posts knows of a channel.
struct FeedOlderChannel {
    /// All that is stored of it is loaded.
    var isExhausted = false
    /// It was asked for more, and the device's own store has not answered yet.
    var isAsked = false
    /// A part of its history is still to come from the network.
    var isWaiting = false
    /// It was so when a load ran out of time (a closed channel's history never comes).
    var isOverdue = false

    /// Until its history comes, posts of the other channels older than its own have to wait. Not for good.
    var boundsFeed: Bool {
        return !self.isExhausted && !self.isOverdue
    }
}

/// Whether the load waits for a channel. `forNetwork`: false once its time is up, or when it may not wait at all.
func feedOlderIsWaiting(_ channels: [FeedOlderChannel], forNetwork: Bool) -> Bool {
    return channels.contains(where: { $0.isAsked || (forNetwork && $0.isWaiting && !$0.isOverdue) })
}

/// Whether some channel has more to give when asked for it.
func feedOlderCanAsk(_ channels: [FeedOlderChannel]) -> Bool {
    return channels.contains(where: { !$0.isExhausted && !$0.isAsked && !$0.isWaiting })
}

/// Whether the feed goes on below its last row. It has not ended while a channel may still answer.
func feedOlderHasMore(shown: Int, merged: Int, isAtLimit: Bool, channels: [FeedOlderChannel]) -> Bool {
    guard shown > 0 else {
        return false
    }
    return merged > shown || (!isAtLimit && feedOlderCanAsk(channels)) || feedOlderIsWaiting(channels, forNetwork: true)
}

enum FeedOlderStep: Equatable {
    case finish
    case wait
    /// Every channel answered and nothing came of it: reach further back within the same load.
    case further
}

/// `newRows`: the rows below the one that was last; `canReach`: some channel has more, within the feed's limits.
func feedOlderStep(newRows: Int, isWaiting: Bool, canReach: Bool) -> FeedOlderStep {
    if newRows >= feedOlderEnoughRows {
        return .finish
    }
    if isWaiting {
        return .wait
    }
    return newRows > 0 || !canReach ? .finish : .further
}

/// The feed's lower edge. Below `frontier` a busier channel's posts are not loaded yet; but what is on the screen
/// already, down to `lastShown`, does not go away when such a channel answers. Nil: no edge.
func feedLowerEdge<Position: Comparable>(frontier: Position?, lastShown: Position?) -> Position? {
    guard let frontier, let lastShown else {
        return frontier
    }
    return min(frontier, lastShown)
}
