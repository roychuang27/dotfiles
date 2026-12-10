#pragma once

#include <cctype>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

namespace nc_json {

struct Value;
using Object = std::map<std::string, Value>;
using Array = std::vector<Value>;

struct Value {
  std::variant<std::nullptr_t, bool, double, std::string, Array, Object> data = nullptr;

  bool isNull() const { return std::holds_alternative<std::nullptr_t>(data); }
  bool isBool() const { return std::holds_alternative<bool>(data); }
  bool isNumber() const { return std::holds_alternative<double>(data); }
  bool isString() const { return std::holds_alternative<std::string>(data); }
  bool isArray() const { return std::holds_alternative<Array>(data); }
  bool isObject() const { return std::holds_alternative<Object>(data); }

  bool asBool(bool fallback = false) const {
    return isBool() ? std::get<bool>(data) : fallback;
  }
  double asNumber(double fallback = 0.0) const {
    return isNumber() ? std::get<double>(data) : fallback;
  }
  const std::string& asString() const {
    static const std::string kEmpty;
    return isString() ? std::get<std::string>(data) : kEmpty;
  }
  const Array& asArray() const {
    static const Array kEmpty;
    return isArray() ? std::get<Array>(data) : kEmpty;
  }
  const Object& asObject() const {
    static const Object kEmpty;
    return isObject() ? std::get<Object>(data) : kEmpty;
  }

  const Value* get(const std::string& key) const {
    if (!isObject()) return nullptr;
    const auto& obj = std::get<Object>(data);
    auto it = obj.find(key);
    return it == obj.end() ? nullptr : &it->second;
  }
};

class Parser {
public:
  explicit Parser(std::string_view src) : src_(src) {}

  Value parse() {
    skipWs();
    if (pos_ >= src_.size()) return Value{};
    return parseValue();
  }

private:
  std::string_view src_;
  size_t pos_ = 0;

  void skipWs() {
    while (pos_ < src_.size() && std::isspace(static_cast<unsigned char>(src_[pos_]))) {
      ++pos_;
    }
  }

  char peek() const { return pos_ < src_.size() ? src_[pos_] : '\0'; }
  char next() { return pos_ < src_.size() ? src_[pos_++] : '\0'; }

  Value parseValue() {
    skipWs();
    char c = peek();
    if (c == '{') return Value{parseObject()};
    if (c == '[') return Value{parseArray()};
    if (c == '"') return Value{parseString()};
    if (c == 't' && src_.substr(pos_, 4) == "true") {
      pos_ += 4;
      return Value{true};
    }
    if (c == 'f' && src_.substr(pos_, 5) == "false") {
      pos_ += 5;
      return Value{false};
    }
    if (c == 'n' && src_.substr(pos_, 4) == "null") {
      pos_ += 4;
      return Value{nullptr};
    }
    if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
      return parseNumber();
    }
    return Value{};
  }

  Object parseObject() {
    next(); // '{'
    Object obj;
    skipWs();
    if (peek() == '}') {
      next();
      return obj;
    }
    while (pos_ < src_.size()) {
      skipWs();
      if (peek() != '"') break;
      std::string key = parseString();
      skipWs();
      if (peek() == ':') next();
      obj[std::move(key)] = parseValue();
      skipWs();
      if (peek() == ',') {
        next();
        continue;
      }
      if (peek() == '}') {
        next();
        break;
      }
      break;
    }
    return obj;
  }

  Array parseArray() {
    next(); // '['
    Array arr;
    skipWs();
    if (peek() == ']') {
      next();
      return arr;
    }
    while (pos_ < src_.size()) {
      arr.push_back(parseValue());
      skipWs();
      if (peek() == ',') {
        next();
        continue;
      }
      if (peek() == ']') {
        next();
        break;
      }
      break;
    }
    return arr;
  }

  static void appendUtf8(std::string& out, uint32_t cp) {
    if (cp <= 0x7F) {
      out.push_back(static_cast<char>(cp));
    } else if (cp <= 0x7FF) {
      out.push_back(static_cast<char>(0xC0 | ((cp >> 6) & 0x1F)));
      out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp <= 0xFFFF) {
      out.push_back(static_cast<char>(0xE0 | ((cp >> 12) & 0x0F)));
      out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
      out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else {
      out.push_back(static_cast<char>(0xF0 | ((cp >> 18) & 0x07)));
      out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
      out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
      out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    }
  }

  std::string parseString() {
    next(); // '"'
    std::string out;
    while (pos_ < src_.size()) {
      char c = next();
      if (c == '"') break;
      if (c == '\\' && pos_ < src_.size()) {
        char e = next();
        switch (e) {
          case '"': out.push_back('"'); break;
          case '\\': out.push_back('\\'); break;
          case '/': out.push_back('/'); break;
          case 'b': out.push_back('\b'); break;
          case 'f': out.push_back('\f'); break;
          case 'n': out.push_back('\n'); break;
          case 'r': out.push_back('\r'); break;
          case 't': out.push_back('\t'); break;
          case 'u': {
            if (pos_ + 4 <= src_.size()) {
              std::string hex(src_.substr(pos_, 4));
              pos_ += 4;
              uint32_t cp = static_cast<uint32_t>(std::strtoul(hex.c_str(), nullptr, 16));
              appendUtf8(out, cp);
            }
            break;
          }
          default: out.push_back(e); break;
        }
      } else {
        out.push_back(c);
      }
    }
    return out;
  }

  Value parseNumber() {
    size_t start = pos_;
    if (peek() == '-') next();
    while (pos_ < src_.size() && std::isdigit(static_cast<unsigned char>(peek()))) next();
    if (peek() == '.') {
      next();
      while (pos_ < src_.size() && std::isdigit(static_cast<unsigned char>(peek()))) next();
    }
    if (peek() == 'e' || peek() == 'E') {
      next();
      if (peek() == '+' || peek() == '-') next();
      while (pos_ < src_.size() && std::isdigit(static_cast<unsigned char>(peek()))) next();
    }
    std::string s(src_.substr(start, pos_ - start));
    return Value{std::strtod(s.c_str(), nullptr)};
  }
};

inline Value parse(std::string_view src) { return Parser(src).parse(); }

} // namespace nc_json
