# UPS

Multiplayer TicTacToe project with a Java client and a C++17 TCP server.

## Layout

- `client/` — Java client built with Maven.
- `server/` — C++17 server built with CMake.

## Build the server

```sh
cmake -S server -B server/build
cmake --build server/build
```

## Build the client

```sh
cd client
mvn package
```
