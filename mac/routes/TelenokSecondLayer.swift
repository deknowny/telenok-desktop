import Cocoa
import Localization
import LoomCore
import LoomTelegram
import LoomUI
import SwiftSignalKit
import TelegramCore
import TelegramTheme
import TGUIKit

/// The words of the sheet "Telegram не отвечает напрямую", the same as in Telenok for iPhone: no promise that it will
/// connect, nothing about being safer.
struct TelenokSecondLayerCopy {
    private let isRussian: Bool

    init() {
        isRussian = appCurrentLanguage.baseLanguageCode.hasPrefix("ru")
    }

    /// A short word stays on one line with the next one, a dash with the word before it.
    private static func bound(_ text: String) -> String {
        return text.replacingOccurrences(of: "(?<![\\p{L}])(?!их )(\\p{L}{1,2}) ", with: "$1\u{00a0}", options: [.regularExpression, .caseInsensitive])
            .replacingOccurrences(of: " —", with: "\u{00a0}—")
    }

    private func say(_ russian: String, _ english: String) -> String {
        return isRussian ? TelenokSecondLayerCopy.bound(russian) : english
    }

    private func point(_ image: String, _ title: String, _ text: String) -> Value {
        return .record(["image": .string(image), "title": .string(title), "text": .string(text)])
    }

    var noticeTitle: String { say("Telegram не отвечает", "Telegram isn't responding") }
    var noticeText: String { say("Нажмите, чтобы усилить шифрование", "Click to strengthen encryption") }
    var stillTrying: String { say("Пока не получается, пробуем дальше", "No connection yet, still trying") }

    var record: Value {
        return .record([
            "title": .string(say("Telegram не отвечает напрямую", "Telegram isn't responding directly")),
            "text": .string(say(
                "Чтобы подключиться, приложение добавит второй слой шифрования MTProxy. Для этого используется [официальная технология](about) Telegram.",
                "To connect, the app will add a second layer of encryption, MTProxy. It uses Telegram's [official technology](about).")),
            "servers": .string(say(
                "Соединение может пойти через серверы независимых провайдеров, не связанных с Telegram и Телёнком. Содержимое потока зашифровано.",
                "The connection may go through servers of independent providers not affiliated with Telegram or Telenok. The content of the stream is encrypted.")),
            "enable": .string(say("Усилить шифрование", "Strengthen Encryption")),
            "aboutTitle": .string(say("Как это работает", "How It Works")),
            "about": .list([
                point("icon.telenokLock", say("Что происходит", "What is happening"), say(
                    "Telegram не ответил напрямую, так бывает в некоторых сетях. Телёнок шифрует соединение ещё раз и ведёт его через промежуточный сервер.",
                    "Telegram didn't respond directly, which happens on some networks. Telenok encrypts the connection once more and routes it through an intermediate server.")),
                point("icon.telenokTelegram", say("Что такое MTProxy", "What MTProxy is"), say(
                    "Это технология самого Telegram, она есть и в официальном приложении.",
                    "It is Telegram's own technology, also available in the official app.")),
                point("icon.telenokLink", say("Кто держит серверы", "Who runs the servers"), say(
                    "В основном независимые провайдеры, есть и запасной сервер Телёнка. Телёнок сам находит рабочий сервер и меняет его, если тот перестал отвечать.",
                    "Mostly independent providers, with a backup server run by Telenok. Telenok finds a working server itself and switches if it stops responding.")),
                point("icon.telenokEye", say("Что видит сервер", "What the server sees"), say(
                    "То же, что и любой сайт: IP-адрес, время и объём данных. Содержимое потока для него зашифровано.",
                    "The same as any website: your IP address, the time and the amount of data. The content of the stream is encrypted for it.")),
                point("icon.telenokHand", say("Как отключить", "How to turn it off"), say("В настройках, в любой момент.", "In Settings, at any time.")),
            ]),
            "understood": .string(say("Понятно", "Got It")),
            "back": .string(say("Назад", "Back")),
            "setting": .string(say("Второй слой шифрования", "Second Layer of Encryption")),
            "settingInfo": .string(say(
                "Если Telegram не отвечает напрямую, Телёнок подключается через MTProxy. Соединение может пойти через серверы независимых провайдеров.",
                "If Telegram doesn't respond directly, Telenok connects through MTProxy. The connection may go through servers of independent providers.")),
        ])
    }
}

/// When the sheet about the second layer of encryption shows and what follows it. The engine tells how Telegram's own
/// addresses do; other servers wait for the person's word, kept once for every account. Main thread only.
public final class TelenokSecondLayer {
    /// The engine is linked to the program, not to this package.
    public struct Engine {
        let isAllowed: () -> Bool
        let setAllowed: (Bool) -> Void
        let directRoute: () -> Int32

