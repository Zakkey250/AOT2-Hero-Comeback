#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <limits>
#include <mutex>
#include <new>
#include <string>
#include <unordered_map>
#include <vector>

#include "runtime_bridge.h"

namespace {

struct Buffer {
    const unsigned char* data;
    uint64_t length;
};

struct SceneModel {
    uint64_t offset;
    Buffer hidden;
};

struct OpenResource {
    Buffer buffer;
    uint64_t position;
    bool scene;
};

using MFCreateFileFn = HRESULT (WINAPI *)(int, int, int, LPCWSTR, void**);

struct Completion {
    LPOVERLAPPED_COMPLETION_ROUTINE callback;
    OVERLAPPED* request;
    DWORD transferred;
};

constexpr uint64_t MaximumData = 128ull * 1024 * 1024;
constexpr DWORD StartupWaitMs = 180000;
enum class State { Preparing, Ready, PassThrough };

std::wstring gamePath;
std::wstring backingPath;
std::array<std::vector<unsigned char>, 5> converted;
std::array<Buffer, 3> resources{};
std::vector<SceneModel> sceneModels;
uint64_t Offset(const OVERLAPPED& request);
std::array<std::atomic_bool, 3> opened{};
std::array<std::atomic_bool, 2> sceneLogged{};
std::mutex handlesMutex;
std::unordered_map<HANDLE, OpenResource> handles;
std::unordered_map<std::string, std::wstring> archiveRedirects;
std::atomic<State> state{State::Preparing};
std::atomic_bool initialized{false};
std::atomic_bool conversionStarted{false};
HANDLE preparationFinished = nullptr;

decltype(&CreateFileW) originalCreateW = nullptr;
decltype(&CreateFileA) originalCreateA = nullptr;
decltype(&ReadFile) originalRead = nullptr;
decltype(&ReadFileEx) originalReadEx = nullptr;
decltype(&SetFilePointerEx) originalSeek = nullptr;
decltype(&GetFileSizeEx) originalSize = nullptr;
decltype(&GetFileAttributesW) originalAttributes = nullptr;
decltype(&GetFileInformationByHandle) originalInformation = nullptr;
decltype(&CloseHandle) originalClose = nullptr;
decltype(&CreateFileW) originalCreateWLate = nullptr;
decltype(&CreateFileA) originalCreateALate = nullptr;
void** createWSlot = nullptr;
void** createASlot = nullptr;
std::atomic_bool lateHooksInstalled{false};
MFCreateFileFn originalMFCreateFile = nullptr;

void Log(const char* message) noexcept {
    SYSTEMTIME now{};
    GetLocalTime(&now);
    char line[1536];
    const int length = snprintf(line, sizeof(line), "%02u:%02u:%02u [%lu] %.1400s\r\n",
        now.wHour, now.wMinute, now.wSecond, GetCurrentProcessId(), message);
    if (length <= 0) return;
    try {
    const std::wstring logfile = gamePath + L"plugins\\HeroComebackRuntime.log";
    HANDLE file = CreateFileW(logfile.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    WriteFile(file, line, static_cast<DWORD>(length), &written, nullptr);
    CloseHandle(file);
    } catch (...) {
    }
}

std::string Narrow(const std::wstring& text) {
    const int size = WideCharToMultiByte(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()),
                                         nullptr, 0, nullptr, nullptr);
    if (size <= 0) return {};
    std::string result(static_cast<size_t>(size), '\0');
    WideCharToMultiByte(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()),
                        result.data(), size, nullptr, nullptr);
    return result;
}

std::wstring Widen(const std::string& text) {
    if (text.empty()) return {};
    const int size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(),
                                         static_cast<int>(text.size()), nullptr, 0);
    if (size <= 0) return {};
    std::wstring result(static_cast<size_t>(size), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(), static_cast<int>(text.size()),
                        result.data(), size);
    return result;
}

bool IsArchiveName(const wchar_t* path) {
    if (!path) return false;
    const wchar_t* base = path;
    for (const wchar_t* cursor = path; *cursor; ++cursor) {
        if (*cursor == L'\\' || *cursor == L'/') base = cursor + 1;
    }
    const size_t length = wcslen(base);
    return length >= 4 && _wcsicmp(base + length - 4, L".arc") == 0;
}

