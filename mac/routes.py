#!/usr/bin/env python3
"""After apply.py: servers other than Telegram's own wait for the person's consent.

    routes.py <checkout>

The engine is told of the consent right after it is made (engine/split.py has the two calls). While there is none and
Telegram does not answer by itself, the sheet from Telenok for iPhone asks: at sign-in, once over the chats, and from the
notice above them. The answer changes in Data and Storage. The files themselves are in routes/.
"""
import apply
from apply import HERE, IOS, SRC, edit

PANELS = "packages/InputDataUI/Sources/InputDataUI/"
RUST = IOS + "MTProtoRustEngine/Sources/MTProtoRustEngine/"


def put(name, folder):
    target = SRC / folder / name
    if target.exists():
        raise SystemExit("%s is there already" % target)
    target.write_text((HERE / "routes" / name).read_text(encoding="utf-8"), encoding="utf-8")
    print("added", folder + name)


def engine():
    put("TelenokOtherRoutes.swift", RUST)
    created = ("        self.engine = mt_engine_create(workerThreads, Unmanaged.passUnretained(self).toOpaque(), "
               "rustEngineEventCallback, rustEngineLogCallback)\n")
    edit(RUST + "RustEngineRuntime.swift",
         (created, created + "        if let engine = self.engine {\n            TelenokOtherRoutes.apply(to: engine)\n        }\n", 1))
    # Who had Telenok before the question used those servers already; a new Mac is asked.
    first = "        if isMainProcess && !isTemporary && !isReadOnly {\n            migrateWalletKeychainScopeIfNeeded("
    edit("Telegram-Mac/account/AccountManagerSetup.swift",
         (first, "        if isMainProcess && !isTemporary && !isReadOnly &&\n"
          "            let shared = UserDefaults(suiteName: \"%s.%s\"), shared.object(forKey: \"telenok.otherRoutes\") == nil {\n"
          "            shared.set(!isFreshInstallation, forKey: \"telenok.otherRoutes\")\n        }\n" % (apply.TEAM, apply.BUNDLE) + first, 1))


def sheet():
    put("TelenokSecondLayer.swift", PANELS)
    for one in ("loom", "mock.loom", "test.loom"):
        put("telenok.secondlayer." + one, PANELS + "Loom/")
    edit("packages/LoomTelegram/Sources/LoomTelegram/TelegramLibraryAccessors.swift",
         ('    public static let frozenAccount = library("frozenAccount")\n',
          '    public static let frozenAccount = library("frozenAccount")\n'
          '    public static let telenokRoutes = library("telenokRoutes")\n', 1))
    edit("packages/LoomTelegram/Sources/LoomTelegram/Resources/TelegramLibraries.json",
         ('  {\n    "name": "frozenAccount",\n',
          '  {\n    "name": "telenokRoutes",\n'
          '    "summary": "Whether Telenok may connect through servers other than Telegram\'s own.",\n'
          '    "functions": [\n'
          '      {"name": "state","kind": "source","access": "app","summary": "Watches the consent (allowed), whether the sheet waits for a connection (connecting) and the texts in the app\'s language (copy)."},\n'
          '      {"name": "agree","kind": "action","access": "app","summary": "The person agrees in the sheet: the connection is looked for through every server."},\n'
          '      {"name": "setAllowed","parameters": ["on"],"parameterTypes": ["bool"],"kind": "action","access": "app","summary": "Gives or takes back the consent in the settings."}\n'
          '    ]\n  },\n'
          '  {\n    "name": "frozenAccount",\n', 1))
    edit(PANELS + "InputDataLoomScreens.swift",
         ("    public static func register() {\n", "    public static func register() {\n        TelenokSecondLayer.register()\n", 1))
    edit("Telegram-Mac/packages-integration/hooks/LoomUIInstall.swift",
         ('    named["icon.frozenAccountViolation"] = ',
          '    named["icon.telenokLock"] = { NSImage(named: "Icon_FreezeAccount_Option2")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokLink"] = { NSImage(named: "Icon_BotAffiliate_Link")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokEye"] = { NSImage(named: "Icon_BotAffiliate_Eye")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokHand"] = { NSImage(named: "Icon_FreezeAccount_Option1")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokTelegram"] = { NSImage(named: "Icon_Option_Telegram")?.precomposed(colors.accent) }\n'
          '    named["icon.frozenAccountViolation"] = ', 1))
    made = "                let networkArguments = NetworkInitializationArguments("
    edit("Telegram-Mac/app/AppDelegate.swift",
         (made, "                TelenokSecondLayer.shared.start(.init(isAllowed: { TelenokOtherRoutes.isAllowed }, "
          "setAllowed: { TelenokOtherRoutes.setAllowed($0) }, directRoute: { TelenokOtherRoutes.directRoute }))\n" + made, 1))


