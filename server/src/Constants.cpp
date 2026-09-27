#include "Constants.hpp"

const int DATALEN             = 64;  
const int HEADER_SIZE         = 11; 
const int OPCODE_OFFSET       = 5;
const int DATA_LENGTH_OFFSET  = 7;
const int VALID_HEADER_LENGTH = 5;
const bool IS_DEBUG           = true;

const char MESSAGE_DELIMITER = ';';
const char PLAYER_SYMBOL_X = 'X';
const char PLAYER_SYMBOL_O = 'O';

const char* VALID_HEADER      = "HHTTT";
const char* PING_CMD          = "PING";
const char* PONG_CMD          = "PONG";

const char* GAME_ACTION_READY   = "READY";
const char* GAME_ACTION_START   = "START";
const char* GAME_ACTION_MOVE    = "MOVE";
const char* GAME_ACTION_UPDATE  = "UPDATE";
const char* GAME_ACTION_TURN    = "TURN";
const char* GAME_ACTION_END     = "END";
const char* GAME_ACTION_ERROR   = "ERROR";
const char* GAME_ACTION_RESTORE = "RESTORE";

const char* GAME_RESULT_WIN  = "WIN";
const char* GAME_RESULT_DRAW = "DRAW";


const string INVALID_MESSAGE_FORMAT                        = "INVALID_MESSAGE_FORMAT";
const string USER_NOT_AUTHENTICATED                        = "USER_NOT_AUTHENTICATED";
const string LOBBY_IS_FULL                                 = "LOBBY_IS_FULL";
const string UNKNOWN_OPERATIONAL_CODE                      = "UNKNOWN_OPERATIONAL_CODE";
const string GAME_ALREADY_STARTED                          = "GAME_ALREADY_STARTED";
const string NO_LOBBIES                                    = "NO_LOBBIES";
const string LOBBY_NOT_FOUND                               = "LOBBY_NOT_FOUND";
const string YOU_ARE_ALREADY_IN_ANOTHER_LOBBY              = "YOU_ARE_ALREADY_IN_ANOTHER_LOBBY";
const string USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT = "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT";
const string INVALID_CREDENTIALS                           = "INVALID_CREDENTIALS";
const string LOGIN_OK                                      = "LOGIN_OK";
const string USER_NOT_FOUND                                = "USER_NOT_FOUND";
const string USER_ALREADY_EXISTS                           = "USER_ALREADY_EXISTS";
const string REGISTER_OK                                   = "REGISTER_OK";
const string USER_ALREADY_LOGGED_IN                        = "USER_ALREADY_LOGGED_IN";
const string EMPTY_FIELDS                                  = "EMPTY_FIELDS";
const string USER_NOT_IN_LOBBY                             = "USER_NOT_IN_LOBBY";


const string INVALID_MOVE       = "INVALID_MOVE";
const string NOT_YOUR_TURN      = "NOT_YOUR_TURN";
const string GAME_NOT_STARTED   = "GAME_NOT_STARTED";
const string GAME_ALREADY_ENDED = "GAME_ALREADY_ENDED";
const string INTERNAL_ERROR     = "INTERNAL_ERROR";

const string JOIN_OK                  = "JOIN_OK";
const string LEAVE_OK                 = "LEAVE_OK";
const string READY_OK                 = "READY_OK";
const string MOVE_OK                  = "MOVE_OK";
const string END_OK                   = "END_OK";

const string UNAUTHORIZED           = "UNAUTHORIZED";
const string SESSION_EXPIRED        = "SESSION_EXPIRED";
const string UNKNOWN_OPCODE         = "UNKNOWN_OPCODE";
const string UNKNOWN_GAME_SUBTYPE   = "UNKNOWN_GAME_SUBTYPE";
const string INVALID_PING_FORMAT    = "INVALID_PING_FORMAT";

const string OPCODE_REGISTER   = "00";
const string OPCODE_LOGIN      = "01";
const string OPCODE_LOBBY_LIST = "02";
const string OPCODE_JOIN       = "03";
const string OPCODE_LEAVE      = "04";
const string OPCODE_GAME       = "05";
const string OPCODE_PING       = "06";

const string OPP_BACK           = "OPP_BACK";
const string OPP_SHORT_LOSS     = "OPP_SHORT_LOSS";
const string OPP_LONG_LOSS      = "OPP_LONG_LOSS";
const string OPP_DISCONNECTED   = "OPP_DISCONNECTED";

const int SHORT_DISCONNECT_LIMIT_SECONDS = 30;
const int LONG_DISCONNECT_LIMIT_SECONDS = 120;

const string SERVER_FULL = "SERVER_FULL";