std::string LowerBaseName(const wchar_t* path) {
    const wchar_t* base = path;
    for (const wchar_t* cursor = path; *cursor; ++cursor) {
        if (*cursor == L'\\' || *cursor == L'/') base = cursor + 1;
    }
    std::string name = Narrow(base);
    for (char& value : name) {
        if (value >= 'A' && value <= 'Z') value = static_cast<char>(value + ('a' - 'A'));
    }
    return name;
}

int ResourceNumber(const wchar_t* name) {
    if (!name || state.load(std::memory_order_acquire) == State::PassThrough) return -1;
    const wchar_t* basename = name;
    for (const wchar_t* cursor = name; *cursor; ++cursor) {
        if (*cursor == L'\\' || *cursor == L'/') basename = cursor + 1;
    }
    if (_wcsicmp(basename, L"root.rdb") && _wcsicmp(basename, L"root.rdx") &&
        _wcsicmp(basename, L"0xfa10c271.fdata")) return -1;
    if (wcsncmp(name, L"\\\\?\\", 4) == 0) name += 4;
    wchar_t absolute[1024];
    const DWORD length = GetFullPathNameW(name, static_cast<DWORD>(std::size(absolute)), absolute, nullptr);
    if (!length || length >= std::size(absolute) || length <= gamePath.size() ||
        _wcsnicmp(absolute, gamePath.c_str(), gamePath.size()) != 0) return -1;
    const wchar_t* relative = absolute + gamePath.size();
    if (_wcsicmp(relative, L"asset\\fdata\\release\\root.rdb") == 0) return 0;
    if (_wcsicmp(relative, L"asset\\fdata\\release\\root.rdx") == 0) return 1;
    if (_wcsicmp(relative, L"asset\\fdata\\release\\0xfa10c271.fdata") == 0) return 2;
    return -1;
}

bool WaitForPreparation() {
    State current = state.load(std::memory_order_acquire);
    if (current != State::Preparing) return current == State::Ready;
    if (WaitForSingleObject(preparationFinished, StartupWaitMs) != WAIT_OBJECT_0) {
        if (state.compare_exchange_strong(current, State::PassThrough, std::memory_order_acq_rel)) {
            Log("Conversion timed out; using the original resource provider for this run");
            SetEvent(preparationFinished);
        }
    }
    return state.load(std::memory_order_acquire) == State::Ready;
}

bool UseAppearance(int resource) {
    if (resource < 0 || resource > 2) return false;
    if (state.load(std::memory_order_acquire) == State::Preparing && resource != 2) WaitForPreparation();
    return state.load(std::memory_order_acquire) == State::Ready;
}

bool ReadOnly(DWORD access, DWORD disposition) {
    constexpr DWORD ReadMask = GENERIC_READ | FILE_READ_DATA | FILE_READ_EA | FILE_READ_ATTRIBUTES |
                               READ_CONTROL | SYNCHRONIZE;
    return disposition == OPEN_EXISTING && (access & ~ReadMask) == 0;
}

HANDLE OpenMemoryHandle(const Buffer& buffer, bool scene, DWORD flags) {
    const HANDLE handle = CreateFileW(backingPath.c_str(), GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
        FILE_ATTRIBUTE_NORMAL | (flags & FILE_FLAG_OVERLAPPED), nullptr);
    if (handle == INVALID_HANDLE_VALUE) return handle;
    try {
        std::lock_guard lock(handlesMutex);
        handles.emplace(handle, OpenResource{buffer, 0, scene});
    } catch (...) {
        CloseHandle(handle);
        SetLastError(ERROR_NOT_ENOUGH_MEMORY);
        return INVALID_HANDLE_VALUE;
    }
    return handle;
}

HANDLE OpenResourceHandle(int resource, DWORD flags) {
    const HANDLE handle = OpenMemoryHandle(resources[resource], resource == 2, flags);
    if (handle == INVALID_HANDLE_VALUE) return handle;
    if (!opened[resource].exchange(true)) {
        constexpr const char* messages[] = {"Read effective resource index from RAM",
            "Read effective container directory from RAM", "Opened converted AOT2 appearance from RAM"};
        Log(messages[resource]);
    }
    return handle;
}

