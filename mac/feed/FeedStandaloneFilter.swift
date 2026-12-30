import Foundation
#if canImport(Postbox)
import Postbox
import SwiftSignalKit
#endif

// The feed's standalone filter: a post stays in
// the feed when it reads as a post on its own. Everything is worked out on the device from the channel's own loaded
// posts: nothing goes to a server, there is no model and no recommendation. The chats keep every post.
//
// The rules are one reference classifier's, one for one, so every Telenok hides the same posts: lengths count Unicode scalars (code points), lines are split on "\n", the
// patterns are the same regular expressions.

/// What a post carries besides its text, as far as the filter cares.
public enum TelenokFeedPostMediaKind: Equatable {
    case none
    case photo
    case video
    case round
    case gif
    case sticker
    case audio
    case voice
    case file
    case webpage
    case poll
    case other
}

/// One channel message as the filter reads it.
public struct TelenokFeedFilterPost: Equatable {
    public let id: MessageId
    public let timestamp: Int32
    public let groupingKey: Int64?
    public let text: String
    public let media: TelenokFeedPostMediaKind
    /// A reply to a post of the same channel (a reply to another chat's post is a quote, not a follow-up).
    public let isReplyInChannel: Bool
    public let hasLinkEntity: Bool
    public let hasInlineButtons: Bool
    public let isViaBot: Bool

    public init(id: MessageId, timestamp: Int32, groupingKey: Int64?, text: String, media: TelenokFeedPostMediaKind, isReplyInChannel: Bool, hasLinkEntity: Bool, hasInlineButtons: Bool, isViaBot: Bool) {
        self.id = id
        self.timestamp = timestamp
        self.groupingKey = groupingKey
        self.text = text
        self.media = media
        self.isReplyInChannel = isReplyInChannel
        self.hasLinkEntity = hasLinkEntity
        self.hasInlineButtons = hasInlineButtons
        self.isViaBot = isViaBot
    }
}

/// Why a post is left out of the feed.
public enum TelenokFeedHideReason: Int32, Equatable {
    /// The channel posts by machine: a button or a bot under most of its posts.
    case autoposter = 1
    /// Does not read on its own: a reply to the channel's last post, "above", "part 2", a picture after a post.
    case fragment = 2
    /// A bare link.
    case link = 3
    /// A list of headlines the channel posts as a rubric ("Главные новости к этому часу").
    case digest = 4
    /// A one-line item of a channel that posts dozens a day.
    case wire = 5
}

/// The reader's own word on a channel, over the filter (the post menu's «Показывать в ленте» / «Не показывать в ленте»).
public enum TelenokFeedChannelMode: Int32, Equatable {
    case auto = 0
    /// Every post of the channel, the filter off for it.
    case all = 1
    /// None of its posts.
    case hidden = 2
}

let telenokFeedWirePostsPerDay: Double = 30.0
let telenokFeedWireMaxChars = 160
let telenokFeedShortText = 40
let telenokFeedBareLinkChars = 25
let telenokFeedReplyMaxChars = 140
let telenokFeedTailGap: Int32 = 3600
let telenokFeedBoilerplateShare: Double = 0.4
let telenokFeedAutopostShare: Double = 0.6
/// An autoposter is told by its posts of the last 30 days before the newest one, when there are at least 8 of them:
/// a channel silent for years that came back as an autoposter kept its old posts' share.
let telenokFeedAutopostSeconds = 30 * 86400
let telenokFeedAutopostRecentPosts = 8
/// A channel is judged by this many of its newest messages, however many are loaded: with the loaded ones as the
/// measure, a deeper page turned an autoposter back into a plain channel, and its hidden posts came in above those
/// already read (1.4.4, 23.12). The feed loads at least as many at once.
public let telenokFeedProfileMessages = 30
/// Posts in a row from one channel before the rest fold into «Ещё N от канала».
public let telenokFeedRunLimit = 3

private func filterRegex(_ pattern: String) -> NSRegularExpression {
    return try! NSRegularExpression(pattern: pattern, options: [.caseInsensitive])
}

