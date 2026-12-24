/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok {

// «Invite a Friend» among the attachments, as on iOS: the person chooses who
// gets the words and the link. Can be hidden in the chat settings.
[[nodiscard]] bool AttachInviteShown();
void SetAttachInviteShown(bool shown);
void ChooseWhoToInvite(not_null<Window::SessionController*> controller);

} // namespace Telenok
