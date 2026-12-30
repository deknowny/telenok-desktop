#!/usr/bin/env python3
"""After routes.py: the "Share" window sends through the same engine as the program.

    share.py <checkout>

Upstream leaves its extensions on MtProtoKit. Here "Share" takes the engine (engine/split.py loads it from the program's
Frameworks), the consent the person gave in the program, and never MtProtoKit. It asks nothing itself: without the consent
it goes to Telegram's own addresses and the person's own proxy.
"""
from apply import IOS, SRC, edit

RUST = IOS + "MTProtoRustEngine/Sources/MTProtoRustEngine/"
FILE, PRODUCT = "7E1E0C5EA000000000000001", "7E1E0C5EA000000000000002"


def project():
    """The target of "Share" gets the engine's package."""
    used = "65444FEC9F6C1C634AC14116 /* MTProtoRustEngine */"
    text = (SRC / "Telegram.xcodeproj/project.pbxproj").read_text()
    if FILE in text or PRODUCT in text:
        raise SystemExit("the project has these numbers already")
    edit("Telegram.xcodeproj/project.pbxproj",
         ("/* Begin PBXBuildFile section */\n",
          "/* Begin PBXBuildFile section */\n\t\t%s /* MTProtoRustEngine in Frameworks */ = {isa = PBXBuildFile; productRef = %s /* MTProtoRustEngine */; };\n" % (FILE, PRODUCT), 1),
         ("\t\tC232EA8E1E1D07E700C4D38C /* Frameworks */ = {\n\t\t\tisa = PBXFrameworksBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n",
          "\t\tC232EA8E1E1D07E700C4D38C /* Frameworks */ = {\n\t\t\tisa = PBXFrameworksBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n"
          "\t\t\t\t%s /* MTProtoRustEngine in Frameworks */,\n" % FILE, 1),
         ("\t\t\tname = TelegramShare;\n\t\t\tpackageProductDependencies = (\n",
          "\t\t\tname = TelegramShare;\n\t\t\tpackageProductDependencies = (\n\t\t\t\t%s /* MTProtoRustEngine */,\n" % PRODUCT, 1),
         ("\t\t%s = {\n" % used,
          "\t\t%s /* MTProtoRustEngine */ = {\n\t\t\tisa = XCSwiftPackageProductDependency;\n\t\t\tproductName = MTProtoRustEngine;\n\t\t};\n\t\t%s = {\n" % (PRODUCT, used), 1))


def engine():
    edit(RUST + "RustNetworkEngine.swift",
         ("        if isAppExtension {\n            rustEngineImportantLog(\"[MTProtoRust] declined: app extension\")\n            return nil\n        }\n", "", 1))
    edit(RUST + "TelenokOtherRoutes.swift",
         ("    static func apply(to engine: OpaquePointer) {\n",
          "    /// \"Share\" may stay in memory between two uses, and the answer may have changed in the program since.\n"
          "    public static func reread() {\n        lock.lock()\n        defer { lock.unlock() }\n        if let engine {\n"
          "            mt_engine_set_other_routes_allowed(engine, isAllowed ? 1 : 0)\n        }\n    }\n\n"
          "    static func apply(to engine: OpaquePointer) {\n", 1))


def web_proxy():
    """The carrier of a WEB proxy runs only in the program, so for "Share" such a proxy is none, as on iPhone."""
    edit(IOS + "TelegramCore/Sources/Network/Network.swift",
         ("            if let effectiveActiveServer = proxySettings?.effectiveActiveServer {\n",
          "            if let effectiveActiveServer = telenokServer(proxySettings?.effectiveActiveServer, isAppExtension: Bundle.main.bundlePath.hasSuffix(\".appex\")) {\n", 1),
         ("            let initialActiveServer = proxySettings?.effectiveActiveServer\n",
          "            let initialActiveServer = telenokServer(proxySettings?.effectiveActiveServer, isAppExtension: isAppExtension)\n", 1),
         ("    func updateProxySettings(_ activeServer: ProxyServerSettings?) {\n",
          "    func updateProxySettings(_ chosenServer: ProxyServerSettings?) {\n"
          "        let activeServer = telenokServer(chosenServer, isAppExtension: self.isAppExtension)\n", 1),
         ("private func resolveNetworkEngine(",
          "private func telenokServer(_ server: ProxyServerSettings?, isAppExtension: Bool) -> ProxyServerSettings? {\n"
          "    return isAppExtension && server?.isWebProxy == true ? nil : server\n}\n\nprivate func resolveNetworkEngine(", 1))


def window():
    edit("TelegramShare/ShareViewController.swift",
         ("import LoomUI\n", "import LoomUI\nimport MTProtoRustEngine\n", 1),
         ("        let networkArguments = NetworkInitializationArguments(",
          "        TelenokOtherRoutes.reread()\n        let networkArguments = NetworkInitializationArguments(", 1),
         ("useBetaFeatures: useBetaFeatures, isICloudEnabled: false)\n",
          "useBetaFeatures: useBetaFeatures, isICloudEnabled: false, networkEngineFactory: RustNetworkEngineFactory())\n", 1))


def name():
    """In the system's menu "Share" is called as the program is, on a Russian Mac too: apply.py's InfoPlist.strings serves both."""
    edit("TelegramShare/Info.plist",
         ("\t<key>CFBundleDisplayName</key>\n\t<string>Telegram</string>\n",
          "\t<key>CFBundleDisplayName</key>\n\t<string>Telenok</string>\n\t<key>LSHasLocalizedDisplayName</key>\n\t<true/>\n", 1))
    edit("Telegram.xcodeproj/project.pbxproj",
         ("/* Begin PBXBuildFile section */\n", "/* Begin PBXBuildFile section */\n"
          "\t\t7E1E0C5EA000000000000003 /* InfoPlist.strings in Resources */ = {isa = PBXBuildFile; "
          "fileRef = 7E1E40AA0000000000000002 /* InfoPlist.strings */; };\n", 1),
         ("\t\t\t\tC299B2001F1E11AF00922882 /* Localizable.strings in Resources */,\n",
          "\t\t\t\tC299B2001F1E11AF00922882 /* Localizable.strings in Resources */,\n"
          "\t\t\t\t7E1E0C5EA000000000000003 /* InfoPlist.strings in Resources */,\n", 1))


if __name__ == "__main__":
    project()
    engine()
    web_proxy()
    window()
    name()