def sign_in():
    edit("packages/AuthUI/Sources/AuthUI/AuthLoomScreens.swift",
         ("    public static func register() {\n", "    public static func register() {\n        TelenokSecondLayer.layers = AuthLoomMedia.layers\n", 1))
    edit("packages/AuthUI/Sources/AuthUI/AuthLoomLibrary.swift",
         ("            |> timeout(20, queue: Queue.mainQueue(), alternate: .fail(nil))\n",
          "            |> TelenokSecondLayer.shared.limited(20, error: nil)\n", 1),
         ("        self.actionDisposable.set(signal.start(next: { [weak self] result in\n            self?.modifyState(AuthSession.stateAfterSentCode)\n",
          "        telenokWaits(declined: { [weak self] in\n            self?.actionDisposable.set(nil)\n"
          "            self?.modifyState(AuthSession.stateAfterSendCodeTimeout)\n        })\n"
          "        self.actionDisposable.set(signal.start(next: { [weak self] result in\n            TelenokSecondLayer.shared.codeAnswered()\n"
          "            self?.modifyState(AuthSession.stateAfterSentCode)\n", 1),
         ("        }, error: { [weak self] error in\n            guard let self else { return }\n            if let error = error {\n",
          "        }, error: { [weak self] error in\n            TelenokSecondLayer.shared.codeAnswered()\n"
          "            guard let self else { return }\n            if let error = error {\n", 1),
         ("    private func sendCode(_ phoneNumber: String) {\n",
          "    /// The person waits for Telegram: the sheet about other servers may show over this screen.\n"
          "    private func telenokWaits(declined: @escaping () -> Void = {}) {\n"
          "        TelenokSecondLayer.shared.codeRequested(.init(window: { [weak self] in\n            self?.resolveWindow(nil)\n"
          "        }, network: { [weak self] in\n            self?.account.network\n        }, declined: declined))\n    }\n\n"
          "    private func sendCode(_ phoneNumber: String) {\n", 1),
         # The QR code comes from Telegram too, and it is the first screen: the sheet comes to it by itself once.
         ("            } else {\n                step = .token\n                self.token?.session.update(nil, cancel: { [weak self] in\n",
          "            } else {\n                step = .token\n                if !telenokAskedAtCode {\n                    telenokAskedAtCode = true\n"
          "                    telenokWaits()\n                }\n                self.token?.session.update(nil, cancel: { [weak self] in\n", 1),
         ("    private var currentStep: Step?\n", "    private var currentStep: Step?\n    private var telenokAskedAtCode = false\n", 1),
         ("takeToken: { [weak self] in\n", "takeToken: { [weak self] in\n                    self?.telenokWaits()\n", 1),
         ("                case let .displayToken(token):\n                    step = .token\n",
          "                case let .displayToken(token):\n                    TelenokSecondLayer.shared.codeAnswered()\n                    step = .token\n", 1),
         ("                    self?.modifyState { current in\n                        var current = current\n"
          "                        current.tokenAvailable = false\n                        current.tokenResult = nil\n",
          "                    TelenokSecondLayer.shared.codeAnswered()\n"
          "                    self?.modifyState { current in\n                        var current = current\n"
          "                        current.tokenAvailable = false\n                        current.tokenResult = nil\n", 1),
         ("        passkeyDisposable.dispose()\n        stepRequestDisposable.dispose()\n    }\n\n    private func installLibraries() {\n",
          "        passkeyDisposable.dispose()\n        stepRequestDisposable.dispose()\n        TelenokSecondLayer.shared.codeAnswered()\n    }\n\n"
          "    private func installLibraries() {\n", 1))


