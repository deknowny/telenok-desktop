# Updates of Telenok Desktop

The app asks `https://telenok.me/desktop-update/current6` (the number is of its updater, the server gives the file
`current` for any) (a few times a day and by the button in Settings), takes the
package named there, checks its signature and puts it in its own place at the next start. Telegram's address, keys and
channel of updates are not used, whatever Telegram's server says. macOS has no updates of its own yet.

- **Version.** `TelenokVersion` and `TelenokVersionStr` in `Telegram/SourceFiles/core/version.h`, raised together:
  0.1.2 is `1002`. `AppVersion` is the version of Telegram Desktop underneath and is not compared.
- **Keys.** `Telegram/Resources/update/` has the public ones: the root key and the list of the keys it has signed. The
  private keys are never on GitHub.
- **Package.** The builds leave `td-update-<win|linux>-x64-<version>.unsigned` next to the app. A check in each build
  goes the whole way of an update with keys of its own (`.github/scripts/telenok-update-check.py`).

## To publish

1. Raise the version, build both platforms, check the builds. A package stored in parts is put together first:
   `cat td-update-win-x64-1002.unsigned.part-* > td-update-win-x64-1002.unsigned`, and checked by SHA256SUMS.
2. Where the key is, for each platform, into the same folder:
   `python3 .github/scripts/telenok-update-sign.py td-update-win-x64-1002.unsigned tl-2026a.key.pem tl-2026a out`
3. Put the packages on the server first, `current` last.

## To take back

1. Put the previous `current` on the server: nobody else gets the bad version.
2. Who has it already goes only forward: build the last good code with a number above the bad one and publish it.

A lost or stolen key: a new list with a higher `manifest_version`, without the key and with it in `revoked`, signed by the
root key. It comes to the apps inside the next package.