        public init(isAllowed: @escaping () -> Bool, setAllowed: @escaping (Bool) -> Void, directRoute: @escaping () -> Int32) {
            self.isAllowed = isAllowed
            self.setAllowed = setAllowed
            self.directRoute = directRoute
        }
    }

    public struct Host {
        let window: () -> Window?
        let network: () -> Network?
        let declined: () -> Void

        /// `declined`: the sheet is gone and the person did not agree.
        public init(window: @escaping () -> Window?, network: @escaping () -> Network?, declined: @escaping () -> Void = {}) {
            self.window = window
            self.network = network
            self.declined = declined
        }
    }

    private enum Route: Int32 {
        case unknown = 0
        case refused = 1
        case silent = 2
        case answered = 3
        case noNetwork = 4
    }

    private enum Place {
        case login
        case chats
    }

    private final class Shown {
        let place: Place
        let host: Host
        weak var controller: ModalViewController?
        var agreed = false

        init(place: Place, host: Host) {
            self.place = place
            self.host = host
        }
    }

    public static let shared = TelenokSecondLayer()
    /// The key above the title is drawn by the sign-in screens.
    public static var layers: LoomHostedLayerFactory?

    /// How long the sheet waits for a connection after "Усилить шифрование".
    private static let connectionTimeout: Double = 15.0
    private static let shownOverChatsKey = "telenok.secondLayer.shownOverChats"

    private var engine: Engine?
    private var timer: Foundation.Timer?
    private var route: Route = .unknown
    private var chats: Host?
    private var login: Host?
    private var shown: Shown?
    private var closesByItself = false
    /// Nothing comes by itself sooner after the start or the end of a sleep: a slow network that works needs these seconds (the iPhone's rule).
    private static let calm: Double = 7.0
    private var openedAt = ProcessInfo.processInfo.systemUptime
    private let connectionDisposable = MetaDisposable()
    private let neededPromise = ValuePromise<Bool>(false, ignoreRepeated: true)
    private let changed = ValuePromise<Int>(0, ignoreRepeated: false)

    private init() {}

    public static func register() {
        LoomScreenRegistry.registerScreen("telenok.secondlayer", bundle: .module) { _, _ in
            return LoomScreenConfiguration(libraries: TelenokSecondLayer.shared.libraries(), layers: TelenokSecondLayer.layers)
        }
    }

    /// Telegram does not answer by itself and the person has not agreed to other servers.
    public var needed: Signal<Bool, NoError> {
        return neededPromise.get()
    }

