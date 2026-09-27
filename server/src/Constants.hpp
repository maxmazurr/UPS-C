#ifndef SERVER_CONSTANTS_HPP
#define SERVER_CONSTANTS_HPP

#include <string>
using std::string;

extern const int DATALEN;
extern const int HEADER_SIZE;
extern const int OPCODE_OFFSET;
extern const int DATA_LENGTH_OFFSET;
extern const int VALID_HEADER_LENGTH;
extern const bool IS_DEBUG;

extern const char PLAYER_SYMBOL_X;
extern const char PLAYER_SYMBOL_O;
extern const char MESSAGE_DELIMITER;
extern const char* VALID_HEADER;
extern const char* PING_CMD;
extern const char* PONG_CMD;
extern const char* START_CMD;
extern const char* END_CMD;

extern const char* GAME_RESULT_WIN;
extern const char* GAME_RESULT_DRAW;

extern const char* GAME_ACTION_READY;
extern const char* GAME_ACTION_START;
extern const char* GAME_ACTION_MOVE;
extern const char* GAME_ACTION_UPDATE;
extern const char* GAME_ACTION_TURN;
extern const char* GAME_ACTION_END;
extern const char* GAME_ACTION_ERROR;
extern const char* GAME_ACTION_RESTORE;
 
extern const string INVALID_MESSAGE_FORMAT;
extern const string USER_NOT_AUTHENTICATED;
extern const string LOBBY_IS_FULL;
extern const string UNKNOWN_OPERATIONAL_CODE;
extern const string GAME_ALREADY_STARTED;
extern const string NO_LOBBIES;
extern const string LOBBY_NOT_FOUND;
extern const string YOU_ARE_ALREADY_IN_ANOTHER_LOBBY;
extern const string USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT;
extern const string INVALID_CREDENTIALS;
extern const string LOGIN_OK;
extern const string USER_NOT_FOUND;
extern const string USER_ALREADY_EXISTS;
extern const string REGISTER_OK;
extern const string USER_ALREADY_LOGGED_IN;
extern const string EMPTY_FIELDS;
extern const string USER_NOT_IN_LOBBY;

extern const string INVALID_MOVE;
extern const string NOT_YOUR_TURN;
extern const string GAME_NOT_STARTED;
extern const string GAME_ALREADY_ENDED;
extern const string INTERNAL_ERROR;

extern const string JOIN_OK;                  
extern const string LEAVE_OK;
extern const string READY_OK;
extern const string MOVE_OK;
extern const string END_OK;

extern const string UNAUTHORIZED;
extern const string SESSION_EXPIRED;
extern const string UNKNOWN_OPCODE;
extern const string UNKNOWN_GAME_SUBTYPE;
extern const string INVALID_PING_FORMAT;

extern const string OPCODE_REGISTER;   // "00"
extern const string OPCODE_LOGIN;      // "01"
extern const string OPCODE_LOBBY_LIST; // "02"
extern const string OPCODE_JOIN;       // "03"
extern const string OPCODE_LEAVE;      // "04"
extern const string OPCODE_GAME;       // "05"
extern const string OPCODE_PING;       // "06"

extern const string OPP_BACK;
extern const string OPP_SHORT_LOSS;
extern const string OPP_LONG_LOSS;
extern const string OPP_DISCONNECTED;

extern const int SHORT_DISCONNECT_LIMIT_SECONDS;
extern const int LONG_DISCONNECT_LIMIT_SECONDS;

extern const string SERVER_FULL;



#endif // SERVER_CONSTANTS_HPP
