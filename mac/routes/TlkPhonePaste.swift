import AppKit

/// What was put into a phone field and over which of its characters. The field itself only gives its whole text after
/// the change, where a pasted number and the digits next to it are one.
public final class TlkPhonePaste {
    public struct Piece: Equatable {
        public let text: String
        /// In the text that was there.
        public let selection: NSRange
        public init(text: String, selection: NSRange) {
            self.text = text
            self.selection = selection
        }
    }

    private weak var field: NSTextField?
    private var shown = ""
    private var selection: NSRange?
    private var observer: NSObjectProtocol?

    public init(_ field: NSTextField) {
        self.field = field
        self.observer = NotificationCenter.default.addObserver(forName: NSTextView.didChangeSelectionNotification, object: nil, queue: nil) { [weak self] notification in
            guard let self, let editor = notification.object as? NSTextView, editor === self.field?.currentEditor() else { return }
            self.remember(editor)
        }
    }

    deinit {
        if let observer { NotificationCenter.default.removeObserver(observer) }
    }

    /// The app has put its own text into the field.
    public func set(_ text: String) {
        if text != self.shown { self.selection = nil }
        self.shown = text
        if let editor = self.field?.currentEditor() as? NSTextView { self.remember(editor) }
    }

    /// A paste moves the cursor too: that text is not the one shown, and the selection before it stays.
    private func remember(_ editor: NSTextView) {
        if editor.string == self.shown { self.selection = editor.selectedRange }
    }

    public func piece(in text: String) -> Piece? {
        guard let selection = self.selection else { return nil }
        let new = text as NSString, old = self.shown as NSString
        let after = old.length - NSMaxRange(selection), end = new.length - after
        guard after >= 0, end >= selection.location,
              new.substring(to: selection.location) == old.substring(to: selection.location),
              new.substring(from: end) == old.substring(from: NSMaxRange(selection)) else { return nil }
        return Piece(text: new.substring(with: NSRange(location: selection.location, length: end - selection.location)), selection: selection)
    }
}
