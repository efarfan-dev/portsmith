// Ordinary C++ with nothing wrong in it. It is only read, to check that its library is understood.
#include <algorithm>
#include <array>
#include <atomic>
#include <bitset>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <mutex>
#include <numeric>
#include <optional>
#include <queue>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <tuple>
#include <type_traits>
#include <unordered_map>
#include <utility>
#include <vector>
struct Item { std::string name; int64_t size = 0; };
static std::ostream &operator<<(std::ostream &out, const Item &item) { return out << item.name << ':' << item.size; }
int main(int argc, char **argv) {
  std::vector<std::string> names{"one", "two"};
  std::vector<Item> items(3);
  std::map<std::string, int> ages;
  ages["a"] = 1; ages.emplace("b", 2); ages.insert({"c", 3}); ages.insert(std::make_pair("d", 4));
  auto it = ages.find("a");
  if (it != ages.end()) std::cout << it->first << it->second << std::endl;
  for (const auto &entry : ages) std::cout << entry.first << "\n";
  for (auto &[key, value] : ages) value += (int)key.size();
  std::string text = names[0] + " " + names[1] + '!';
  text += "x"; text.append(argv[0]);
  if (text == "abc" || "abc" == text || text.find("b") != std::string::npos) return 1;
  std::unordered_map<std::string, std::vector<int>> table; table["x"].push_back(1);
  std::unique_ptr<Item> one = std::make_unique<Item>(); one->size = 3;
  std::shared_ptr<Item> two = std::make_shared<Item>(*one);
  if (!two || two == nullptr) return 2;
  std::function<int(int)> twice = [](int v) { return v * 2; };
  std::sort(names.begin(), names.end());
  std::sort(items.begin(), items.end(), [](const Item &a, const Item &b) { return a.size < b.size; });
  std::stringstream stream; stream << std::hex << std::setw(4) << 12 << items[0] << text; int n; stream >> n; std::string word; std::getline(stream, word); stream >> word;
  std::ofstream file("a", std::ios::binary); file.write(text.data(), static_cast<std::streamsize>(text.size())); file << "a" << 1 << 'c' << 2.5;
  std::array<int, 3> three{{1, 2, 3}}; for (int v : three) n += v;
  std::optional<int> maybe; if (maybe) n = *maybe; maybe = 3; n += maybe.value_or(2);
  std::tuple<int, std::string> both{1, "a"}; n += std::get<0>(both); text = std::get<1>(both);
  auto start = std::chrono::steady_clock::now(); auto passed = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count(); std::cout << passed;
  std::thread worker([&n] { n++; }); worker.join(); std::this_thread::sleep_for(std::chrono::milliseconds(5));
  std::atomic<int> counter{0}; counter++; counter.fetch_add(1, std::memory_order_relaxed); n += counter.load();
  std::mutex lock; { std::lock_guard<std::mutex> held(lock); }
  std::set<int> unique_numbers{1, 2}; n += (int)unique_numbers.count(1);
  std::string_view view = text; n += (int)view.size(); if (view == "a") n++; view = view.substr(1); std::cout << view;
  n += std::stoi("3") + (int)std::stol("4"); text = std::to_string(n) + std::to_string(3.5);
  n += std::max(1, 2) + std::min<int>(3, 4) + std::accumulate(three.begin(), three.end(), 0) + std::abs(-3);
  try { throw std::runtime_error("bad " + text); } catch (const std::exception &e) { std::cerr << e.what() << '\n'; }
  static_assert(std::is_same<std::decay<const int &>::type, int>::value, "");
  static_assert(std::numeric_limits<int>::max() == 2147483647, "");
  std::swap(n, argc); items.emplace_back(); items.push_back(Item{"a", 1}); items.insert(items.end(), Item{});
  items.erase(std::remove_if(items.begin(), items.end(), [](const Item &i) { return i.size == 0; }), items.end());
  std::pair<int, int> p{1, 2}; std::tie(n, argc) = std::make_tuple(1, 2); (void)p; std::exchange(n, 2);
  std::vector<int> copied(three.begin(), three.end()); std::copy(copied.begin(), copied.end(), std::back_inserter(copied)); n += copied.back();
  std::queue<int> q; q.push(1); n += q.front(); std::priority_queue<int> pq; pq.push(1); n += pq.top();
  std::filesystem::path place("a"); place /= "b"; std::cout << place.string();
  const char *c = std::getenv("HOME"); n += c ? (int)std::strlen(c) : 0; std::printf("%d\n", n);
  std::mt19937 random(5); std::uniform_int_distribution<int> die(1, 6); n += die(random);
  std::size_t hash = std::hash<std::string>{}(text); n += (int)hash; auto more = std::bitset<8>(5).count(); n += (int)more;
  return static_cast<int>(names.size()) + n + twice(2);
}
