# This file is part of Telenok, a fork of Telegram Desktop.
#
# For license and copyright information please follow this link:
# https://github.com/telegramdesktop/tdesktop/blob/master/LEGAL

# A call of two clients through the calls relay (telenok/calls/ and tgcalls),
# started by .github/scripts/telenok-call-stand.py. Needs tgcalls with
# .github/patches/tgcalls-public-port.patch, so it is built only on demand:
# cmake --build out --target test_telenok_call_stand.

add_executable(test_telenok_call_stand)
init_non_host_target(test_telenok_call_stand "(tests)")

target_precompile_headers(test_telenok_call_stand PRIVATE ${src_loc}/tests/test_telenok_call_stand_pch.h)
nice_target_sources(test_telenok_call_stand ${src_loc}
PRIVATE
    core/websocket_client.cpp
    core/websocket_client.h
    telenok/calls/telenok_call_relay_rules.cpp
    telenok/calls/telenok_call_relay_rules.h
    telenok/calls/telenok_call_relay_tunnel.cpp
    telenok/calls/telenok_call_relay_tunnel.h
    tests/test_telenok_call_stand.cpp
    tests/test_telenok_call_stand_pch.h
)

target_include_directories(test_telenok_call_stand
PRIVATE
    ${src_loc}
)

target_link_libraries(test_telenok_call_stand
PRIVATE
    tdesktop::lib_tgcalls
    desktop-app::lib_base
    desktop-app::lib_crl
    desktop-app::external_webrtc
    desktop-app::external_openssl
    desktop-app::external_qt
    desktop-app::external_qt_static_plugins
)

set_target_properties(test_telenok_call_stand PROPERTIES
    EXCLUDE_FROM_ALL TRUE
    EXCLUDE_FROM_DEFAULT_BUILD TRUE
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/test_telenok_call_stand
)
