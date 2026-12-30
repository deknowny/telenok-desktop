/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
// Written by .github/scripts/telenok-stock-look.py, not by hand.
#include "telenok/telenok_look.h"

#include "styles/style_chat.h"
#include "styles/style_dialogs.h"
#include "styles/style_info.h"
#include "styles/style_info_profile_actions.h"
#include "styles/style_info_profile_top_bar.h"
#include "styles/style_polls.h"
#include "styles/style_profile.h"
#include "styles/style_settings.h"
#include "styles/style_telenok_feed.h"
#include "styles/style_telenok_stock_look.h"
#include "styles/style_window.h"

#include <memory>

namespace Telenok {
namespace {

// An icon that owns its data can't be assigned, so the copy is made in its
// place. The old one stays undestroyed: other styles look at its data.
template <typename Type>
void Put(const Type &to, const Type &from) {
	std::construct_at(const_cast<Type*>(&to), from);
}

} // namespace

void PutStockMeasures() {
	Put(st::dialogsUnreadFont, st::stockDialogsUnreadFont);
	Put(st::dialogsUnreadHeight, st::stockDialogsUnreadHeight);
	Put(st::dialogsDateFont, st::stockDialogsDateFont);
	Put(st::dialogsRowHeight, st::stockDialogsRowHeight);
	Put(st::dialogsRowBgMargins, st::stockDialogsRowBgMargins);
	Put(st::dialogsRowBgRadius, st::stockDialogsRowBgRadius);
	Put(st::dialogsFilterPadding, st::stockDialogsFilterPadding);
	Put(st::defaultDialogRow, st::stockDefaultDialogRow);
	Put(st::communityRequestableListItem, st::stockCommunityRequestableListItem);
	Put(st::taggedDialogRow, st::stockTaggedDialogRow);
	Put(st::forumDialogRow, st::stockForumDialogRow);
	Put(st::taggedForumDialogRow, st::stockTaggedForumDialogRow);
	Put(st::communityInfoDialogRow, st::stockCommunityInfoDialogRow);
	Put(st::communityInfoTaggedDialogRow, st::stockCommunityInfoTaggedDialogRow);
	Put(st::communityInfoForumDialogRow, st::stockCommunityInfoForumDialogRow);
	Put(st::communityInfoTaggedForumDialogRow, st::stockCommunityInfoTaggedForumDialogRow);
	Put(st::communityInfoRequestableListItem, st::stockCommunityInfoRequestableListItem);
	Put(st::dialogRowOpenBot, st::stockDialogRowOpenBot);
	Put(st::dialogRowOpenBotRecent, st::stockDialogRowOpenBotRecent);
	Put(st::dialogsCalendar, st::stockDialogsCalendar);
	Put(st::dialogsFilter, st::stockDialogsFilter);
	Put(st::dialogsCancelSearch, st::stockDialogsCancelSearch);
	Put(st::dialogsPinnedIcon, st::stockDialogsPinnedIcon);
	Put(st::dialogsUnreadMentionMuted, st::stockDialogsUnreadMentionMuted);
	Put(st::dialogsUnreadReactionMuted, st::stockDialogsUnreadReactionMuted);
	Put(st::dialogsSponsoredButton, st::stockDialogsSponsoredButton);
	Put(st::infoLayerMediaSearch, st::stockInfoLayerMediaSearch);
	Put(st::infoTopBarSearchRow, st::stockInfoTopBarSearchRow);
	Put(st::infoTopBarHeight, st::stockInfoTopBarHeight);
	Put(st::infoTopBarBack, st::stockInfoTopBarBack);
	Put(st::infoTopBarMediaCancel, st::stockInfoTopBarMediaCancel);
	Put(st::infoTopBarClose, st::stockInfoTopBarClose);
	Put(st::infoTopBarMenu, st::stockInfoTopBarMenu);
	Put(st::infoTopBarCall, st::stockInfoTopBarCall);
	Put(st::infoTopBarQr, st::stockInfoTopBarQr);
	Put(st::infoTopBarForward, st::stockInfoTopBarForward);
	Put(st::infoTopBarArchiveStories, st::stockInfoTopBarArchiveStories);
	Put(st::infoTopBarDelete, st::stockInfoTopBarDelete);
	Put(st::infoTopBarPinStories, st::stockInfoTopBarPinStories);
	Put(st::infoTopBarSaveStories, st::stockInfoTopBarSaveStories);
	Put(st::infoTopBarSearch, st::stockInfoTopBarSearch);
	Put(st::infoTopBarUnpinStories, st::stockInfoTopBarUnpinStories);
	Put(st::infoTopBar, st::stockInfoTopBar);
	Put(st::infoLayerTopBarBack, st::stockInfoLayerTopBarBack);
	Put(st::infoLayerTopBarForward, st::stockInfoLayerTopBarForward);
	Put(st::infoLayerTopBarArchiveStories, st::stockInfoLayerTopBarArchiveStories);
	Put(st::infoLayerTopBarDelete, st::stockInfoLayerTopBarDelete);
	Put(st::infoLayerTopBarMediaCancel, st::stockInfoLayerTopBarMediaCancel);
	Put(st::infoLayerTopBarPinStories, st::stockInfoLayerTopBarPinStories);
	Put(st::infoLayerTopBarSaveStories, st::stockInfoLayerTopBarSaveStories);
	Put(st::infoLayerTopBarUnpinStories, st::stockInfoLayerTopBarUnpinStories);
	Put(st::infoLayerTopBar, st::stockInfoLayerTopBar);
	Put(st::infoProfileTopBarHeightMax, st::stockInfoProfileTopBarHeightMax);
	Put(st::infoProfileTopBarStep2, st::stockInfoProfileTopBarStep2);
	Put(st::topBarHeight, st::stockTopBarHeight);
	Put(st::topBarMenuPosition, st::stockTopBarMenuPosition);
	Put(st::topBarArrowPadding, st::stockTopBarArrowPadding);
	Put(st::topBarSearch, st::stockTopBarSearch);
	Put(st::topBarCloseChoose, st::stockTopBarCloseChoose);
	Put(st::topBarMenuToggle, st::stockTopBarMenuToggle);
	Put(st::topBarGroupCall, st::stockTopBarGroupCall);
	Put(st::topBarInfoButtonInnerSize, st::stockTopBarInfoButtonInnerSize);
	Put(st::topBarInfoButtonSize, st::stockTopBarInfoButtonSize);
	Put(st::topBarInfoButton, st::stockTopBarInfoButton);
	Put(st::topBarCommunityInfoButton, st::stockTopBarCommunityInfoButton);
	Put(st::historyAdminLogCancelSearch, st::stockHistoryAdminLogCancelSearch);
	Put(st::historyAdminLogSearchTop, st::stockHistoryAdminLogSearchTop);
	Put(st::windowFiltersMainMenu, st::stockWindowFiltersMainMenu);
	Put(st::createPollLinkUrlField, st::stockCreatePollLinkUrlField);
	Put(st::communityRequestableList, st::stockCommunityRequestableList);
	Put(st::communityInfoRequestableList, st::stockCommunityInfoRequestableList);
	Put(st::dialogsSearchFrom, st::stockDialogsSearchFrom);
	Put(st::dialogsCalendarTopBar, st::stockDialogsCalendarTopBar);
	Put(st::forumTopicRow, st::stockForumTopicRow);
	Put(st::infoTopBarKeysLegend, st::stockInfoTopBarKeysLegend);
	Put(st::infoLayerTopBarSearchRow, st::stockInfoLayerTopBarSearchRow);
	Put(st::infoProfileTopBarStep1, st::stockInfoProfileTopBarStep1);
	Put(st::infoProfileTopBarNoActionsHeightMax, st::stockInfoProfileTopBarNoActionsHeightMax);
	Put(st::historyTopBarBack, st::stockHistoryTopBarBack);
	Put(st::topBarCall, st::stockTopBarCall);
	Put(st::topBarInfo, st::stockTopBarInfo);
	Put(st::collectionEditMenuToggle, st::stockCollectionEditMenuToggle);
	Put(st::infoPersonalChannelDateLabel, st::stockInfoPersonalChannelDateLabel);
	Put(st::infoTopBarBlackBack, st::stockInfoTopBarBlackBack);
	Put(st::infoTopBarBlackClose, st::stockInfoTopBarBlackClose);
	Put(st::infoTopBarBlackMenu, st::stockInfoTopBarBlackMenu);
	Put(st::profileTopBarHeight, st::stockProfileTopBarHeight);
	Put(st::settingsPremiumTopBarBack, st::stockSettingsPremiumTopBarBack);
	Put(st::settingsPremiumTopBarClose, st::stockSettingsPremiumTopBarClose);
	Put(st::telenokHeaderHeight, st::stockTelenokHeaderHeight);
	Put(st::telenokFeedRefresh, st::stockTelenokFeedRefresh);
	Put(st::searchInChatPeerListItem, st::stockSearchInChatPeerListItem);
	Put(st::dialogsSearchFromTopBar, st::stockDialogsSearchFromTopBar);
	Put(st::infoLayerTopBarBlackBack, st::stockInfoLayerTopBarBlackBack);
	Put(st::infoTopBarBlackSearch, st::stockInfoTopBarBlackSearch);
	Put(st::infoTopBarBlackGroup, st::stockInfoTopBarBlackGroup);
	Put(st::settingsPremiumLayerTopBarBack, st::stockSettingsPremiumLayerTopBarBack);
	Put(st::searchInChatPeerList, st::stockSearchInChatPeerList);
	Put(st::infoLayerTopBarClose, st::stockInfoLayerTopBarClose);
	Put(st::settingsPremiumMoveLeft, st::stockSettingsPremiumMoveLeft);
	Put(st::infoLayerTopBarMenu, st::stockInfoLayerTopBarMenu);
	Put(st::infoLayerTopBarQr, st::stockInfoLayerTopBarQr);
	Put(st::infoLayerTopBarSearch, st::stockInfoLayerTopBarSearch);
	Put(st::infoLayerTopBarBlackClose, st::stockInfoLayerTopBarBlackClose);
	Put(st::settingsPremiumMoveRight, st::stockSettingsPremiumMoveRight);
	Put(st::infoLayerTopBarCall, st::stockInfoLayerTopBarCall);
	Put(st::infoLayerTopBarKeysLegend, st::stockInfoLayerTopBarKeysLegend);
}

} // namespace Telenok
