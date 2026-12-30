import Foundation

public struct TelenokFeedStoryInput<Channel: Hashable>: Equatable {
    public let channel: Channel
    public let date: Int32
    public let text: String

    public init(channel: Channel, date: Int32, text: String) {
        self.channel = channel
        self.date = date
        self.text = text
    }
}

private let storySentenceEnd = try! NSRegularExpression(pattern: #"[.!?](?=\s|$)"#)
private let storyNonWord = try! NSRegularExpression(pattern: #"[^\p{L}\p{N}]+"#)
// A numbered package alone is a topic. Require the named decision, its actor and its target
// in the lead. Follow-ups about enactment, delays and newly listed parties get their own cards.
private let sanctionsApprovalPattern = try! NSRegularExpression(
    pattern: #"^(?:(?:главы мид|министры иностранных дел) (?:стран )?)?(?:ес|евросоюза?|европейский союз|европейского союза) (?:одобрили?|достигли политической договоренности по) (\d{1,3})(?: (?:й|му|го|м))? пакет[ау]? санкций против (?:россии|рф)(?: |$)"#
)

private enum TelenokFeedStoryKey: Hashable {
    case sanctionsApproval(String)
    case identicalLead(String)

    init?(_ text: String) {
        guard let line = text.prefix(512).split(whereSeparator: \.isNewline).first(where: {
            $0.contains(where: { !$0.isWhitespace })
        }) else {
            return nil
        }
        let lineText = String(line)
        let lineRange = NSRange(lineText.startIndex..., in: lineText)
        let end = storySentenceEnd.firstMatch(in: lineText, range: lineRange)
            .flatMap { Range($0.range, in: lineText)?.lowerBound } ?? lineText.endIndex
        let normalized = lineText[..<end].lowercased().replacingOccurrences(of: "ё", with: "е")
        let lead = storyNonWord.stringByReplacingMatches(in: normalized, range: NSRange(normalized.startIndex..., in: normalized), withTemplate: " ")
            .trimmingCharacters(in: .whitespaces)
        if let match = sanctionsApprovalPattern.firstMatch(in: lead, range: NSRange(lead.startIndex..., in: lead)),
           let number = Range(match.range(at: 1), in: lead) {
            self = .sanctionsApproval(String(lead[number]))
        } else if lead.count >= 48 && lead.split(separator: " ").count >= 8 {
            self = .identicalLead(lead)
        } else {
            return nil
        }
    }
}

/// Input is the visible feed, newest first. Each result key is the index of the representative;
/// its values are the indices of related posts, in feed order and from distinct other channels.
/// Compare against the representative's date so a chain of reposts cannot extend the window.
public func telenokFeedStoryGroups<Channel: Hashable>(_ posts: [TelenokFeedStoryInput<Channel>]) -> [Int: [Int]] {
    let window: Int64 = 2 * 60 * 60
    var active: [TelenokFeedStoryKey: (anchor: Int, channels: Set<Channel>)] = [:]
    var groups: [Int: [Int]] = [:]
    for (index, post) in posts.enumerated() {
        guard let key = TelenokFeedStoryKey(post.text) else {
            continue
        }
        if var group = active[key],
           abs(Int64(posts[group.anchor].date) - Int64(post.date)) <= window {
            if group.channels.insert(post.channel).inserted {
                groups[group.anchor, default: []].append(index)
                active[key] = group
            }
        } else {
            active[key] = (index, [post.channel])
        }
    }
    return groups
}