HANDLE OpenPatchedArchive(LPCWSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                          DWORD disposition, DWORD flags, HANDLE templateFile) {
    if (!IsArchiveName(path)) return INVALID_HANDLE_VALUE;
    if (state.load(std::memory_order_acquire) == State::Preparing) WaitForPreparation();
    if (state.load(std::memory_order_acquire) != State::Ready) return INVALID_HANDLE_VALUE;
    const std::string name = LowerBaseName(path);
    const auto it = archiveRedirects.find(name);
    if (it == archiveRedirects.end()) return INVALID_HANDLE_VALUE;
    const HANDLE handle = originalCreateW(it->second.c_str(), access, share, security, disposition, flags, templateFile);
    if (handle != INVALID_HANDLE_VALUE) {
        char line[1400];
        snprintf(line, sizeof(line), "Served patched archive %s from the runtime cache", name.c_str());
        Log(line);
    }
    return handle;
}

HANDLE WINAPI CreateW(LPCWSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                     DWORD disposition, DWORD flags, HANDLE templateFile) {
    const bool read = ReadOnly(access, disposition);
    const int resource = read ? ResourceNumber(path) : -1;
    if (UseAppearance(resource)) return OpenResourceHandle(resource, flags);
    if (read) {
        const HANDLE patched = OpenPatchedArchive(path, access, share, security, disposition, flags, templateFile);
        if (patched != INVALID_HANDLE_VALUE) return patched;
    }
    return originalCreateW(path, access, share, security, disposition, flags, templateFile);
}

HANDLE WINAPI CreateA(LPCSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                     DWORD disposition, DWORD flags, HANDLE templateFile) {
    wchar_t wide[1024];
    if (path && ReadOnly(access, disposition) &&
        MultiByteToWideChar(CP_ACP, 0, path, -1, wide, static_cast<int>(std::size(wide)))) {
        const int resource = ResourceNumber(wide);
        if (UseAppearance(resource)) return OpenResourceHandle(resource, flags);
        const HANDLE patched = OpenPatchedArchive(wide, access, share, security, disposition, flags, templateFile);
        if (patched != INVALID_HANDLE_VALUE) return patched;
    }
    return originalCreateA(path, access, share, security, disposition, flags, templateFile);
}

/* Outfit Framework's plugin re-hooks CreateFileW/CreateFileA in its AOT3Plugin_Init to serve its
 * own copy of root.rdb/root.rdx, and its hook lands above the early hooks installed in DllMain.  The
 * Mod Loader calls early plugin Init callbacks in load order, so this installation happens later,
 * while the game is still waiting for conversion.  Wrapping the then-current imports puts us in
 * front of that hook: root.rdb/root.rdx/container come from our memory buffers, and every other
 * path is delegated to the framework hook (which delegates non-index paths to our early hook). */
HANDLE WINAPI CreateWLate(LPCWSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                          DWORD disposition, DWORD flags, HANDLE templateFile) {
    const bool read = ReadOnly(access, disposition);
    const int resource = read ? ResourceNumber(path) : -1;
    if (resource >= 0 && UseAppearance(resource)) return OpenResourceHandle(resource, flags);
    return originalCreateWLate(path, access, share, security, disposition, flags, templateFile);
}

HANDLE WINAPI CreateALate(LPCSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                          DWORD disposition, DWORD flags, HANDLE templateFile) {
    wchar_t wide[1024];
    if (path && ReadOnly(access, disposition) &&
        MultiByteToWideChar(CP_ACP, 0, path, -1, wide, static_cast<int>(std::size(wide)))) {
        const int resource = ResourceNumber(wide);
        if (resource >= 0 && UseAppearance(resource)) return OpenResourceHandle(resource, flags);
    }
    return originalCreateALate(path, access, share, security, disposition, flags, templateFile);
}

