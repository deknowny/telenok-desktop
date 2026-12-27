# Telenok Desktop

Telenok Desktop is an **unofficial Telegram client** for Windows and Linux. It is a fork of the open-source
[Telegram Desktop](https://github.com/telegramdesktop/tdesktop), modified, and is distributed under the
**GNU General Public License, version 3, with the OpenSSL exception** (see [LICENSE](LICENSE) and [LEGAL](LEGAL)), the
same license as the original. Telenok is not affiliated with, authorized or endorsed by Telegram. Users sign in with
their own Telegram account through Telegram's public API.

## What is different from Telegram Desktop

- **Calls through a relay** (`Telegram/SourceFiles/telenok/calls`).
- Its own name, icons and texts, and a separate data folder next to Telegram Desktop's.
- Updates come from Telenok's own site, not from Telegram, and Premium and Stars are not sold in the app.

The code of a channel feed (`Telegram/SourceFiles/telenok/feed`) is here too, but it is switched off in this version.

## mthell: a separate component

The app can connect to Telegram through **mthell**, a separate library. Its source code is **closed** and is **not part
of this repository**. The app runs it as a local MTProxy inside its own process and uses it through a C ABI (`Telegram/SourceFiles/telenok/net`).
Without the library the app builds and connects with Telegram Desktop's own network code.

The app connects to Telegram directly first. If Telegram doesn't answer, the app asks the user about a second layer of
encryption, MTProxy, and only after the user agrees does it try other ways. The connection then **may go through servers
of independent providers**, not affiliated with Telegram or Telenok, or through a backup server run by Telenok. Such a
server sees the user's IP address, the time and the amount of data; the content of the stream is encrypted for it. This
can be turned off in the settings at any time.

## What the app sends to Telenok

- The app signs in at Telenok's server, `api.telenok.me`, with the user's Telegram account when there is a call or when a
  person's profile is opened: to get a relay for the call and to ask which invitation to offer. The question doesn't say
  whose profile it is.
- A call may go through Telenok's relay: the app asks the server for it, and the encrypted call then passes through it.
- The app may offer to invite the person being called. It gets the text and the rules of this offer from the server,
  sending the interface language and the app's version, and **reports usage**: that an outgoing call was started, that the
  offer was shown, which button was pressed and that the invitation was sent. The reports don't say who was called. They
  are sent signed in, so they are tied to the user's account.
- The app asks `telenok.me` for updates.
- mthell downloads a signed list of backup ways to connect from Telenok's servers and from a cloud storage. It does this
  **from the first start, before the user agrees to use them**, and refreshes it later; the ways themselves are not used until then. The request
  carries no account and no identifier of the installation.
- After the user agrees, mthell may ask for access to Telenok's gateway, with a random number that changes at every start.
  If the gateway is used, Telegram's encrypted traffic passes through it.

As with any server, the servers that get these requests see the user's IP address. The app sends no other usage statistics and
no crash reports to Telenok. On Linux, Telegram Desktop's own crash window is kept: a report is sent to Telegram Desktop's
developers only if the user presses "Send crash report".

The code of the app's own requests is in this repository (`Telegram/SourceFiles/telenok`,
`Telegram/SourceFiles/core/update_checker.cpp`). The requests of mthell are in its closed part.

## Building

Follow Telegram Desktop's instructions: [Windows](docs/building-win.md), [macOS](docs/building-mac.md),
[Linux](docs/building-linux.md).

Telenok's `api_id` and `api_hash` are not published. Get your own at <https://my.telegram.org/apps>
([how](https://core.telegram.org/api/obtaining_api_id)) and pass them as `TDESKTOP_API_ID` and `TDESKTOP_API_HASH`.
Please follow Telegram's [API terms](https://core.telegram.org/api/terms): do not call your build "Telegram" and do not
use Telegram's logo.

