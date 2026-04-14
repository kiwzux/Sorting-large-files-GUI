#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <queue>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using Clock  = std::chrono::steady_clock;
using Sec    = std::chrono::duration<double>;


static std::vector<std::string> parseCsvLine(const std::string& line)
{
    std::vector<std::string> fields;
    std::string field;
    bool inQuotes = false;
    for (size_t i = 0; i < line.size(); ++i) {
        char c = line[i];
        if (c == '"') {
            if (inQuotes && i + 1 < line.size() && line[i+1] == '"') {
                field += '"'; ++i;
            } else {
                inQuotes = !inQuotes;
            }
        } else if (c == ',' && !inQuotes) {
            fields.push_back(field);
            field.clear();
        } else {
            field += c;
        }
    }
    fields.push_back(field);
    return fields;
}

static std::string joinCsv(const std::vector<std::string>& fields)
{
    std::string out;
    for (size_t i = 0; i < fields.size(); ++i) {
        if (i) out += ',';
        out += fields[i];
    }
    return out;
}

enum class KeyType { NUMERIC, STRING };

struct SortKey {
    double   num  = 0.0;
    std::string str;
    KeyType  type = KeyType::STRING;

    bool operator<(const SortKey& o) const {
        if (type == KeyType::NUMERIC && o.type == KeyType::NUMERIC)
            return num < o.num;
        return str < o.str;
    }
    bool operator>(const SortKey& o) const { return o < *this; }
};

static SortKey makeKey(const std::vector<std::string>& row, int col)
{
    SortKey k;
    const std::string& val = (col < (int)row.size()) ? row[col] : "";
    char* end = nullptr;
    double d  = std::strtod(val.c_str(), &end);
    if (end && end != val.c_str() && *end == '\0') {
        k.type = KeyType::NUMERIC;
        k.num  = d;
    } else {
        k.type = KeyType::STRING;
        k.str  = val;
    }
    return k;
}

struct Row {
    SortKey              key;
    std::vector<std::string> fields;
};

static bool rowLess(const Row& a, const Row& b) { return a.key < b.key; }
static bool rowGreater(const Row& a, const Row& b) { return a.key > b.key; }

static std::vector<std::string> splitPhase(
    const std::string& inputFile,
    int sortCol,
    long long chunkBytes,
    const std::string& tmpDir,
    bool reverse,
    std::vector<std::string>& headers,
    double& elapsedOut)
{
    auto t0 = Clock::now();
    std::vector<std::string> chunks;

    std::ifstream fin(inputFile);
    if (!fin) throw std::runtime_error("Cannot open: " + inputFile);

    std::string line;
    std::getline(fin, line);
    headers = parseCsvLine(line);

    std::vector<Row> buf;
    long long bufBytes = 0;
    int chunkIdx       = 0;

    auto flushChunk = [&]() {
        if (buf.empty()) return;
        if (reverse)
            std::sort(buf.begin(), buf.end(), rowGreater);
        else
            std::sort(buf.begin(), buf.end(), rowLess);

        char path[512];
        std::snprintf(path, sizeof(path), "%s/chunk_%06d.tmp", tmpDir.c_str(), chunkIdx);
        FILE* f = std::fopen(path, "w");
        if (!f) throw std::runtime_error(std::string("Cannot write chunk: ") + path);
        for (auto& r : buf) {
            std::string s = joinCsv(r.fields) + "\n";
            std::fwrite(s.c_str(), 1, s.size(), f);
        }
        std::fclose(f);

        std::printf("  [Split] Chunk %d written (%lld MB)\n",
                    ++chunkIdx, bufBytes / (1024*1024));
        std::fflush(stdout);

        chunks.push_back(path);
        buf.clear();
        bufBytes = 0;
    };

    while (std::getline(fin, line)) {
        if (line.empty()) continue;
        Row r;
        r.fields = parseCsvLine(line);
        r.key    = makeKey(r.fields, sortCol);
        bufBytes += (long long)line.size() + 1;
        buf.push_back(std::move(r));
        if (bufBytes >= chunkBytes) flushChunk();
    }
    flushChunk();

    elapsedOut = Sec(Clock::now() - t0).count();
    return chunks;
}

struct HeapEntry {
    SortKey              key;
    std::vector<std::string> fields;
    int                  fileIdx;
    bool                 reverse;

    bool operator>(const HeapEntry& o) const {
        if (reverse) return key < o.key; 
        return key > o.key;
    }
};