void InstallLateRootHooks() {
    if (lateHooksInstalled.exchange(true)) return;
    if (!createWSlot || !createASlot) {
        Log("The CreateFileW/CreateFileA import slots were not found");
        return;
    }
    const void* currentW = *createWSlot;
    const void* currentA = *createASlot;
    if (!currentW || !currentA) {
        Log("The CreateFileW/CreateFileA imports are empty");
        return;
    }
    originalCreateWLate = reinterpret_cast<decltype(originalCreateWLate)>(const_cast<void*>(currentW));
    originalCreateALate = reinterpret_cast<decltype(originalCreateALate)>(const_cast<void*>(currentA));
    DWORD old;
    if (!VirtualProtect(createWSlot, sizeof(void*), PAGE_READWRITE, &old)) {
        Log("The CreateFileW import slot is not writable");
        return;
    }
    InterlockedExchangePointer(createWSlot, reinterpret_cast<void*>(CreateWLate));
    DWORD unused;
    VirtualProtect(createWSlot, sizeof(void*), old, &unused);
    if (!VirtualProtect(createASlot, sizeof(void*), PAGE_READWRITE, &old)) {
        VirtualProtect(createWSlot, sizeof(void*), PAGE_READWRITE, &unused);
        InterlockedExchangePointer(createWSlot, const_cast<void*>(currentW));
        VirtualProtect(createWSlot, sizeof(void*), old, &unused);
        Log("The CreateFileA import slot is not writable");
        return;
    }
    InterlockedExchangePointer(createASlot, reinterpret_cast<void*>(CreateALate));
    VirtualProtect(createASlot, sizeof(void*), old, &unused);
    Log("Installed the late CreateFileW/CreateFileA hooks for the AOT2 resource files");
}

uint64_t Offset(const OVERLAPPED& request) {
    return (static_cast<uint64_t>(request.OffsetHigh) << 32) | request.Offset;
}

struct Area {
    unsigned char stage;
    uint32_t hub;
    bool AtHeadquarters() const {
        if ((stage == 1 || stage == 30 || stage == 31) && hub >= 2 && hub <= 4) return hub == 3;
        return stage == 30;
    }
};

Area ReadArea() {
    constexpr uintptr_t SaveRootRva = 0x3F675D8;
    constexpr uintptr_t StageOffset = 0x2F3B0;
    constexpr uintptr_t HubAreaOffset = 0x2D450;
    const auto module = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    const auto process = GetCurrentProcess();
    uintptr_t root = 0;
    Area result{};
    if (ReadProcessMemory(process, reinterpret_cast<void*>(module + SaveRootRva), &root, sizeof(root), nullptr) && root) {
        ReadProcessMemory(process, reinterpret_cast<void*>(root + StageOffset), &result.stage, sizeof(result.stage), nullptr);
        ReadProcessMemory(process, reinterpret_cast<void*>(root + HubAreaOffset), &result.hub, sizeof(result.hub), nullptr);
    }
    return result;
}

DWORD Copy(const Buffer& buffer, bool scene, uint64_t offset, void* out, DWORD requested) {
    if (offset >= buffer.length || !requested) return 0;
    const DWORD count = static_cast<DWORD>(std::min<uint64_t>(buffer.length - offset, requested));
    std::memcpy(out, buffer.data + offset, count);
    if (scene) {
        for (const auto& model : sceneModels) {
            const uint64_t begin = std::max(offset, model.offset);
            const uint64_t end = std::min(offset + count, model.offset + model.hidden.length);
            if (begin >= end) continue;
            const Area area = ReadArea();
            const bool hide = area.AtHeadquarters();
            if (!sceneLogged[hide].exchange(true)) {
                char line[128];
                snprintf(line, sizeof(line), "Loaded appearance with cape %s (stage %u, hub %u)",
                         hide ? "hidden" : "visible", area.stage, area.hub);
                Log(line);
            }
            if (hide) std::memcpy(static_cast<unsigned char*>(out) + (begin - offset),
                                  model.hidden.data + (begin - model.offset), end - begin);
        }
    }
    return count;
}

BOOL WINAPI Read(HANDLE file, LPVOID out, DWORD requested, LPDWORD transferred, LPOVERLAPPED request) {
    DWORD count = 0;
    {
        std::unique_lock lock(handlesMutex);
        const auto it = handles.find(file);
        if (it == handles.end()) {
            lock.unlock();
            return originalRead(file, out, requested, transferred, request);
        }
        count = Copy(it->second.buffer, it->second.scene, request ? Offset(*request) : it->second.position,
                     out, requested);
        if (!request) it->second.position += count;
    }
    if (transferred) *transferred = count;
    if (request) {
        request->Internal = 0;
        request->InternalHigh = count;
        const auto event = reinterpret_cast<ULONG_PTR>(request->hEvent) & ~ULONG_PTR(1);
        if (event) SetEvent(reinterpret_cast<HANDLE>(event));
    }
    return TRUE;
}

