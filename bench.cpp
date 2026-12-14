#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <map>
#include <numeric>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
#include <rapidfuzz/distance/Levenshtein.hpp>

using Word = std::u32string;
using Hits = std::vector<std::pair<int,int>>;
using Clock = std::chrono::steady_clock;

int reference(const Word& a, const Word& b) {
    std::vector<int> row(b.size() + 1);
    std::iota(row.begin(), row.end(), 0);
    for (char32_t c : a) {
        int diagonal = row[0]++;
        for (size_t j = 1; j < row.size(); ++j) {
            int old = row[j];
            row[j] = std::min({old + 1, row[j-1] + 1, diagonal + (c != b[j-1])});
            diagonal = old;
        }
    }
    return row.back();
}

Word decode(const std::string& encoded) {
    std::istringstream input(encoded);
    Word word;
    unsigned point;
    while (input >> std::hex >> point) word.push_back(static_cast<char32_t>(point));
    return word;
}

std::set<Word> deletes(const Word& word, int radius) {
    std::set<Word> keys{word}, frontier{word};
    for (int level = 0; level < radius; ++level) {
        std::set<Word> next;
        for (const auto& current : frontier) {
            for (size_t i = 0; i < current.size(); ++i) {
                auto key = current;
                key.erase(i, 1);
                if (keys.insert(key).second) next.insert(std::move(key));
            }
        }
        frontier = std::move(next);
    }
    return keys;
}

struct Node {
    int id = -1;
    std::map<int,int> children;
};

class Index {
    const std::vector<Word>& words;
    std::vector<Node> bk, trie;
    std::unordered_map<Word,std::vector<int>> postings;
    int radius;

    void walk(int node, const Word& query, const std::vector<int>& row, int limit,
              bool prune, Hits& hits) const {
        if (trie[node].id >= 0 && row.back() <= limit)
            hits.emplace_back(row.back(), trie[node].id);
        std::vector<int> next(row.size());
        for (auto [letter, child] : trie[node].children) {
            next[0] = std::min(limit + 1, row[0] + 1);
            int minimum = next[0];
            for (size_t j = 1; j < row.size(); ++j) {
                next[j] = std::min({limit + 1, next[j-1] + 1, row[j] + 1,
                                    row[j-1] + (static_cast<char32_t>(letter) != query[j-1])});
                minimum = std::min(minimum, next[j]);
            }
            if (!prune || minimum <= limit) walk(child, query, next, limit, prune, hits);
        }
    }

public:
    Index(const std::vector<Word>& dictionary, int limit, int method)
        : words(dictionary), radius(limit) {
        if (method == 2) {
            bk.push_back({0, {}});
            for (int id = 1; id < static_cast<int>(words.size()); ++id) {
                int node = 0;
                while (true) {
                    int d = rapidfuzz::levenshtein_distance(words[id], words[bk[node].id]);
                    auto [edge, inserted] = bk[node].children.emplace(d, bk.size());
                    if (inserted) {
                        bk.push_back({id, {}});
                        break;
                    }
                    node = edge->second;
                }
            }
        }
        if (method == 3) {
            for (int id = 0; id < static_cast<int>(words.size()); ++id)
                for (const auto& key : deletes(words[id], radius)) postings[key].push_back(id);
        }
        if (method >= 4) {
            trie.emplace_back();
            for (int id = 0; id < static_cast<int>(words.size()); ++id) {
                int node = 0;
                for (char32_t letter : words[id]) {
                    auto [edge, inserted] = trie[node].children.emplace(letter, trie.size());
                    node = edge->second;
                    if (inserted) trie.emplace_back();
                }
                trie[node].id = id;
            }
        }
    }

