cmake_minimum_required(VERSION 3.16...3.22)
project(TicTacToeServer LANGUAGES C)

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