void CALLBACK Complete(ULONG_PTR pointer) {
    auto* pending = reinterpret_cast<Completion*>(pointer);
    const Completion done = *pending;
    delete pending;
    done.callback(ERROR_SUCCESS, done.transferred, done.request);
}

BOOL WINAPI ReadEx(HANDLE file, LPVOID out, DWORD requested, LPOVERLAPPED request,
                   LPOVERLAPPED_COMPLETION_ROUTINE callback) {
    Buffer buffer{};
    bool scene = false;
    bool found = false;
    {
        std::lock_guard lock(handlesMutex);
        const auto it = handles.find(file);
        if (it != handles.end()) {
            buffer = it->second.buffer;
            scene = it->second.scene;
            found = true;
        }
    }
    if (!found) return originalReadEx(file, out, requested, request, callback);
    if (!request || !callback) {
        SetLastError(ERROR_INVALID_PARAMETER);
        return FALSE;
    }
    auto* pending = new (std::nothrow) Completion{callback, request, 0};
    if (!pending) {
        SetLastError(ERROR_NOT_ENOUGH_MEMORY);
        return FALSE;
    }
    pending->transferred = Copy(buffer, scene, Offset(*request), out, requested);
    request->Internal = 0;
    request->InternalHigh = pending->transferred;
    if (QueueUserAPC(Complete, GetCurrentThread(), reinterpret_cast<ULONG_PTR>(pending))) return TRUE;
    delete pending;
    return FALSE;
}

HRESULT WINAPI CreateFileMedia(int access, int openMode, int flags, LPCWSTR url, void** out) {
    if (!originalMFCreateFile) return E_FAIL;
    if (access == 1 && openMode == 0 && url && out && IsArchiveName(url)) {
        if (state.load(std::memory_order_acquire) == State::Preparing) WaitForPreparation();
        if (state.load(std::memory_order_acquire) == State::Ready) {
            const std::string name = LowerBaseName(url);
            const auto it = archiveRedirects.find(name);
            if (it != archiveRedirects.end()) {
                const HRESULT result = originalMFCreateFile(access, openMode, flags, it->second.c_str(), out);
                if (SUCCEEDED(result)) {
                    char line[1400];
                    snprintf(line, sizeof(line), "Served patched archive %s from the runtime cache", name.c_str());
                    Log(line);
                    return result;
                }
            }
        }
    }
    return originalMFCreateFile(access, openMode, flags, url, out);
}

BOOL WINAPI Seek(HANDLE file, LARGE_INTEGER move, PLARGE_INTEGER result, DWORD origin) {
    std::unique_lock lock(handlesMutex);
    const auto it = handles.find(file);
    if (it == handles.end()) {
        lock.unlock();
        return originalSeek(file, move, result, origin);
    }
    uint64_t base;
    switch (origin) {
        case FILE_BEGIN: base = 0; break;
        case FILE_CURRENT: base = it->second.position; break;
        case FILE_END: base = it->second.buffer.length; break;
        default: SetLastError(ERROR_INVALID_PARAMETER); return FALSE;
    }
    if (move.QuadPart < 0) {
        const uint64_t distance = uint64_t(-(move.QuadPart + 1)) + 1;
        if (distance > base) {
            SetLastError(ERROR_NEGATIVE_SEEK);
            return FALSE;
        }
        base -= distance;
    } else {
        if (uint64_t(move.QuadPart) > uint64_t(std::numeric_limits<int64_t>::max()) - base) {
            SetLastError(ERROR_INVALID_PARAMETER);
            return FALSE;
        }
        base += uint64_t(move.QuadPart);
    }
    it->second.position = base;
    if (result) result->QuadPart = static_cast<int64_t>(base);
    return TRUE;
}

BOOL WINAPI Size(HANDLE file, PLARGE_INTEGER result) {
    {
        std::lock_guard lock(handlesMutex);
        const auto it = handles.find(file);
        if (it != handles.end()) {
            result->QuadPart = static_cast<int64_t>(it->second.buffer.length);
            return TRUE;
        }
    }
    return originalSize(file, result);
}

