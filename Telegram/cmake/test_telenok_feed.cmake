# This file is part of Telenok, a fork of Telegram Desktop.
#
# For license and copyright information please follow this link:
# https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL

# The feed protocol (telenok/feed/, without the session parts), the rules of
# the calls relay (telenok/calls/), the sign-in's phone field, the open files
# limit and their checks, built apart from the app:
# cmake --build out --target test_telenok_feed.

add_executable(test_telenok_feed)
init_non_host_target(test_telenok_feed "(tests)")

target_precompile_headers(test_telenok_feed PRIVATE ${src_loc}/tests/test_telenok_feed_pch.h)
nice_target_sources(test_telenok_feed ${src_loc}
PRIVATE
    telenok/calls/telenok_call_invite_copy.cpp
    telenok/calls/telenok_call_invite_copy.h
    telenok/calls/telenok_call_invite_rules.cpp
    telenok/calls/telenok_call_invite_rules.h
    telenok/calls/telenok_call_relay_rules.cpp
    telenok/calls/telenok_call_relay_rules.h
    telenok/feed/telenok_feed_api.cpp
    telenok/feed/telenok_feed_api.h
    telenok/feed/telenok_feed_config.cpp
    telenok/feed/telenok_feed_config.h
    telenok/feed/telenok_feed_inline.cpp
    telenok/feed/telenok_feed_inline.h
    telenok/net/telenok_router_watch.cpp
    telenok/net/telenok_router_watch.h
    telenok/telenok_open_files.cpp
    telenok/telenok_open_files.h
    telenok/telenok_phone_entry.cpp
    telenok/telenok_phone_entry.h
    telenok/telenok_second_layer_rules.cpp
    telenok/telenok_second_layer_rules.h
    telenok/telenok_server_notices_rules.cpp
    telenok/telenok_server_notices_rules.h
    tests/test_telenok_feed.cpp
    tests/test_telenok_feed_fixtures.h
    tests/test_telenok_feed_pch.h
)

target_include_directories(test_telenok_feed
PRIVATE
    ${src_loc}
)

target_link_libraries(test_telenok_feed
PRIVATE
    desktop-app::lib_base
    desktop-app::external_openssl
    desktop-app::external_zlib
)

set_target_properties(test_telenok_feed PROPERTIES
    EXCLUDE_FROM_ALL TRUE
    EXCLUDE_FROM_DEFAULT_BUILD TRUE
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/test_telenok_feed
)
