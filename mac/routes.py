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
    for one in ("TelenokOtherRoutes.swift", "TelenokSmallHello.swift"):
        put(one, RUST)
    false_start = "                    sec_protocol_options_set_tls_false_start_enabled(security, true)\n"
    edit(RUST + "RustStreamHost.swift",
         (false_start, false_start + "                    if #available(macOS 10.15, iOS 13.0, *), TelenokSmallHello.contains(serverName) {\n"
          "                        sec_protocol_options_set_max_tls_protocol_version(security, .TLSv12)\n                    }\n", 1))
    for one in ("TelenokAnswer.swift", "TelenokAskAgain.swift"):
        put(one, IOS + "TelegramCore/Sources/Network/")
    created = ("        self.engine = mt_engine_create(workerThreads, Unmanaged.passUnretained(self).toOpaque(), "
               "rustEngineEventCallback, rustEngineLogCallback)\n")
    edit(RUST + "RustEngineRuntime.swift",
         (created, created + "        if let engine = self.engine {\n            TelenokOtherRoutes.apply(to: engine)\n        }\n", 1))
    # Who had Telenok before the question used those servers already; a new Mac is asked.
    first = "        if isMainProcess && !isTemporary && !isReadOnly {\n            migrateWalletKeychainScopeIfNeeded("
    edit("Telegram-Mac/account/AccountManagerSetup.swift",
         (first, "        if isMainProcess && !isTemporary && !isReadOnly,\n"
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
          '    named["icon.telenokShield"] = { NSImage(named: "Icon_BotAffiliate_Shield")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokEye"] = { NSImage(named: "Icon_BotAffiliate_Eye")?.precomposed(colors.accent) }\n'
          '    named["icon.telenokHand"] = { NSImage(named: "Icon_FreezeAccount_Option1")?.precomposed(colors.accent) }\n'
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


def phone_number():
    """What people type and paste after +7, and a number with 00 or its own +: the iPhone's own rules, its file as it is."""
    for one in ("TlkPhoneEntry.swift", "TlkPhonePaste.swift"):
        put(one, "packages/PhoneInputComponents/Sources/PhoneInputComponents/")
    edit("packages/PhoneInputComponents/Sources/PhoneInputComponents/AuthPhoneInputModel.swift",
         ("    private var hasChanges = false\n", "    private var hasChanges = false\n    private var isCountryChosen = false\n", 1),
         # Until Telegram's list of countries is here no code can be called a wrong one.
         ("    public private(set) var hasResolvedCountry = false\n",
          "    private var hasLookedForCountry = false\n    public var hasResolvedCountry: Bool { hasLookedForCountry && (selected != nil || !manager.list.isEmpty) }\n", 1),
         ("        hasResolvedCountry = true\n", "        hasLookedForCountry = true\n", 1),
         ("        select(country, updateCode: true)\n        if let countryCode = selectedCode {\n            preferred",
          "        select(country, updateCode: true)\n        isCountryChosen = true\n        if let countryCode = selectedCode {\n            preferred", 1),
         ("    func codeEdited(_ text: String) ->", "    func codeEdited(_ text: String, paste: TlkPhonePaste.Piece? = nil) ->", 1),
         ("        hasChanges = true\n        code = text\n        return processCode()\n",
          "        hasChanges = true\n        let codeBefore = Self.digits(code), numberBefore = Self.digits(number)\n        code = text\n"
          "        var full: String?\n"
          "        if let paste, Self.digits(paste.text).count > Self.maxCodeLength {\n"
          "            full = TlkPhoneEntry.afterPasting(paste.text, code: codeBefore, number: numberBefore, selection: 0 ..< numberBefore.count, isCountryChosen: isCountryChosen)\n"
          "        } else if Self.digits(text).count > Self.maxCodeLength {\n"
          "            full = TlkPhoneEntry.afterPasting(text, code: \"\", number: \"\", selection: 0 ..< 0, isCountryChosen: false)\n        }\n"
          "        if let full {\n            code = \"+\" + full\n"
          "            // The whole number is here: digits left in the other field are not a part of it.\n            number = \"\"\n        }\n"
          "        return processCode()\n", 1),
         ("    func numberEdited(_ text: String, caret: Int?) ->", "    func numberEdited(_ text: String, caret: Int?, paste: TlkPhonePaste.Piece? = nil) ->", 1),
         ("        hasChanges = true\n        number = text\n        let codeDigits = Self.digits(code)\n",
          "        hasChanges = true\n        let shown = number\n        let before = Self.digits(number)\n        number = text\n        let codeDigits = Self.digits(code)\n"
          "        let typed = Self.digits(text)\n"
          "        // More than one digit at once over an empty field is a paste, and so is a number with its own + or 00 over another one; a piece stays where it was put.\n"
          "        let put = paste.flatMap { Self.digits($0.text).count > 1 ? $0 : nil }\n"
          "        let isPasted = put != nil || typed.count > 1 && (before.isEmpty || TlkPhoneEntry.namesCountry(text))\n"
          "        let full: String?\n"
          "        if let put {\n"
          "            // As on the iPhone: the pasted text alone, and which digits it stands over.\n"
          "            let place: (Int) -> Int = { Self.digits((shown as NSString).substring(to: min($0, (shown as NSString).length))).count }\n"
          "            full = TlkPhoneEntry.afterPasting(put.text, code: codeDigits, number: before, selection: place(put.selection.location) ..< place(NSMaxRange(put.selection)), isCountryChosen: isCountryChosen)\n"
          "        } else if isPasted {\n"
          "            full = TlkPhoneEntry.afterPasting(text, code: codeDigits, number: \"\", selection: 0 ..< 0, isCountryChosen: isCountryChosen)\n"
          "        } else {\n            full = TlkPhoneEntry.afterTyping(code: codeDigits, number: typed, isCountryChosen: isCountryChosen)\n        }\n"
          "        if let full, full != codeDigits + typed, manager.match(digits: full, preferred: preferredCountryIdForCode) != nil {\n"
          "            if !codeDigits.isEmpty, full.hasPrefix(codeDigits) {\n                var change = numberEdited(String(full.dropFirst(codeDigits.count)), caret: nil)\n                change.numberCaret = number.utf16.count\n                return change\n            }\n            number = \"\"\n            code = \"+\" + full\n            return processCode()\n        }\n", 1),
         # Before Telegram's list of countries is here, a digit typed took the place of the ones before it, and the list did not read them later.
         ("            let value = \"+\" + current\n", "            let value = \"+\" + (isPasted ? full ?? current : codeDigits + current)\n", 1),
         ("    public func setEntry(countryCode: Int32, number: String) {\n",
          "    func countriesCame() -> AuthPhoneInputChange? {\n        guard hasChanges, selected == nil, !manager.list.isEmpty, !Self.digits(code).isEmpty else { return nil }\n        return codeEdited(code + Self.digits(number))\n    }\n\n    public func setEntry(countryCode: Int32, number: String) {\n", 1))
    edit("packages/PhoneInputComponents/Sources/PhoneInputComponents/AuthPhoneFieldLoomControl.swift",
         ("        model.setCountries(countries)\n", "        model.setCountries(countries)\n        apply(model.countriesCame())\n", 1),
         ("    fileprivate func codeEdited(_ text: String) {\n        apply(model.codeEdited(text))\n",
          "    fileprivate func codeEdited(_ text: String, paste: TlkPhonePaste.Piece?) {\n        apply(model.codeEdited(text, paste: paste))\n", 1),
         ("    fileprivate func numberEdited(_ text: String, caret: Int?) {\n        apply(model.numberEdited(text, caret: caret))\n",
          "    fileprivate func numberEdited(_ text: String, caret: Int?, paste: TlkPhonePaste.Piece?) {\n        apply(model.numberEdited(text, caret: caret, paste: paste))\n", 1),
         ("    private let field = NSTextField()\n", "    private let field = NSTextField()\n    private lazy var paste = TlkPhonePaste(field)\n", 1),
         ("            field.stringValue = text\n        }\n", "            field.stringValue = text\n        }\n        paste.set(text)\n", 1),
         ("        let text = field.stringValue\n        switch role {\n", "        let text = field.stringValue\n        let piece = paste.piece(in: text)\n        switch role {\n", 1),
         ("            fields.codeEdited(text)\n", "            fields.codeEdited(text, paste: piece)\n", 1),
         ("            fields.numberEdited(text, caret: field.currentEditor()?.selectedRange.location)\n",
          "            fields.numberEdited(text, caret: field.currentEditor()?.selectedRange.location, paste: piece)\n", 1))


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
    phone_number()
    chats()
    settings()