DWORD WINAPI Attributes(LPCWSTR path) {
    return state.load(std::memory_order_acquire) == State::Ready && ResourceNumber(path) >= 0
        ? FILE_ATTRIBUTE_NORMAL : originalAttributes(path);
}

BOOL WINAPI Information(HANDLE file, LPBY_HANDLE_FILE_INFORMATION info) {
    const BOOL result = originalInformation(file, info);
    if (!result) return result;
    std::lock_guard lock(handlesMutex);
    const auto it = handles.find(file);
    if (it != handles.end()) {
        const uint64_t size = it->second.buffer.length;
        info->nFileSizeHigh = static_cast<DWORD>(size >> 32);
        info->nFileSizeLow = static_cast<DWORD>(size);
    }
    return result;
}

BOOL WINAPI Close(HANDLE file) {
    {
        std::lock_guard lock(handlesMutex);
        handles.erase(file);
    }
    return originalClose(file);
}

struct Import {
    const char* module;
    const char* name;
    void* replacement;
    void* original;
    void** slot;
    bool required;
};

const IMAGE_NT_HEADERS64* SupportedGame() {
    auto* base = reinterpret_cast<unsigned char*>(GetModuleHandleW(nullptr));
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0) return nullptr;
    auto* pe = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (pe->Signature != IMAGE_NT_SIGNATURE || pe->FileHeader.TimeDateStamp != 0x6B06AA53 ||
        pe->OptionalHeader.SizeOfImage != 0x0435C000) return nullptr;
    return pe;
}

bool AttachToGame(const IMAGE_NT_HEADERS64* pe) {
    auto* base = reinterpret_cast<unsigned char*>(GetModuleHandleW(nullptr));
    std::array imports = {
        Import{"kernel32.dll", "CreateFileW", reinterpret_cast<void*>(CreateW), nullptr, nullptr, true},
        Import{"kernel32.dll", "CreateFileA", reinterpret_cast<void*>(CreateA), nullptr, nullptr, true},
        Import{"kernel32.dll", "ReadFile", reinterpret_cast<void*>(Read), nullptr, nullptr, true},
        Import{"kernel32.dll", "ReadFileEx", reinterpret_cast<void*>(ReadEx), nullptr, nullptr, true},
        Import{"kernel32.dll", "SetFilePointerEx", reinterpret_cast<void*>(Seek), nullptr, nullptr, true},
        Import{"kernel32.dll", "GetFileSizeEx", reinterpret_cast<void*>(Size), nullptr, nullptr, true},
        Import{"kernel32.dll", "GetFileAttributesW", reinterpret_cast<void*>(Attributes), nullptr, nullptr, true},
        Import{"kernel32.dll", "GetFileInformationByHandle", reinterpret_cast<void*>(Information), nullptr, nullptr, true},
        Import{"kernel32.dll", "CloseHandle", reinterpret_cast<void*>(Close), nullptr, nullptr, true},
        Import{"mfplat.dll", "MFCreateFile", reinterpret_cast<void*>(CreateFileMedia), nullptr, nullptr, false},
    };
    const auto rva = pe->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    for (auto* descriptor = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + rva); descriptor->Name; ++descriptor) {
        if (!descriptor->OriginalFirstThunk) continue;
        const char* module = reinterpret_cast<char*>(base + descriptor->Name);
        auto* names = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + descriptor->OriginalFirstThunk);
        auto* addresses = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + descriptor->FirstThunk);
        for (; names->u1.AddressOfData; ++names, ++addresses) {
            if (IMAGE_SNAP_BY_ORDINAL64(names->u1.Ordinal)) continue;
            auto* entry = reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + names->u1.AddressOfData);
            for (auto& import : imports) {
                if (_stricmp(module, import.module) == 0 && std::strcmp(entry->Name, import.name) == 0) {
                    import.slot = reinterpret_cast<void**>(&addresses->u1.Function);
                    import.original = *import.slot;
                }
            }
        }
    }
    for (const auto& import : imports) if (import.required && !import.slot) return false;
    originalCreateW = reinterpret_cast<decltype(originalCreateW)>(imports[0].original);
    originalCreateA = reinterpret_cast<decltype(originalCreateA)>(imports[1].original);
    originalRead = reinterpret_cast<decltype(originalRead)>(imports[2].original);
    originalReadEx = reinterpret_cast<decltype(originalReadEx)>(imports[3].original);
    originalSeek = reinterpret_cast<decltype(originalSeek)>(imports[4].original);
    originalSize = reinterpret_cast<decltype(originalSize)>(imports[5].original);
    originalAttributes = reinterpret_cast<decltype(originalAttributes)>(imports[6].original);
    originalInformation = reinterpret_cast<decltype(originalInformation)>(imports[7].original);
    originalClose = reinterpret_cast<decltype(originalClose)>(imports[8].original);
    originalMFCreateFile = imports[9].slot
        ? reinterpret_cast<MFCreateFileFn>(imports[9].original) : nullptr;
    for (auto& import : imports) {
        if (!import.slot) continue;
        DWORD old;
        if (!VirtualProtect(import.slot, sizeof(void*), PAGE_READWRITE, &old)) return false;
        InterlockedExchangePointer(import.slot, import.replacement);
        DWORD unused;
        VirtualProtect(import.slot, sizeof(void*), old, &unused);
    }
    createWSlot = imports[0].slot;
    createASlot = imports[1].slot;
    return true;
}