    Hits search(const Word& query, int method) const {
        Hits hits;
        if (method <= 1) {
            rapidfuzz::CachedLevenshtein<char32_t> cached(query);
            for (size_t i = 0; i < words.size(); ++i) {
                int d = method == 0 ? reference(query, words[i]) : cached.distance(words[i], radius);
                if (d <= radius) hits.emplace_back(d, i);
            }
        } else if (method == 2) {
            rapidfuzz::CachedLevenshtein<char32_t> cached(query);
            std::vector<int> stack{0};
            while (!stack.empty()) {
                int node = stack.back();
                stack.pop_back();
                int id = bk[node].id;
                int d = cached.distance(words[id]);
                if (d <= radius) hits.emplace_back(d, id);
                const auto& children = bk[node].children;
                for (auto p = children.lower_bound(d-radius); p != children.end() && p->first <= d+radius; ++p)
                    stack.push_back(p->second);
            }
        } else if (method == 3) {
            std::vector<int> candidates;
            for (const auto& key : deletes(query, radius)) {
                auto found = postings.find(key);
                if (found != postings.end())
                    candidates.insert(candidates.end(), found->second.begin(), found->second.end());
            }
            std::sort(candidates.begin(), candidates.end());
            candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());
            rapidfuzz::CachedLevenshtein<char32_t> cached(query);
            for (int id : candidates) {
                int d = cached.distance(words[id], radius);
                if (d <= radius) hits.emplace_back(d, id);
            }
        } else {
            std::vector<int> row(query.size()+1);
            for (size_t j = 0; j < row.size(); ++j) row[j] = std::min<int>(j, radius+1);
            walk(0, query, row, radius, method == 4, hits);
        }
        std::sort(hits.begin(), hits.end());
        return hits;
    }
};

struct Query {
    int target;
    Word word;
};

int main(int argc, char** argv) {
    if (argc != 5) throw std::runtime_error("Usage: bench dictionary queries radius repeats");
    std::ifstream dictionary(argv[1]), input(argv[2]);
    std::vector<Word> words;
    std::string line;
    while (std::getline(dictionary, line)) words.push_back(decode(line));
    std::vector<Query> queries;
    int target;
    while (input >> target && std::getline(input, line)) queries.push_back({target, decode(line)});
    int radius = std::stoi(argv[3]);
    int repeats = std::stoi(argv[4]);
    if (words.empty() || queries.empty() || radius < 0 || repeats < 5)
        throw std::runtime_error("Invalid or missing experiment inputs");

    std::vector<double> build;
    std::vector<Index> indices;
    const std::vector<std::string> names{"DP", "RapidFuzz", "BK-tree", "SymSpell", "Trie", "Trie-no-prune"};
    for (int method = 0; method < 6; ++method) {
        auto start = Clock::now();
        indices.emplace_back(words, radius, method);
        build.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
    }
    int first = 0, five = 0, recall = 0;
    std::ofstream details(std::string(argv[2]) + ".ranks");
    if (!details) throw std::runtime_error("Could not open per-query output");
    for (const auto& q : queries) {
        auto expected = indices[0].search(q.word, 0);
        for (int method = 1; method < 6; ++method)
            if (indices[method].search(q.word, method) != expected)
                throw std::runtime_error("Candidate mismatch in " + names[method]);
        int rank = 0;
        for (size_t i = 0; i < expected.size(); ++i) {
            if (expected[i].second != q.target) continue;
            rank = static_cast<int>(i) + 1;
            first += i == 0;
            five += i < 5;
            ++recall;
        }
        details << rank << ',' << (expected.empty() ? -1 : expected.front().second) << ',' << expected.size() << '\n';
    }

    // The full validation pass also warms each method on the same queries.
    std::mt19937 random(7361);
    std::vector<int> order{0,1,2,3,4,5};
    std::size_t checksum = 0;
    for (int run = 0; run < repeats; ++run) {
        std::shuffle(order.begin(), order.end(), random);
        for (int method : order) {
            auto start = Clock::now();
            for (const auto& q : queries) checksum += indices[method].search(q.word, method).size();
            double us = std::chrono::duration<double,std::micro>(Clock::now()-start).count()/queries.size();
            std::cout << names[method] << ',' << run << ',' << us << ',' << build[method]
                      << ',' << first << ',' << five << ',' << recall << ',' << queries.size() << '\n';
        }
    }
    std::cerr << "Validated " << queries.size() << " queries; timed hit checksum " << checksum << '\n';
}
