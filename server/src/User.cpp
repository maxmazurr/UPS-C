#include "User.hpp"
#include <sstream>
#include "ClientManager.hpp"

using std::stringstream;

User::User() : login(""), password(""), name("") {}

User::User(const string& login, const string& password, const string& name)
        : login(login), password(password), name(name) {}


const string& User::getLogin() {
    return login;
}

void User::setLogin(const string& newLogin) {
    login = newLogin;
}

string User::getPassword() const {
    return password;
}

void User::setPassword(const string& newPassword) {
    password = newPassword;
}

const string& User::getName() {
    return name;
}

void User::setName(const string& newName) {
    name = newName;
}

bool User::isOnline() const {
    return online;
}

void User::setOnline(bool state) {
    online = state;
}

string User::toString() {
        stringstream ss;

        ss << "[" << login <<";" << name << "]";

        return ss.str();
}

string User::toStringWithPassword() {
    stringstream ss;

    ss << "[" << login <<";" << password << ";" << name << "]";

    return ss.str();
}
