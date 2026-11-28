/* GOG x64 1.6.1. Keeps the vendor executable unchanged on disk. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>

enum {
    BUILTIN_COUNT = 16,
    GUID_TO_INFO = 0xF1A390,
    NAME_TO_GUID = 0xF1A400,
    SET_INDEX = 0xF60550,
    SET_GUID = 0xF604F0,
    DISCOVER_PACKS = 0xF5C300,
    MAKE_NAME = 0xE537B0,
    MANAGER_SLOT = 0x2A858C0,
    BUILTIN_TABLE = 0x1D6E270,
    EMPTY_GUID = 0x2981A98,
    EMPTY_NAME = 0x2981AA8,
    JUMP_SIZE = 14
};

typedef struct {
    unsigned char guid[16];
    uintptr_t name;
    const char *iso;
    const wchar_t *label;
    unsigned char options[8];
} LanguageInfo;
_Static_assert(sizeof(LanguageInfo) == 48, "Windows language descriptor layout");
_Static_assert(sizeof(wchar_t) == 2, "Windows labels store UTF-16");

typedef struct {
    unsigned char guid[16];
    const unsigned char *object;
    uintptr_t link;
} Entry;
_Static_assert(sizeof(Entry) == 32, "Windows language registration layout");

typedef struct {
    uint32_t rva;
    void *replacement;
    const unsigned char *expected;
    size_t length;
    unsigned char *original;
} Redirect;

typedef struct {
    unsigned char guid[16];
    const char *name;
    const char *reference;
    const char *iso;
    const wchar_t *label;
} LocaleDefinition;

static const LocaleDefinition locale_definitions[] = {
#ifdef FROSTPUNK_LOCALE_REGISTRY_HEADER
#include FROSTPUNK_LOCALE_REGISTRY_HEADER
#else
    {{0x9e,0xc3,0xaf,0x35,0x6d,0x50,0xf9,0x5b,0xa7,0x69,0x87,0xa9,0x4f,0xb4,0xb8,0x52},
     "RussianVN", "Russian", "ru", L"\u0420\u0443\u0441\u0441\u043a\u0438\u0439 (VN)"},
#endif
};
enum { VN_COUNT = sizeof locale_definitions / sizeof *locale_definitions };
_Static_assert(VN_COUNT > 0 && VN_COUNT <= 256 - BUILTIN_COUNT, "Custom locale count");

static unsigned char *game;
static const unsigned char *initializing_manager;
static LanguageInfo custom_info[VN_COUNT];
static BOOL custom_ready[VN_COUNT];
static SRWLOCK metadata_lock = SRWLOCK_INIT;
static void (*discover_original)(void *);
static void (*set_index_original)(void *, unsigned);

static void trace(const char *message) {
    wchar_t path[MAX_PATH];
    DWORD length = GetTempPathW(MAX_PATH, path);
    const wchar_t name[] = L"Frostpunk-VN-Windows-Bridge.log";
    if (!length || length >= MAX_PATH - sizeof(name) / sizeof(*name)) return;
    memcpy(path + length, name, sizeof(name));
    HANDLE out = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                             NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (out == INVALID_HANDLE_VALUE) return;
    DWORD written;
    WriteFile(out, message, (DWORD)strlen(message), &written, NULL);
    CloseHandle(out);
}

static const Entry *entries(unsigned *count) {
    const unsigned char *manager = *(const unsigned char **)(game + MANAGER_SLOT);
    if (!manager) manager = initializing_manager;
    *count = manager ? *(const unsigned *)(manager + 0x70) : 0;
    if (*count < BUILTIN_COUNT || *count > 256) {
        *count = 0;
        return NULL;
    }
    const Entry *table = *(const Entry *const *)(manager + 0x68);
    if (!table) *count = 0;
    return table;
}

static const LanguageInfo *builtin_name(uintptr_t name) {
    if (name == *(const uintptr_t *)(game + EMPTY_NAME)) return NULL;
    const LanguageInfo *const *table = (const LanguageInfo *const *)(game + BUILTIN_TABLE);
    for (unsigned i = 0; i < BUILTIN_COUNT; i++) {
        if (table[i]->name == name) return table[i];
    }
    return NULL;
}

static const LanguageInfo *describe_entry(const Entry *entry) {
    if (!entry->object) return NULL;
    unsigned index = 0;
    while (index < VN_COUNT && memcmp(entry->guid, locale_definitions[index].guid, sizeof entry->guid) != 0) {
        index++;
    }
    if (index == VN_COUNT) return NULL;
    const LocaleDefinition *definition = locale_definitions + index;
    const char *name = *(const char *const *)(entry->object + 8);
    const unsigned char *header = *(const unsigned char *const *)(entry->object + 0x18);
    if (!name || strcmp(name, definition->name) != 0 || !header) return NULL;
    const wchar_t *label = *(const wchar_t *const *)(header + 0x38);
    if (!label || wcscmp(label, definition->label) != 0) return NULL;

    AcquireSRWLockExclusive(&metadata_lock);
    LanguageInfo *info = custom_info + index;
    if (!custom_ready[index]) {
        void (*make_name)(uintptr_t *, const char *) = (void *)(game + MAKE_NAME);
        uintptr_t reference_name = 0;
        make_name(&reference_name, definition->reference);
        const LanguageInfo *reference = builtin_name(reference_name);
        if (reference) {
            *info = *reference;
            memcpy(info->guid, definition->guid, sizeof info->guid);
            info->name = 0;
            make_name(&info->name, definition->name);
            info->iso = definition->iso;
            // The descriptor lives for the process. Pack header storage can be reloaded.
            info->label = definition->label;
            custom_ready[index] = info->name != 0;
        }
    }
    const LanguageInfo *result = custom_ready[index] ? info : NULL;
    ReleaseSRWLockExclusive(&metadata_lock);
    return result;
}

static const LanguageInfo *guid_to_info(const unsigned char *guid) {
    if (!guid || memcmp(guid, game + EMPTY_GUID, 16) == 0) return NULL;
    const LanguageInfo *const *builtins = (const LanguageInfo *const *)(game + BUILTIN_TABLE);
    for (unsigned i = 0; i < BUILTIN_COUNT; i++) {
        if (memcmp(builtins[i]->guid, guid, 16) == 0) return builtins[i];
    }
    unsigned count;
    const Entry *table = entries(&count);
    for (unsigned i = BUILTIN_COUNT; i < count; i++) {
        if (memcmp(table[i].guid, guid, 16) == 0) return describe_entry(table + i);
    }
    return NULL;
}

static const LanguageInfo *name_to_guid(const uintptr_t *name) {
    const LanguageInfo *builtin = builtin_name(*name);
    if (builtin) return builtin;
    unsigned count;
    const Entry *table = entries(&count);
    for (unsigned i = BUILTIN_COUNT; i < count; i++) {
        const LanguageInfo *info = describe_entry(table + i);
        if (info && info->name == *name) return info;
    }
    return NULL;
}

static void discover_packs(void *manager) {
    // The first config lookup runs before the engine publishes its manager.
    initializing_manager = manager;
    discover_original(manager);
}

static void set_index(void *settings, unsigned index) {
    if (index < BUILTIN_COUNT) {
        set_index_original(settings, index);
        return;
    }
    unsigned count;
    const Entry *table = entries(&count);
    if (index >= count || !describe_entry(table + index)) return;
    ((void (*)(void *, const unsigned char *))(game + SET_GUID))(settings, table[index].guid);
    trace("VN locale selected by the game settings controller\r\n");
}

static void write_jump(unsigned char *out, const void *destination) {
    const unsigned char header[] = {0xff, 0x25, 0, 0, 0, 0};
    memcpy(out, header, sizeof header);
    memcpy(out + sizeof header, &destination, sizeof destination);
}

static BOOL write_code(unsigned char *at, const void *data, size_t size) {
    DWORD previous, unused;
    if (!VirtualProtect(at, size, PAGE_EXECUTE_READWRITE, &previous)) return FALSE;
    memcpy(at, data, size);
    FlushInstructionCache(GetCurrentProcess(), at, size);
    return VirtualProtect(at, size, previous, &unused);
}

static BOOL bind_game(void) {
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)game;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew >= 4096) return FALSE;
    const IMAGE_NT_HEADERS64 *pe = (const IMAGE_NT_HEADERS64 *)(game + dos->e_lfanew);
    return pe->Signature == IMAGE_NT_SIGNATURE && pe->FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64
        && pe->FileHeader.TimeDateStamp == 0x6a466474 && pe->OptionalHeader.SizeOfImage == 0x4505000;
}

static BOOL install_redirects(void) {
    static const unsigned char info[] = {0x48,0x89,0x5c,0x24,0x08,0x48,0x89,0x74,0x24,0x10,0x48,0x89,0x7c,0x24,0x18};
    static const unsigned char name[] = {0x4c,0x8b,0x01,0x4c,0x3b,0x05,0x9e,0x76,0xa6,0x01,0x74,0x1d,0x33,0xc0};
    static const unsigned char index[] = {0x48,0x83,0xec,0x28,0x48,0x63,0xc2,0xb9,0x10,0,0,0,0x48,0x3b,0xc1};
    static const unsigned char discover[] = {0x48,0x8b,0xc4,0x55,0x41,0x54,0x41,0x55,0x41,0x56,0x41,0x57,0x48,0x8d,0xa8,0x28,0xfb,0xff,0xff};
    // Only the two original prefixes below are executed in trampolines.
    // Each ends on an instruction boundary and contains no RIP-relative operands.
    unsigned char *trampolines = VirtualAlloc(NULL, 128, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!trampolines) return FALSE;
    Redirect redirects[] = {
        {GUID_TO_INFO, guid_to_info, info, sizeof info, NULL},
        {NAME_TO_GUID, name_to_guid, name, sizeof name, NULL},
        {SET_INDEX, set_index, index, sizeof index, trampolines},
        {DISCOVER_PACKS, discover_packs, discover, sizeof discover, trampolines + 64},
    };
    const unsigned total = sizeof redirects / sizeof *redirects;
    for (unsigned i = 0; i < total; i++) {
        Redirect *item = redirects + i;
        if (memcmp(game + item->rva, item->expected, item->length) != 0) {
            VirtualFree(trampolines, 0, MEM_RELEASE);
            return FALSE;
        }
        if (item->original) {
            memcpy(item->original, item->expected, item->length);
            write_jump(item->original + item->length, game + item->rva + item->length);
        }
    }
    DWORD previous;
    if (!VirtualProtect(trampolines, 128, PAGE_EXECUTE_READ, &previous)) {
        VirtualFree(trampolines, 0, MEM_RELEASE);
        return FALSE;
    }
    FlushInstructionCache(GetCurrentProcess(), trampolines, 128);
    set_index_original = (void (*)(void *, unsigned))trampolines;
    discover_original = (void (*)(void *))(trampolines + 64);
    for (unsigned i = 0; i < total; i++) {
        Redirect *item = redirects + i;
        unsigned char jump[32];
        memset(jump, 0x90, sizeof jump);
        write_jump(jump, item->replacement);
        if (!write_code(game + item->rva, jump, item->length)) {
            for (unsigned j = 0; j <= i; j++) {
                if (memcmp(game + redirects[j].rva, redirects[j].expected, redirects[j].length) != 0
                    && !write_code(game + redirects[j].rva, redirects[j].expected, redirects[j].length)) {
                    TerminateProcess(GetCurrentProcess(), ERROR_INVALID_DATA);
                }
            }
            VirtualFree(trampolines, 0, MEM_RELEASE);
            return FALSE;
        }
    }
    return TRUE;
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(instance);
        game = (unsigned char *)GetModuleHandleW(NULL);
        if (game && bind_game() && install_redirects()) trace("Windows locale bridge installed\r\n");
        else trace("Windows locale bridge skipped: executable identity or hook preparation differs\r\n");
    }
    return TRUE;
}

HRESULT WINAPI DirectInput8Create(HINSTANCE app, DWORD version, const GUID *iid, void **out, void *outer) {
    typedef HRESULT (WINAPI *CreateInput)(HINSTANCE, DWORD, const GUID *, void **, void *);
    static SRWLOCK input_lock = SRWLOCK_INIT;
    static CreateInput original;
    AcquireSRWLockExclusive(&input_lock);
    if (!original) {
        wchar_t path[MAX_PATH];
        UINT length = GetSystemDirectoryW(path, MAX_PATH);
        const wchar_t name[] = L"\\dinput8.dll";
        if (length && length < MAX_PATH - sizeof name / sizeof *name) {
            memcpy(path + length, name, sizeof name);
            HMODULE module = LoadLibraryExW(path, NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
            if (module) original = (CreateInput)(uintptr_t)GetProcAddress(module, "DirectInput8Create");
        }
    }
    CreateInput create = original;
    ReleaseSRWLockExclusive(&input_lock);
    return create ? create(app, version, iid, out, outer) : HRESULT_FROM_WIN32(ERROR_MOD_NOT_FOUND);
}