bool Publish(const char* const* data, const size_t* sizes) noexcept {
    if (state.load(std::memory_order_acquire) != State::Preparing) return false;
    constexpr std::array signatures = {"_DRK0000", "", "PDRK0000"};
    for (size_t i = 0; i < resources.size(); ++i) {
        if (sizes[i] < 8 || sizes[i] > MaximumData) return false;
        if (i != 1 && std::memcmp(data[i], signatures[i], 8) != 0) return false;
    }
    if (sizes[1] % 8 || sizes[4] > MaximumData) return false;
    if (sizes[3] && (sizes[3] < 12 || sizes[3] > MaximumData ||
        std::memcmp(data[3], "AOT2RED1", 8) != 0)) return false;
    try {
        std::array<std::vector<unsigned char>, 5> buffers;
        for (size_t i = 0; i < buffers.size(); ++i) buffers[i].assign(data[i], data[i] + sizes[i]);
        std::vector<SceneModel> patches;
        size_t cursor = 0;
        uint64_t previousEnd = 16;
        while (cursor < sizes[4]) {
            uint64_t range[2]{};
            if (sizes[4] - cursor < sizeof(range)) return false;
            std::memcpy(range, buffers[4].data() + cursor, sizeof(range));
            cursor += sizeof(range);
            const auto offset = range[0], length = range[1];
            if (offset < previousEnd || offset % 16 || offset > sizes[2] || length < 56 ||
                length > sizes[2] - offset || length > sizes[4] - cursor ||
                std::memcmp(buffers[4].data() + cursor, "IDRK0000", 8) != 0) return false;
            patches.push_back({offset, {buffers[4].data() + cursor, length}});
            previousEnd = offset + length;
            cursor += static_cast<size_t>(length);
        }
        if (!patches.empty() && patches.size() != 4) return false;
        std::unordered_map<std::string, std::wstring> redirects;
        if (sizes[3]) {
            const unsigned char* blob = buffers[3].data();
            uint32_t count = 0;
            std::memcpy(&count, blob + 8, sizeof(count));
            size_t position = 12;
            for (uint32_t group = 0; group < count; ++group) {
                uint32_t aliases = 0;
                if (position + 4 > sizes[3]) return false;
                std::memcpy(&aliases, blob + position, 4);
                position += 4;
                std::vector<std::string> names;
                names.reserve(aliases);
                for (uint32_t alias = 0; alias < aliases; ++alias) {
                    uint32_t length = 0;
                    if (position + 4 > sizes[3]) return false;
                    std::memcpy(&length, blob + position, 4);
                    position += 4;
                    if (!length || length > 260 || position + length > sizes[3]) return false;
                    std::string name(reinterpret_cast<const char*>(blob + position), length);
                    position += length;
                    for (char& value : name) {
                        if (value >= 'A' && value <= 'Z') value = static_cast<char>(value + ('a' - 'A'));
                    }
                    names.push_back(std::move(name));
                }
                uint32_t pathLength = 0;
                if (position + 4 > sizes[3]) return false;
                std::memcpy(&pathLength, blob + position, 4);
                position += 4;
                if (!pathLength || pathLength > 4096 || position + pathLength > sizes[3]) return false;
                const std::string encoded(reinterpret_cast<const char*>(blob + position), pathLength);
                position += pathLength;
                const std::wstring target = Widen(encoded);
                if (target.empty()) return false;
                for (const auto& name : names) redirects[name] = target;
            }
        }
        converted.swap(buffers);
        sceneModels.swap(patches);
        archiveRedirects.swap(redirects);
        for (size_t i = 0; i < resources.size(); ++i) resources[i] = {converted[i].data(), converted[i].size()};
        InstallLateRootHooks();
        State current = State::Preparing;
        if (state.compare_exchange_strong(current, State::Ready, std::memory_order_acq_rel)) {
            Log(sizes[3] ? "Dynamic appearance and equipment provider ready" : "Dynamic appearance provider ready");
            SetEvent(preparationFinished);
            return true;
        }
        converted.swap(buffers);
    } catch (...) {
    }
    return false;
}