    public func start(_ engine: Engine) {
        self.engine = engine
        // Asked for, not told: a call into the engine that costs nothing, and only until there is a consent.
        let timer = Foundation.Timer(timeInterval: 0.5, repeats: true, block: { [weak self] _ in
            self?.readRoute()
        })
        timer.tolerance = 0.1
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
        openedAt = ProcessInfo.processInfo.systemUptime
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            self?.openedAt = ProcessInfo.processInfo.systemUptime
        }
        readRoute()
    }

    /// The chats are in front, unlocked; nil when they are not.
    public func setChats(_ host: Host?) {
        chats = host
        update()
    }

    /// The person waits for a code: the sheet shows as soon as it is known that Telegram does not answer directly. The
    /// request itself stays in the engine, so the code is asked for once, by whichever route comes first.
    public func codeRequested(_ host: Host) {
        login = host
        update()
    }

    /// The answer came, or the sign-in screen went.
    public func codeAnswered() {
        login = nil
        if shown?.place == .login {
            dismiss()
        }
    }

    /// Fails with `error` when nothing comes for so long; the time the sheet is open does not count.
    public func limited<T, E>(_ seconds: Double, error: E) -> (Signal<T, E>) -> Signal<T, E> {
        return { signal in
            return Signal { subscriber in
                let source = MetaDisposable()
                var left = seconds
                let timer = SwiftSignalKit.Timer(timeout: 1.0, repeat: true, completion: { [weak self] timer in
                    if self?.shown == nil {
                        left -= 1.0
                    }
                    if left <= 0.0 {
                        timer.invalidate()
                        source.dispose()
                        subscriber.putError(error)
                    }
                }, queue: .mainQueue())
                timer.start()
                source.set((signal |> deliverOnMainQueue).start(next: { value in
                    timer.invalidate()
                    subscriber.putNext(value)
                }, error: { error in
                    timer.invalidate()
                    subscriber.putError(error)
                }, completed: {
                    timer.invalidate()
                    subscriber.putCompletion()
                }))
                return ActionDisposable {
                    timer.invalidate()
                    source.dispose()
                }
            }
        }
    }

    /// For the sheet and for Data and Storage.
    public func libraries() -> LoomLibraries {
        let libraries = LoomLibraries([LoomTelegramLibraries.telenokRoutes])
        libraries.implementSource("telenokRoutes.state") { [weak self] _, _, update in
            let disposable = (combineLatest(queue: .mainQueue(), self?.changed.get() ?? .single(0), appearanceSignal)).start(next: { [weak self] _, _ in
                update(.record([
                    "allowed": .bool(self?.engine?.isAllowed() ?? false),
                    "connecting": .bool(self?.shown?.agreed ?? false),
                    "copy": TelenokSecondLayerCopy().record,
                ]))
            })
            return { disposable.dispose() }
        }
        libraries.implementAction("telenokRoutes.agree") { [weak self] _, _ in
            self?.agree()
        }
        libraries.implementAction("telenokRoutes.setAllowed") { [weak self] args, _ in
            self?.setAllowed(args.first?.isTruthy ?? false)
        }
        return libraries
    }

    /// The notice over the chats was clicked.
    public func open() {
        show(.chats)
    }

    private var isUnreachable: Bool {
        guard let engine, !engine.isAllowed() else {
            return false
        }
        return route == .refused || route == .silent
    }

    private func setAllowed(_ allowed: Bool) {
        engine?.setAllowed(allowed)
        // What was learnt before says nothing about now.
        route = .unknown
        changed.set(0)
        update()
    }

    private func readRoute() {
        guard let engine, !engine.isAllowed() else {
            return
        }
        let route = Route(rawValue: engine.directRoute()) ?? .unknown
        // Also while the sheet has not found its window: it shows as soon as there is one.
        if route != self.route || (isUnreachable && shown == nil) {
            self.route = route
            update()
        }
    }

    private func update() {
        let isCalm = ProcessInfo.processInfo.systemUptime < openedAt + TelenokSecondLayer.calm
        // A notice that is there already stays.
        if !isUnreachable || !isCalm {
            neededPromise.set(isUnreachable)
        }
        if let shown {
            // After the consent the route says nothing more: Telegram's answer closes the sheet.
            if !shown.agreed, route == .answered || route == .noNetwork {
                dismiss()
            }
            return
        }
        guard isUnreachable, !isCalm else {
            return
        }
        if login != nil {
            show(.login)
        } else if chats != nil, !UserDefaults.standard.bool(forKey: TelenokSecondLayer.shownOverChatsKey) {
            show(.chats)
        }
    }

    private func show(_ place: Place) {
        guard shown == nil, isUnreachable, let host = place == .login ? login : chats, host.network() != nil,
              let window = host.window(), let environment = InputDataUIHooks.shared.loomEnvironment(theme) else {
            return
        }
        let shown = Shown(place: place, host: host)
        self.shown = shown
        closesByItself = false
        guard let controller = LoomScreens.controller("telenok.secondlayer", environment: environment, onClose: { [weak self] in
            self?.didClose(shown)
        }) as? ModalViewController else {
            self.shown = nil
            return
        }
        shown.controller = controller
        if place == .chats {
            UserDefaults.standard.set(true, forKey: TelenokSecondLayer.shownOverChatsKey)
        }
        showModal(with: controller, for: window)
    }

    private func agree() {
        guard let shown, !shown.agreed else {
            return
        }
        shown.agreed = true
        let host = shown.host
        setAllowed(true)
        if let network = host.network() {
            // Not the status: it says "online" as soon as a server took the connection, before a word from Telegram.
            connectionDisposable.set((telenokTelegramAnswered(network: network)
            |> deliverOnMainQueue).start(next: { [weak self] _ in
                self?.dismiss()
            }))
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + TelenokSecondLayer.connectionTimeout) { [weak self] in
            guard let self, self.shown === shown else {
                return
            }
            self.dismiss()
            if let window = host.window() {
                showModalText(for: window, text: TelenokSecondLayerCopy().stillTrying)
            }
        }
    }

    private func dismiss() {
        guard let shown else {
            return
        }
        closesByItself = true
        shown.controller?.close()
    }

    private func didClose(_ shown: Shown) {
        guard self.shown === shown else {
            return
        }
        self.shown = nil
        connectionDisposable.set(nil)
        let closesByItself = self.closesByItself
        self.closesByItself = false
        if !shown.agreed, !closesByItself, shown.place == .login {
            login = nil
            shown.host.declined()
        }
        changed.set(0)
    }
}

/// The notice over the chats: it stays until Telegram answers or the person agrees.
public enum TelenokSecondLayerNotice {
    public static var title: String { TelenokSecondLayerCopy().noticeTitle }
    public static var text: String { TelenokSecondLayerCopy().noticeText }
}