static double mergePhase(
    const std::vector<std::string>& chunks,
    const std::vector<std::string>& headers,
    const std::string& outputFile,
    int sortCol,
    bool reverse)
{
    auto t0 = Clock::now();

    std::vector<FILE*> files;
    for (auto& p : chunks) {
        FILE* f = std::fopen(p.c_str(), "r");
        if (!f) throw std::runtime_error("Cannot open chunk: " + p);
        files.push_back(f);
    }

    auto cmp = [](const HeapEntry& a, const HeapEntry& b) { return a > b; };
    std::priority_queue<HeapEntry,
                        std::vector<HeapEntry>,
                        decltype(cmp)> pq(cmp);

    char lineBuf[65536];
    auto readLine = [&](FILE* f, std::string& out) -> bool {
        if (!std::fgets(lineBuf, sizeof(lineBuf), f)) return false;
        out = lineBuf;
        while (!out.empty() && (out.back() == '\n' || out.back() == '\r'))
            out.pop_back();
        return true;
    };

    for (int i = 0; i < (int)files.size(); ++i) {
        std::string line;
        if (readLine(files[i], line)) {
            HeapEntry e;
            e.fields  = parseCsvLine(line);
            e.key     = makeKey(e.fields, sortCol);
            e.fileIdx = i;
            e.reverse = reverse;
            pq.push(std::move(e));
        }
    }

    FILE* fout = std::fopen(outputFile.c_str(), "w");
    if (!fout) throw std::runtime_error("Cannot create output: " + outputFile);

    std::string hdr = joinCsv(headers) + "\n";
    std::fwrite(hdr.c_str(), 1, hdr.size(), fout);

    long long rowsWritten = 0;
    const long long REPORT = 1'000'000LL;

    while (!pq.empty()) {
        HeapEntry top = pq.top(); pq.pop();
        std::string s = joinCsv(top.fields) + "\n";
        std::fwrite(s.c_str(), 1, s.size(), fout);
        ++rowsWritten;

        if (rowsWritten % REPORT == 0) {
            std::printf("  [Merge] %lld rows merged...\n", rowsWritten);
            std::fflush(stdout);
        }

        std::string line;
        if (readLine(files[top.fileIdx], line)) {
            HeapEntry e;
            e.fields  = parseCsvLine(line);
            e.key     = makeKey(e.fields, sortCol);
            e.fileIdx = top.fileIdx;
            e.reverse = reverse;
            pq.push(std::move(e));
        }
    }

    std::fclose(fout);
    for (auto f : files) std::fclose(f);

    std::printf("  [Merge] Total rows written: %lld\n", rowsWritten);
    return Sec(Clock::now() - t0).count();
}

int main(int argc, char** argv)
{
    if (argc < 2) {
        std::cerr << "Usage: " << argv[0]
                  << " <input.csv> [output.txt] [-k col_index_or_name] [-r]\n";
        return 1;
    }

    std::string inputFile  = argv[1];
    std::string outputFile = "sorted.txt";
    std::string sortKeyArg = "0";
    bool        reverse    = false;

    for (int i = 2; i < argc; ++i) {
        if (std::strcmp(argv[i], "-o") == 0 && i+1 < argc) outputFile = argv[++i];
        else if (std::strcmp(argv[i], "-k") == 0 && i+1 < argc) sortKeyArg = argv[++i];
        else if (std::strcmp(argv[i], "-r") == 0) reverse = true;
        else if (outputFile == "sorted.txt" && argv[i][0] != '-') outputFile = argv[i];
    }

    try {
        long long inSize = (long long)fs::file_size(inputFile);
        long long chunkBytes = std::max((long long)(inSize * 0.09),
                                        (long long)(32LL * 1024 * 1024));

        std::ifstream peek(inputFile);
        std::string headerLine;
        std::getline(peek, headerLine);
        peek.close();
        auto headers = parseCsvLine(headerLine);

        int sortCol = 0;
        bool isNum  = true;
        for (char c : sortKeyArg) if (!std::isdigit(c)) { isNum = false; break; }

        if (isNum) {
            sortCol = std::stoi(sortKeyArg);
        } else {
            auto it = std::find(headers.begin(), headers.end(), sortKeyArg);
            if (it == headers.end())
                throw std::runtime_error("Column '" + sortKeyArg + "' not found.");
            sortCol = (int)(it - headers.begin());
        }

        std::printf("\n%s\n", std::string(60, '=').c_str());
        std::printf("[ExternalSort/C++] Input : %s  (%.3f GB)\n",
                    inputFile.c_str(), inSize / 1073741824.0);
        std::printf("[ExternalSort/C++] Output: %s\n", outputFile.c_str());
        std::printf("[ExternalSort/C++] Sort col: %d ('%s')  Reverse: %s\n",
                    sortCol, headers[sortCol].c_str(), reverse ? "yes" : "no");
        std::printf("[ExternalSort/C++] Chunk: %.1f MB  (%.1f%% of input)\n",
                    chunkBytes / 1048576.0, chunkBytes * 100.0 / inSize);
        std::printf("%s\n\n", std::string(60, '=').c_str());

        std::string tmpDir = fs::temp_directory_path().string() + "/ext_sort_cpp";
        fs::create_directories(tmpDir);

        std::printf("[Phase 1] Splitting & sorting chunks...\n");
        double splitTime = 0;
        std::vector<std::string> headersFull;
        auto chunks = splitPhase(inputFile, sortCol, chunkBytes,
                                 tmpDir, reverse, headersFull, splitTime);
        std::printf("[Phase 1] Done. %zu chunks in %.2fs\n\n", chunks.size(), splitTime);

        std::printf("[Phase 2] Merging chunks...\n");
        double mergeTime = mergePhase(chunks, headersFull, outputFile, sortCol, reverse);
        std::printf("[Phase 2] Done. Merge time: %.2fs\n\n", mergeTime);

        double total = splitTime + mergeTime;
        long long outSize = (long long)fs::file_size(outputFile);

        std::printf("%s\n", std::string(60, '=').c_str());
        std::printf("[ExternalSort/C++] COMPLETE\n");
        std::printf("  Split  time : %.2fs\n", splitTime);
        std::printf("  Merge  time : %.2fs\n", mergeTime);
        std::printf("  Total  time : %.2fs  (limit: 600s)\n", total);
        std::printf("  Memory usage: ~%.2f%% of input\n", chunkBytes * 100.0 / inSize);
        std::printf("  Output size : %.3f GB\n", outSize / 1073741824.0);
        std::printf("%s\n\n", std::string(60, '=').c_str());

        if (total > 600.0)
            std::fprintf(stderr, "WARNING: Total time exceeded 10-minute limit!\n");
            
        fs::remove_all(tmpDir);
        std::printf("[ExternalSort/C++] Temp files cleaned up.\n");

    } catch (const std::exception& ex) {
        std::fprintf(stderr, "ERROR: %s\n", ex.what());
        return 1;
    }

    return 0;
}