def chats():
    edit("packages/ChatListUI/Sources/ChatListUI/ChatListController.swift",
         ("        let suggestions = combineLatest(context.engine.notices.getServerProvidedSuggestions(), ",
          "        let suggestions = combineLatest(TelenokSecondLayer.shared.needed, context.engine.notices.getServerProvidedSuggestions(), ", 1),
         ("            let (suggestions, crashReportCard, aiAssistant, aiChats) = suggestionsAndCrashReport\n",
          "            let (telenokNeeded, suggestions, crashReportCard, aiAssistant, aiChats) = suggestionsAndCrashReport\n", 1),
         # One place for such a card: nothing else in it can be opened while Telegram does not answer.
         ("            var auction: UIChatListEntry.ChatListAuctionInfo? = nil\n",
          "            if telenokNeeded, state.mode == .plain, state.splitState != .minimisize, state.forumPeer == nil {\n"
          "                additionItems.removeAll(where: { entry in\n                    if case .custom = entry {\n"
          "                        return true\n                    }\n                    return false\n                })\n"
          "                additionItems.append(.custom(TelenokSecondLayerAction()))\n            }\n\n"
          "            var auction: UIChatListEntry.ChatListAuctionInfo? = nil\n", 1),
         ("struct UICrashReportAction : UIChatListTextAction {\n",
          "struct TelenokSecondLayerAction : UIChatListTextAction {\n"
          "    let text: NSAttributedString = .initialize(string: TelenokSecondLayerNotice.title, color: theme.colors.text, font: .medium(.text))\n"
          "    let info: NSAttributedString = .initialize(string: TelenokSecondLayerNotice.text, color: theme.colors.grayText, font: .normal(.text))\n"
          "    let icon: CGImage? = NSImage(named: \"Icon_FreezeAccount_Option2\")?.precomposed(theme.colors.accent)\n"
          "    let canDismiss: Bool = false\n\n"
          "    func action() {\n        TelenokSecondLayer.shared.open()\n    }\n\n"
          "    func dismiss() {\n    }\n\n"
          "    func isEqual(_ rhs: any UIChatListTextAction) -> Bool {\n"
          "        return (rhs as? TelenokSecondLayerAction)?.text == text\n    }\n}\n\n"
          "struct UICrashReportAction : UIChatListTextAction {\n", 1),
         ("    private let suggestAutoarchiveDisposable = MetaDisposable()\n",
          "    private let suggestAutoarchiveDisposable = MetaDisposable()\n    private let telenokRoutesDisposable = MetaDisposable()\n", 1),
         ("        self.suggestAutoarchiveDisposable.set(combineLatest(queue: .mainQueue(), isLocked, context.isKeyWindow, ",
          "        if mode == .plain {\n"
          "            let context = self.context\n"
          "            self.telenokRoutesDisposable.set(combineLatest(queue: .mainQueue(), isLocked, context.isKeyWindow).start(next: { [weak context] locked, isKeyWindow in\n"
          "                TelenokSecondLayer.shared.setChats(locked || !isKeyWindow ? nil : .init(window: {\n                    context?.window\n"
          "                }, network: {\n                    context?.account.network\n                }))\n            }))\n        }\n\n"
          "        self.suggestAutoarchiveDisposable.set(combineLatest(queue: .mainQueue(), isLocked, context.isKeyWindow, ", 1),
         ("        suggestAutoarchiveDisposable.dispose()\n",
          "        suggestAutoarchiveDisposable.dispose()\n        telenokRoutesDisposable.dispose()\n", 1))


def settings():
    edit("packages/DataUsageUI/Sources/DataUsageUI/DataAndStorageLoomLibrary.swift",
         ("        return libraries.merged(with: SpeechSettingsLoomLibrary.make(context: context))\n",
          "        return libraries.merged(with: SpeechSettingsLoomLibrary.make(context: context)).merged(with: TelenokSecondLayer.shared.libraries())\n", 1))
    edit("packages/DataUsageUI/Sources/DataUsageUI/Loom/settings.data_storage.loom",
         ("import dataStorage\n", "import dataStorage\nimport telenokRoutes\n", 1),
         ("state focus = \"\"\n",
          "state focus = \"\"\nstate routes = [\"allowed\": false, \"connecting\": false, \"copy\": [\"setting\": \"\", \"settingInfo\": \"\"]] from telenokRoutes.state()\n", 1),
         ("            }.onTap { dataStorage.open(\"proxy\") }\n        }\n",
          "            }.onTap { dataStorage.open(\"proxy\") }\n        }\n        SectionGap()\n"
          "        Card { SwitchRow(title: routes.copy.setting, on: routes.allowed, id: \"secondLayer\").onTap { telenokRoutes.setAllowed(!routes.allowed) } }\n"
          "        TableFooter(text: routes.copy.settingInfo)\n", 1))


if __name__ == "__main__":
    engine()
    sheet()
    sign_in()
    chats()
    settings()