private let urlRegex = filterRegex("(https?://\\S+|t\\.me/\\S+|www\\.\\S+)")
private let digitsRegex = filterRegex("\\d+")
private let spaceRegex = filterRegex("\\s+")
private let continuationRegex = filterRegex("^(продолжение|окончание|часть\\s*\\d|ч\\.\\s*\\d|part\\s*\\d|continued)\\b")
private let linkLabelRegex = filterRegex("^\\W*(источник|source|подробнее|читать (далее|полностью)|read more|ссылка|link)\\W*$")
private let deicticRegex = filterRegex("^(выше|см\\.? выше|начало|upd|апд|update|\\+1|\\+\\+|👆|☝|⬆|↑|а теперь|вот (тут|здесь|он|она|оно|они|это|эта|этот)\\b|кстати,? (вот|тут)|ответ\\b|ответы\\b|итоги опроса|результаты опроса|above|continued|part\\s*\\d|see above)")
private let digestHeadRegex = filterRegex("(главн\\w* (новост|за)|новости к этому часу|дайджест|digest|самые интересные|публикации за|в (утреннем|вечернем) выпуске|итоги (дня|недели)|что (произошло|случилось) за|коротко о)")
private let bulletRegex = filterRegex("^(\\W{1,3}\\s?|\\d+[.)]\\s|[-–—•▪◻·›]\\s?)")

private func replacing(_ regex: NSRegularExpression, in string: String, with template: String) -> String {
    return regex.stringByReplacingMatches(in: string, options: [], range: NSRange(string.startIndex..., in: string), withTemplate: template)
}

private func matches(_ regex: NSRegularExpression, _ string: String) -> Bool {
    return regex.firstMatch(in: string, options: [], range: NSRange(string.startIndex..., in: string)) != nil
}

private func scalarCount(_ string: String) -> Int {
    return string.unicodeScalars.count
}

