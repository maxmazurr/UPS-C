cmake_minimum_required(VERSION 3.22)
project(TicTacToeServer)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED True)

add_executable(TicTacToeServer
        src/Main.cpp
        src/TicTacToeGame.cpp
        src/Config.cpp
        src/Logger.cpp
        src/ClientConnection.cpp
        src/ClientManager.cpp
        src/ClientAutoRemove.cpp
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


add_custom_target(clean_all
    COMMAND ${CMAKE_BUILD_TOOL} clean
    COMMAND ${CMAKE_COMMAND} -E rm -f CMakeCache.txt
    COMMAND ${CMAKE_COMMAND} -E rm -rf CMakeFiles
    COMMAND ${CMAKE_COMMAND} -E rm -f Makefile cmake_install.cmake
    COMMENT "Cleaning all CMake build files..."
)
