cmake_minimum_required(VERSION 3.22)
project(TicTacToeServer)

include(CTest)
find_package(Python3 COMPONENTS Interpreter QUIET)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED True)

add_executable(TicTacToeServer
        src/Main.cpp
        src/TicTacToeGame.cpp
        src/Config.cpp
        src/Logger.cpp
        src/ClientConnection.cpp
        src/ClientManager.cpp
        src/Constants.cpp
        src/Lobby.cpp 
        src/LobbyManager.cpp
        src/MessageProcessor.cpp
        src/User.cpp
        src/UserSession.cpp
        src/Utils.cpp
        src/GameManager.cpp
        src/ServerHandler.cpp
)

target_include_directories(TicTacToeServer PRIVATE src)

if(BUILD_TESTING)
    get_target_property(SERVER_SOURCES TicTacToeServer SOURCES)
    list(REMOVE_ITEM SERVER_SOURCES src/Main.cpp)
    add_executable(game_rules tests/game_rules.cpp ${SERVER_SOURCES})
    target_include_directories(game_rules PRIVATE src)
    target_compile_options(game_rules PRIVATE -UNDEBUG)
    add_test(NAME game_rules COMMAND game_rules)
    add_executable(transport_regression tests/transport_regression.cpp src/ClientConnection.cpp)
    target_include_directories(transport_regression PRIVATE src)
    target_compile_options(transport_regression PRIVATE -UNDEBUG)
    add_test(NAME transport_regression COMMAND transport_regression)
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
endif()


add_custom_target(clean_all
    COMMAND ${CMAKE_BUILD_TOOL} clean
    COMMAND ${CMAKE_COMMAND} -E rm -f CMakeCache.txt
    COMMAND ${CMAKE_COMMAND} -E rm -rf CMakeFiles
    COMMAND ${CMAKE_COMMAND} -E rm -f Makefile cmake_install.cmake
    COMMENT "Cleaning all CMake build files..."
)
