#ifndef SERVER_USER_HPP
#define SERVER_USER_HPP

#include <string>
#include <memory>

using std::string;
using std::weak_ptr;
using std::shared_ptr;

class ClientConnection;
class LobbyManager;
class ClientManager;

class User {
private:
    string login;               // User's login.
    string password;            // User's password.
    string name;                // User's name.
    bool online = false;        // Indicates whether the user is currently connected to the server.
    
public:
    /**
     * @brief Default constructor for the User class.
     */
    User();

    /**
     * @brief Constructor for the User class with parameters.
     * @param login The user's login.
     * @param password The user's password.
     * @param name The user's name.
     */
    User(const string& login, const string& password, const string& name);

    /**
     * @brief Getter method to retrieve the user's login.
     * @return The user's login.
     */
    const string& getLogin();

    /**
     * @brief Setter method to update the user's login.
     * @param newLogin The new login to set.
     */
    void setLogin(const string& newLogin);

    /**
     * @brief Getter method to retrieve the user's password.
     * @return The user's password.
     */
    string getPassword() const;   
   
    /**
     * @brief Setter method to update the user's password.
     * @param newPassword The new password to set.
     */
    void setPassword(const string& newPassword);

    /**
     * @brief Getter method to retrieve the user's name.
     * @return The user's name.
     */
    const string& getName();

    /**
     * @brief Setter method to update the user's name.
     * @param newName The new name to set.
     */
    void setName(const string& newName);

    /**
     * @brief Checks whether the user is currently online.
     * @return True if the user is connected, false otherwise.
     */
    bool isOnline() const;

    /**
     * @brief Sets the online status of the user.
     * @param state New online state (true = online, false = offline).
     */
    void setOnline(bool state);

    /**
     * @brief Method to convert user information to a string representation.
     * @return A string representation of the user.
     */
    string toString();

    /**
     * @brief Method to convert user information to a string representation including the password.
     * @return A string representation of the user including the password.
     */
    string toStringWithPassword();

};

#endif //SERVER_USER_HPP