DWORD WINAPI PrepareAppearance(void*) noexcept {
    try {
        const std::wstring directory = gamePath + L"plugins\\HeroComebackRuntime";
        const std::wstring path = directory + L"\\HeroConverter.dll";
        if (GetModuleHandleW(L"python312.dll") || GetModuleHandleW(L"python3.dll")) {
            Log("A different Python instance is already loaded");
        } else {
            const HMODULE bridge = LoadLibraryExW(path.c_str(), nullptr,
                LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
            if (!bridge) {
                char error[100];
                snprintf(error, sizeof(error), "Could not load HeroConverter.dll (Windows error %lu)", GetLastError());
                Log(error);
            } else {
                const auto convert = reinterpret_cast<HeroConvert>(GetProcAddress(bridge, "HeroConvertAppearance"));
                if (convert && convert(gamePath.c_str(), directory.c_str(), Publish, Log)) return 0;
            }
        }
    } catch (...) {
        Log("Could not start the appearance converter");
    }
    State current = State::Preparing;
    if (state.compare_exchange_strong(current, State::PassThrough, std::memory_order_acq_rel))
        Log("Using the original resource provider for this run");
    SetEvent(preparationFinished);
    return 0;
}

bool InitializePlugin() {
    wchar_t path[1024];
    const DWORD length = GetModuleFileNameW(nullptr, path, static_cast<DWORD>(std::size(path)));
    if (!length || length >= std::size(path)) return false;
    gamePath.assign(path, length);
    gamePath.resize(gamePath.find_last_of(L'\\') + 1);
    const auto* pe = SupportedGame();
    if (!pe) {
        Log("Unsupported AOT3 executable");
        return false;
    }
    backingPath = gamePath + L"asset\\fdata\\release\\root.rdb";
    preparationFinished = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!preparationFinished || !AttachToGame(pe)) {
        state.store(State::PassThrough, std::memory_order_release);
        if (preparationFinished) SetEvent(preparationFinished);
        Log("Could not attach to AOT3 resource I/O");
        return false;
    }
    return true;
}

} // namespace

extern "C" __declspec(dllexport) int __cdecl AOT3Plugin_EarlyLoad(void) {
    if (initialized.exchange(true)) return 1;
    if (!InitializePlugin()) {
        initialized.store(false);
        return 0;
    }
    return 1;
}

extern "C" __declspec(dllexport) void __cdecl AOT3Plugin_Init(int version) {
    if (version != 1) return;
    if (!initialized.exchange(true) && !InitializePlugin()) return;
    if (conversionStarted.exchange(true)) return;
    Log("Starting in-process AOT2 appearance and equipment conversion");
    if (!QueueUserWorkItem(PrepareAppearance, nullptr, WT_EXECUTELONGFUNCTION)) {
        state.store(State::PassThrough, std::memory_order_release);
        SetEvent(preparationFinished);
        Log("Could not schedule the appearance converter");
    }
}

extern "C" BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(module);
        AOT3Plugin_EarlyLoad();
    }
    return TRUE;
}