private func lines(_ text: String) -> [String] {
    return text.components(separatedBy: "\n").filter { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
}

/// A line as the channel's repeats are counted: links and numbers do not tell two signatures apart.
func telenokFeedNormalizedLine(_ line: String) -> String {
    var value = line.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    value = replacing(urlRegex, in: value, with: "u")
    value = replacing(digitsRegex, in: value, with: "0")
    value = replacing(spaceRegex, in: value, with: " ")
    return value
}

/// A post of the feed: an album is one, its text the captioned message's.
struct TelenokFeedFilterCard {
    let ids: [MessageId]
    let timestamp: Int32
    let text: String
    let media: TelenokFeedPostMediaKind
    let albumCount: Int
    let isReplyInChannel: Bool
    let hasLinkEntity: Bool
    let hasInlineButtons: Bool
    let isViaBot: Bool
}

func telenokFeedFilterCards(_ posts: [TelenokFeedFilterPost]) -> [TelenokFeedFilterCard] {
    var result: [TelenokFeedFilterCard] = []
    var albumIndex: [Int64: Int] = [:]
    for post in posts.sorted(by: { $0.id.id < $1.id.id }) {
        if post.text.isEmpty && post.media == .none {
            continue
        }
        if let key = post.groupingKey, let index = albumIndex[key] {
            let card = result[index]
            let takesText = card.text.isEmpty && !post.text.isEmpty
            result[index] = TelenokFeedFilterCard(ids: card.ids + [post.id], timestamp: card.timestamp, text: takesText ? post.text : card.text, media: card.media, albumCount: card.albumCount + 1, isReplyInChannel: card.isReplyInChannel, hasLinkEntity: takesText ? post.hasLinkEntity : card.hasLinkEntity, hasInlineButtons: card.hasInlineButtons, isViaBot: card.isViaBot)
            continue
        }
        if let key = post.groupingKey {
            albumIndex[key] = result.count
        }
        result.append(TelenokFeedFilterCard(ids: [post.id], timestamp: post.timestamp, text: post.text, media: post.media, albumCount: post.groupingKey == nil ? 0 : 1, isReplyInChannel: post.isReplyInChannel, hasLinkEntity: post.hasLinkEntity, hasInlineButtons: post.hasInlineButtons, isViaBot: post.isViaBot))
    }
    return result
}

/// What a channel's loaded posts say about it.
struct TelenokFeedChannelProfile {
    let boilerplate: Set<String>
    let postsPerDay: Double
    let isWire: Bool
    let isAutoposter: Bool

    init(cards: [TelenokFeedFilterCard]) {
        let count = cards.count
        var lineCounts: [String: Int] = [:]
        for card in cards {
            for line in Set(lines(card.text).map(telenokFeedNormalizedLine)) {
                lineCounts[line, default: 0] += 1
            }
        }
        let threshold = max(3.0, telenokFeedBoilerplateShare * Double(count))
        self.boilerplate = count >= 5 ? Set(lineCounts.filter { Double($0.value) >= threshold }.map(\.key)) : []
        let dates = cards.map(\.timestamp).sorted()
        if count > 1, let first = dates.first, let last = dates.last, last > first {
            self.postsPerDay = Double(count - 1) / (Double(last - first) / 86400.0)
        } else {
            self.postsPerDay = 0.0
        }
        let newest = Int(dates.last ?? 0)
        let recent = cards.filter { newest - Int($0.timestamp) <= telenokFeedAutopostSeconds }
        let judged = recent.count >= telenokFeedAutopostRecentPosts ? recent : cards
        let withButtons = judged.isEmpty ? 0.0 : Double(judged.filter(\.hasInlineButtons).count) / Double(judged.count)
        let viaBot = judged.isEmpty ? 0.0 : Double(judged.filter(\.isViaBot).count) / Double(judged.count)
        self.isWire = count >= 10 && self.postsPerDay >= telenokFeedWirePostsPerDay
        self.isAutoposter = count >= 5 && (withButtons >= telenokFeedAutopostShare || viaBot >= telenokFeedAutopostShare)
    }

    /// The post's own words: without the channel's repeated lines (signatures, "subscribe", disclaimers), link
    /// labels ("Источник") and links.
    func authorText(_ text: String) -> String {
        let own = lines(text).filter { line in
            return !self.boilerplate.contains(telenokFeedNormalizedLine(line)) && !matches(linkLabelRegex, line.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return replacing(urlRegex, in: own.joined(separator: "\n"), with: "").trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

private func isDigest(_ text: String) -> Bool {
    let all = lines(text).map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
    guard all.count >= 5, let head = all.first else {
        return false
    }
    let body = all.dropFirst()
    let bullets = body.filter { matches(bulletRegex, $0) }.count
    let short = body.filter { scalarCount($0) <= 120 }.count
    return bullets >= 4 && Double(short) >= 0.7 * Double(body.count) && matches(digestHeadRegex, head)
}

func telenokFeedVerdict(_ card: TelenokFeedFilterCard, previous: TelenokFeedFilterCard?, profile: TelenokFeedChannelProfile) -> TelenokFeedHideReason? {
    if profile.isAutoposter {
        return .autoposter
    }
    let own = profile.authorText(card.text)
    let ownCount = scalarCount(own)
    let media = card.media
    let isAlbum = card.albumCount > 1
    let isRich = isAlbum || [.video, .round, .poll, .audio, .voice].contains(media)
    if own.isEmpty {
        if [.photo, .file, .gif, .sticker, .poll].contains(media) && !isAlbum, let previous, card.timestamp - previous.timestamp <= telenokFeedTailGap {
            return .fragment
        }
        if media == .webpage || media == .none {
            return .fragment
        }
    }
    let firstLine = own.components(separatedBy: "\n").first ?? ""
    if !own.isEmpty && matches(continuationRegex, firstLine) {
        return .fragment
    }
    if !own.isEmpty && matches(deicticRegex, firstLine) && ownCount < 400 {
        return .fragment
    }
    if card.isReplyInChannel && ownCount < telenokFeedReplyMaxChars && !isRich {
        return .fragment
    }
    if media == .none && !own.isEmpty && ownCount < telenokFeedShortText {
        return .fragment
    }
    if ownCount < telenokFeedBareLinkChars && (card.hasLinkEntity || matches(urlRegex, card.text)) && (media == .none || media == .webpage) {
        return .link
    }
    if isDigest(card.text) {
        return .digest
    }
    if profile.isWire && ownCount < telenokFeedWireMaxChars && !isAlbum && media != .video && media != .round {
        return .wire
    }
    return nil
}

/// The posts of one channel the feed leaves out, by message (every message of a hidden album), from the channel's
/// loaded posts. The profile is that of the newest `sample` posts, so older pages change no verdict.
public func telenokFeedHiddenPosts(_ posts: [TelenokFeedFilterPost], judgedByNewest sample: Int = telenokFeedProfileMessages) -> [MessageId: TelenokFeedHideReason] {
    let cards = telenokFeedFilterCards(posts)
    let newest = posts.sorted(by: { $0.id.id > $1.id.id }).prefix(sample)
    let profile = TelenokFeedChannelProfile(cards: telenokFeedFilterCards(Array(newest)))
    var result: [MessageId: TelenokFeedHideReason] = [:]
    var previous: TelenokFeedFilterCard?
    for card in cards.sorted(by: { $0.timestamp < $1.timestamp }) {
        if let reason = telenokFeedVerdict(card, previous: previous, profile: profile) {
            for id in card.ids {
                result[id] = reason
            }
        }
        previous = card
    }
    return result
}

/// One row of the feed after runs are folded: a post, or «Ещё N от канала» standing for the run's rest.
public enum TelenokFeedRunRow<Post> {
    case post(Post)
    case more(peerId: PeerId, firstHidden: Post, count: Int)
}

/// Newest first: after `limit` posts in a row from one channel the rest of the run fold into one row, unless the
/// reader has opened that run (`expanded` holds the post that was its first folded one: a newer post of the channel
/// moves it further into the run, which stays open). A post in `onScreen` is not folded away from under the reader: the
/// run folds after it.
public func telenokFeedFoldRuns<Post>(_ posts: [Post], peerId: (Post) -> PeerId, key: (Post) -> AnyHashable, expanded: Set<AnyHashable>, onScreen: Set<AnyHashable> = [], limit: Int = telenokFeedRunLimit) -> [TelenokFeedRunRow<Post>] {
    var rows: [TelenokFeedRunRow<Post>] = []
    var index = 0
    while index < posts.count {
        let channel = peerId(posts[index])
        var end = index
        while end < posts.count && peerId(posts[end]) == channel {
            end += 1
        }
        let run = posts[index ..< end]
        var shown = limit
        if run.count > limit, !onScreen.isEmpty, let last = run.lastIndex(where: { onScreen.contains(key($0)) }) {
            shown = max(limit, last - index + 1)
        }
        if run.count > shown, expanded.isEmpty || !run.contains(where: { expanded.contains(key($0)) }) {
            rows.append(contentsOf: run.prefix(shown).map { .post($0) })
            rows.append(.more(peerId: channel, firstHidden: run[index + shown], count: run.count - shown))
        } else {
            rows.append(contentsOf: run.map { .post($0) })
        }
        index = end
    }
    return rows
}

/// `expanded` with every post of the runs it opens: such a run stays open when the post that opened it is hidden, and
/// both its parts do when another channel's post comes between them.
public func telenokFeedOpenedRuns<Post>(_ posts: [Post], peerId: (Post) -> PeerId, key: (Post) -> AnyHashable, expanded: Set<AnyHashable>) -> Set<AnyHashable> {
    guard !expanded.isEmpty else {
        return expanded
    }
    var result = expanded
    var index = 0
    while index < posts.count {
        let channel = peerId(posts[index])
        var end = index
        while end < posts.count && peerId(posts[end]) == channel {
            end += 1
        }
        let keys: [AnyHashable] = posts[index ..< end].map { key($0) }
        if keys.contains(where: { expanded.contains($0) }) {
            result.formUnion(keys)
        }
        index = end
    }
    return result
}

// Not in the host tests (BUILD, FeedStandaloneFilterHostTests): the rules above need no database.
#if canImport(Postbox)
/// The reader's channel modes, on the device (`telenok.feed.channels`: peer id → mode, as numbers). Shared by the accounts of the device: a channel is the same channel.
public enum TelenokFeedChannelModes {
    private static let key = "telenok.feed.channels"
    private static let promise = Promise<[PeerId: TelenokFeedChannelMode]>(TelenokFeedChannelModes.load())

    private static func load() -> [PeerId: TelenokFeedChannelMode] {
        var result: [PeerId: TelenokFeedChannelMode] = [:]
        let stored = UserDefaults.standard.dictionary(forKey: TelenokFeedChannelModes.key) as? [String: Int] ?? [:]
        for (peer, raw) in stored {
            if let value = Int64(peer), let mode = TelenokFeedChannelMode(rawValue: Int32(raw)), mode != .auto {
                result[PeerId(value)] = mode
            }
        }
        return result
    }

    public static var current: [PeerId: TelenokFeedChannelMode] {
        return TelenokFeedChannelModes.load()
    }

    public static var signal: Signal<[PeerId: TelenokFeedChannelMode], NoError> {
        return TelenokFeedChannelModes.promise.get()
    }

    public static func mode(_ peerId: PeerId) -> TelenokFeedChannelMode {
        return TelenokFeedChannelModes.load()[peerId] ?? .auto
    }

    public static func set(_ peerId: PeerId, mode: TelenokFeedChannelMode) {
        var stored = UserDefaults.standard.dictionary(forKey: TelenokFeedChannelModes.key) as? [String: Int] ?? [:]
        let key = String(peerId.toInt64())
        if mode == .auto {
            stored.removeValue(forKey: key)
        } else {
            stored[key] = Int(mode.rawValue)
        }
        UserDefaults.standard.set(stored, forKey: TelenokFeedChannelModes.key)
        TelenokFeedChannelModes.promise.set(.single(TelenokFeedChannelModes.load()))
    }
}
#endif
