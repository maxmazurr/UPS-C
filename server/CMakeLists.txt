# Nothing here needs more than CMake 3.16 (Ubuntu 20.04, Debian 11 and newer).
cmake_minimum_required(VERSION 3.16...3.22)
project(TicTacToeServer LANGUAGES C)

include(CTest)
find_package(Python3 COMPONENTS Interpreter QUIET)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED True)
set(CMAKE_C_EXTENSIONS OFF)
add_compile_definitions(_POSIX_C_SOURCE=200809L)
add_compile_options(-Wall -Wextra -Wpedantic)

set(SERVER_SOURCES
        src/main.c
        src/game.c
        src/config.c
        src/logger.c
        src/connection.c
        src/protocol.c
        src/state.c
        src/commands.c
        src/server.c
)
add_executable(TicTacToeServer ${SERVER_SOURCES})

target_include_directories(TicTacToeServer PRIVATE src)

if(BUILD_TESTING)
    add_executable(game_rules tests/game_rules.c src/game.c)
    target_include_directories(game_rules PRIVATE src)
    target_compile_options(game_rules PRIVATE -UNDEBUG)
    add_test(NAME game_rules COMMAND game_rules)
    add_executable(transport_regression tests/transport_regression.c src/connection.c)
    target_include_directories(transport_regression PRIVATE src)
    target_compile_options(transport_regression PRIVATE -UNDEBUG)
    add_test(NAME transport_regression COMMAND transport_regression)
    add_executable(transport_faults tests/transport_regression.c src/connection.c)
    target_include_directories(transport_faults PRIVATE src)
    target_compile_options(transport_faults PRIVATE -UNDEBUG)
    target_compile_definitions(transport_faults PRIVATE CONNECTION_TEST_FAULTS)
    target_link_options(transport_faults PRIVATE -Wl,--wrap=realloc,--wrap=send)
    add_test(NAME transport_faults COMMAND transport_faults)
    add_executable(protocol_unit tests/protocol_unit.c src/protocol.c)
    target_include_directories(protocol_unit PRIVATE src)
    target_compile_options(protocol_unit PRIVATE -UNDEBUG)
    add_test(NAME protocol_unit COMMAND protocol_unit)
    add_executable(protocol_stress tests/protocol_stress.c src/protocol.c src/game.c)
    target_include_directories(protocol_stress PRIVATE src)
    add_test(NAME protocol_stress COMMAND protocol_stress)
    set_tests_properties(protocol_stress PROPERTIES TIMEOUT 60)
    add_executable(state_stress tests/state_stress.c src/state.c src/commands.c
        src/connection.c src/protocol.c src/game.c src/logger.c)
    target_include_directories(state_stress PRIVATE src)
    target_compile_definitions(state_stress PRIVATE STATE_STRESS_CALLOC)
    target_link_options(state_stress PRIVATE -Wl,--wrap=calloc)
    add_test(NAME state_stress COMMAND state_stress)
    add_test(NAME match_timers COMMAND state_stress --match-timers)
    set_tests_properties(state_stress PROPERTIES TIMEOUT 60)
    add_executable(config_unit tests/config_unit.c src/config.c)
    target_include_directories(config_unit PRIVATE src)
    target_compile_options(config_unit PRIVATE -UNDEBUG)
    add_test(NAME config_unit COMMAND config_unit)
endif()

if(BUILD_TESTING AND Python3_Interpreter_FOUND)
    add_test(NAME network_smoke
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/network_smoke.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(network_smoke PROPERTIES TIMEOUT 120)
    add_test(NAME protocol_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/protocol_regression.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(protocol_regression PROPERTIES TIMEOUT 30)
    add_test(NAME session_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/session_regression.py $<TARGET_FILE:TicTacToeServer>)
    add_test(NAME timeout_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/timeout_regression.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(session_regression PROPERTIES TIMEOUT 30)
    set_tests_properties(timeout_regression PROPERTIES TIMEOUT 150 LABELS slow)
    add_test(NAME server_quality_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/server_quality_regression.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(server_quality_regression PROPERTIES TIMEOUT 60)
    add_test(NAME logger_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/logger_regression.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(logger_regression PROPERTIES TIMEOUT 30)
    add_test(NAME deep_network
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/deep_network.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(deep_network PROPERTIES TIMEOUT 120 LABELS slow)
    add_test(NAME startup_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/startup_regression.py $<TARGET_FILE:TicTacToeServer>)
    set_tests_properties(startup_regression PROPERTIES TIMEOUT 30)
    # The real server with one injected accept() failure; no production hook.
    add_executable(accept_fault_server ${SERVER_SOURCES} tests/accept_fault.c)
    target_include_directories(accept_fault_server PRIVATE src)
    target_link_options(accept_fault_server PRIVATE -Wl,--wrap=accept)
    add_test(NAME accept_regression
        COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/accept_regression.py $<TARGET_FILE:accept_fault_server>)
    set_tests_properties(accept_regression PROPERTIES TIMEOUT 30)
endif()
