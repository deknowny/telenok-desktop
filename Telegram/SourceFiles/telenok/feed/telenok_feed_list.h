/*
This file is part of Telenok, a fork of Telegram Desktop.

For license and copyright information please follow this link:
https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL
*/
#pragma once

#include "base/timer.h"
#include "history/view/history_view_list_widget.h"
#include "telenok/feed/telenok_feed_data.h"
#include "ui/rp_widget.h"

namespace Ui {
class ElasticScroll;
class ChatStyle;
class ChatTheme;
class FlatLabel;
class RoundButton;
} // namespace Ui

class QNetworkAccessManager;

namespace Window {
class SessionController;
} // namespace Window

namespace Telenok::Feed {

class PersonCard;

// One feed's posts as Telegram's own bubbles: HistoryView::ListWidget over
// messages of many channels, the top post first. Reactions, comments, the
// channel and the media viewer are tdesktop's own.
class FeedList final
	: public Ui::RpWidget
	, private HistoryView::ListDelegate {
public:
	FeedList(
		QWidget *parent,
		not_null<Window::SessionController*> controller,
		not_null<FeedData*> data,
		Fn<void(Tab)> showTab);
	~FeedList();

	// The feed hid (another tab, another section): impressions end.
	void setActive(bool active);

private:
	void resizeEvent(QResizeEvent *e) override;
	void paintEvent(QPaintEvent *e) override;

	void updateInnerVisibleArea();
	void updateGeometry();
	void checkPreload();
	void reportImpressions();
	void checkReactions();
	void refreshWeek();
	void refreshPeople();
	void refreshEmptyActions();
	void layoutContent();
	void leaveChannel(not_null<ChannelData*> channel, Post post);
	[[nodiscard]] const Post *postOf(not_null<HistoryItem*> item) const;

	HistoryView::Context listContext() override;
	bool listScrollTo(int top, bool syntetic = true) override;
	void listCancelRequest() override;
	void listDeleteRequest() override;
	void listTryProcessKeyInput(not_null<QKeyEvent*> e) override;
	rpl::producer<Data::MessagesSlice> listSource(
		Data::MessagePosition aroundId,
		int limitBefore,
		int limitAfter) override;
	bool listAllowsMultiSelect() override;
	bool listIsItemGoodForSelection(
		not_null<HistoryItem*> item) override;
	bool listIsLessInOrder(
		not_null<HistoryItem*> first,
		not_null<HistoryItem*> second) override;
	bool listInvertedOrder() override;
	bool listHidesDates() override;
	void listFillContextMenu(
		not_null<Ui::PopupMenu*> menu,
		HistoryItem *item) override;
	void listSelectionChanged(
		HistoryView::SelectedItems &&items) override;
	void listMarkReadTill(not_null<HistoryItem*> item) override;
	void listMarkContentsRead(
		const base::flat_set<not_null<HistoryItem*>> &items) override;
	HistoryView::MessagesBarData listMessagesBar(
		const std::vector<not_null<HistoryView::Element*>> &elements,
		bool markLastAsRead) override;
	void listContentRefreshed() override;
	void listUpdateDateLink(
		ClickHandlerPtr &link,
		not_null<HistoryView::Element*> view) override;
	bool listElementHideReply(
		not_null<const HistoryView::Element*> view) override;
	bool listElementShownUnread(
		not_null<const HistoryView::Element*> view) override;
	bool listIsGoodForAroundPosition(
		not_null<const HistoryView::Element*> view) override;
	void listSendBotCommand(
		const QString &command,
		const FullMsgId &context) override;
	void listSearch(
		const QString &query,
		const FullMsgId &context) override;
	void listHandleViaClick(not_null<UserData*> bot) override;
	not_null<Ui::ChatTheme*> listChatTheme() override;
	HistoryView::CopyRestrictionType listCopyRestrictionType(
		HistoryItem *item) override;
	HistoryView::CopyRestrictionType listCopyMediaRestrictionType(
		not_null<HistoryItem*> item) override;
	HistoryView::CopyRestrictionType listSelectRestrictionType() override;
	auto listAllowedReactionsValue()
		-> rpl::producer<Data::AllowedReactions> override;
	void listShowPremiumToast(
		not_null<DocumentData*> document) override;
	void listOpenPhoto(
		not_null<PhotoData*> photo,
		FullMsgId context) override;
	void listOpenDocument(
		not_null<DocumentData*> document,
		FullMsgId context,
		bool showInMediaView) override;
	void listPaintEmpty(
		Painter &p,
		const Ui::ChatPaintContext &context) override;
	QString listElementAuthorRank(
		not_null<const HistoryView::Element*> view) override;
	bool listElementHideTopicButton(
		not_null<const HistoryView::Element*> view) override;
	History *listTranslateHistory() override;
	void listAddTranslatedItems(
		not_null<HistoryView::TranslateTracker*> tracker) override;
	not_null<Window::SessionController*> listWindow() override;
	not_null<QWidget*> listEmojiInteractionsParent() override;
	not_null<const Ui::ChatStyle*> listChatStyle() override;
	rpl::producer<bool> listChatWideValue() override;
	std::unique_ptr<HistoryView::Reactions::Manager>
		listMakeReactionsManager(
			QWidget *wheelEventsTarget,
			Fn<void(QRect)> update) override;
	void listVisibleAreaUpdated() override;
	std::shared_ptr<Ui::Show> listUiShow() override;
	void listShowPollResults(
		not_null<PollData*> poll,
		FullMsgId context) override;
	void listCancelUploadLayer(not_null<HistoryItem*> item) override;
	bool listAnimationsPaused() override;
	auto listSendingAnimation()
		-> Ui::MessageSendingAnimationController* override;
	Ui::ChatPaintContext listPreparePaintContext(
		Ui::ChatPaintContextArgs &&args) override;
	bool listMarkingContentRead() override;
	bool listIgnorePaintEvent(QWidget *w, QPaintEvent *e) override;
	bool listShowReactPremiumError(
		not_null<HistoryItem*> item,
		const Data::ReactionId &id) override;
	base::unique_qptr<Ui::PopupMenu> listFillSenderUserpicMenu(
		PeerId userpicPeerId) override;
	void listWindowSetInnerFocus() override;
	bool listAllowsDragForward() override;
	void listLaunchDrag(
		std::unique_ptr<QMimeData> data,
		Fn<void()> finished) override;
	Ui::ElasticScroll *listScrollArea() const override;

	const not_null<Window::SessionController*> _controller;
	const not_null<Main::Session*> _session;
	const not_null<FeedData*> _data;
	rpl::lifetime _themeLifetime;
	const std::shared_ptr<Ui::ChatTheme> _theme;
	const std::unique_ptr<Ui::ChatStyle> _chatStyle;
	object_ptr<Ui::FlatLabel> _week = { nullptr };
	object_ptr<Ui::RoundButton> _primary = { nullptr };
	object_ptr<Ui::RoundButton> _secondary = { nullptr };
	const std::unique_ptr<Ui::ElasticScroll> _scroll;
	const std::unique_ptr<QNetworkAccessManager> _network;
	QPointer<Ui::RpWidget> _content;
	QPointer<HistoryView::ListWidget> _list;
	std::vector<QPointer<PersonCard>> _cards;
	int _listTop = 0;
	bool _viewerRefreshed = false;
	bool _active = false;
	base::Timer _reactionsTimer;
	std::map<FullMsgId, bool> _liked;
	Ui::Text::String _emptyText = { 1 };

};

} // namespace Telenok::Feed
