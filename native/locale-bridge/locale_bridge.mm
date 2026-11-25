#import <Foundation/Foundation.h>
#include <CommonCrypto/CommonDigest.h>
#include <mach-o/dyld.h>
#include <dlfcn.h>
#include <unistd.h>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
#include "runtime_hook.h"

struct LanguageInfo {
    unsigned char guid[16];
    uintptr_t name;
    const char *iso;
    const char16_t *nativeName;
    unsigned char options[8];
};
static_assert(sizeof(LanguageInfo)==48,"Native language metadata layout");
struct CustomInfo {
    LanguageInfo value;
    std::string iso;
    std::u16string nativeName;
    bool mappedReported=false;
};
using NameToGuid=const unsigned char *(*)(const uintptr_t *);
using GuidToInfo=const LanguageInfo *(*)(const unsigned char *);
using IndexSetter=void (*)(void *,unsigned);
static NameToGuid originalNameToGuid;
static GuidToInfo originalGuidToInfo;
static IndexSetter originalIndexSetter;
static intptr_t slide;
static NSDictionary *descriptors;

static void *address(uintptr_t fileAddress) { return (void *)(fileAddress+slide); }
static void fatal(const char *message) {
    fprintf(stderr,"[VN language bridge] STOP: %s\n",message);
    fflush(stderr);
    _exit(78);
}
static std::recursive_mutex &lock() { static auto *m=new std::recursive_mutex;return *m; }
static auto &cache() { static auto *m=new std::map<std::string,std::unique_ptr<CustomInfo>>;return *m; }

struct NativeText {
    uintptr_t address;
    std::vector<unsigned char> source;
    std::map<std::string,std::vector<unsigned char>> targets;
};
static auto &nativeTexts() { static auto *items=new std::vector<NativeText>;return *items; }
static auto &nativeTextLanguage() { static auto *name=new std::string;return *name; }

static std::vector<unsigned char> hexBytes(NSString *value) {
    if (![value isKindOfClass:[NSString class]] || value.length%2 || value.length>128)
        fatal("Invalid native text bytes");
    std::vector<unsigned char> result;
    for (NSUInteger i=0;i<value.length;i+=2) {
        NSString *part=[value substringWithRange:NSMakeRange(i,2)];
        if ([part rangeOfCharacterFromSet:[[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdefABCDEF"] invertedSet]].location!=NSNotFound)
            fatal("Invalid native text hex");
        result.push_back((unsigned char)strtoul(part.UTF8String,nullptr,16));
    }
    return result;
}

static void prepareNativeTexts() {
    struct Allowed { uintptr_t address;size_t length;const char16_t *source; };
    static const Allowed allowed[]={
        {0x10136be02,32,u"Revealed sites: "},{0x10136bee4,16,u"FEEDBACK"},
        {0x10136bf60,6,u"24h"},{0x10136c172,18,u"(Invalid)"},
    };
    for (NSString *name in descriptors) for (NSDictionary *edit in descriptors[name][@"nativeText"]) {
        uintptr_t at=strtoull([edit[@"address"] UTF8String],nullptr,16);
        auto source=hexBytes(edit[@"sourceHex"]),target=hexBytes(edit[@"targetHex"]);
        const Allowed *spec=nullptr;
        for (auto &candidate:allowed) if (candidate.address==at) spec=&candidate;
        if (!spec || source.size()!=spec->length || target.size()!=spec->length ||
            memcmp(source.data(),spec->source,spec->length) || memcmp(address(at),source.data(),source.size()))
            fatal("Native text does not match an approved physical slot");
        NativeText *slot=nullptr;
        for (auto &item:nativeTexts()) if (item.address==at) slot=&item;
        if (!slot) { nativeTexts().push_back({at,source,{}});slot=&nativeTexts().back(); }
        if (!slot->targets.emplace(name.UTF8String,target).second) fatal("Duplicate native text target");
    }
}

static void syncNativeTexts() {
    std::lock_guard<std::recursive_mutex> guard(lock());
    if (nativeTexts().empty() || cache().empty()) return;
    auto core=*(unsigned char **)address(0x102a87c00+0x150);
    if (!core) return;
    uintptr_t selected=*(uintptr_t *)(core+0x38);std::string wanted;
    for (auto &item:cache()) if (item.second->value.name==selected) wanted=item.first;
    if (wanted==nativeTextLanguage()) return;
    // Preflight the complete update. Any later OS failure exits this process;
    // private memory is discarded and no game file has been changed.
    for (auto &slot:nativeTexts()) {
        auto old=slot.targets.find(nativeTextLanguage());
        auto &expected=old==slot.targets.end() ? slot.source : old->second;
        if (memcmp(address(slot.address),expected.data(),expected.size())) fatal("Native text changed by another writer");
    }
    char error[256];
    for (auto &slot:nativeTexts()) {
        auto old=slot.targets.find(nativeTextLanguage()),next=slot.targets.find(wanted);
        auto &expected=old==slot.targets.end() ? slot.source : old->second;
        auto &target=next==slot.targets.end() ? slot.source : next->second;
        if (!vn_replace_data(address(slot.address),expected.data(),target.data(),target.size(),error,sizeof(error))) fatal(error);
    }
    nativeTextLanguage()=wanted;
    fprintf(stderr,"[VN language bridge] Native text active: %s\n",wanted.empty()?"original":wanted.c_str());
}

static unsigned char *languageEntries(unsigned &count) {
    auto manager=*(unsigned char **)address(0x102b4b1e0);
    if (!manager) { count=0;return nullptr; }
    memcpy(&count,manager+0x70,4);
    if (count>256) { count=0;return nullptr; }
    auto entries=*(unsigned char **)(manager+0x68);
    if (!entries) count=0;
    return entries;
}

static const LanguageInfo *customInfo(const unsigned char *guid) {
    std::lock_guard<std::recursive_mutex> guard(lock());
    unsigned count=0;auto entries=languageEntries(count);
    for (unsigned index=16;index<count;index++) {
        auto entry=entries+index*32;
        if (memcmp(entry,guid,16)) continue;
        auto object=*(unsigned char **)(entry+16);
        if (!object) return nullptr;
        auto name=*(const char **)(object+8);
        if (!name || strnlen(name,128)==128) return nullptr;
        auto found=cache().find(name);
        if (found!=cache().end()) return &found->second->value;
        @autoreleasepool {
            NSDictionary *definition=descriptors[@(name)];
            if (!definition) return nullptr;
            NSString *hex=definition[@"guidHex"];
            if (hex.length!=32) return nullptr;
            for (unsigned n=0;n<16;n++) {
                unsigned byte=0;
                if (sscanf([[hex substringWithRange:NSMakeRange(n*2,2)] UTF8String],"%2x",&byte)!=1 || entry[n]!=byte)
                    return nullptr;
            }
            auto header=*(unsigned char **)(object+0x18);
            auto label=header ? *(const char16_t **)(header+0x38) : nullptr;
            if (!label || !*(void **)(object+0x10)) return nullptr;
            size_t length=0;while (length<256 && label[length]) length++;
            if (!length || length==256) return nullptr;
            uintptr_t reference=0;
            auto makeName=(void (*)(uintptr_t *,const char *))address(0x1010d1e64);
            auto destroyName=(void (*)(uintptr_t *))address(0x1010d1950);
            NSString *base=definition[@"referenceLanguage"];
            makeName(&reference,base.UTF8String);
            auto referenceGuid=originalNameToGuid(&reference);
            auto source=referenceGuid ? originalGuidToInfo(referenceGuid) : nullptr;
            if (!source) { destroyName(&reference);return nullptr; }
            auto item=std::make_unique<CustomInfo>();
            memcpy(&item->value,source,sizeof(LanguageInfo));
            memcpy(item->value.guid,guid,16);
            item->value.name=0;
            makeName(&item->value.name,name);
            item->iso=[definition[@"isoCode"] UTF8String];
            item->nativeName.assign(label,label+length);
            item->value.iso=item->iso.c_str();
            item->value.nativeName=item->nativeName.c_str();
            destroyName(&reference);
            auto result=&item->value;
            cache().emplace(name,std::move(item));
            fprintf(stderr,"[VN language bridge] Metadata ready: %s, index %u\n",name,index);
            return result;
        }
    }
    return nullptr;
}

static const LanguageInfo *guidToInfo(const unsigned char *guid) {
    auto known=originalGuidToInfo(guid);
    return known ? known : customInfo(guid);
}

static const unsigned char *nameToGuid(const uintptr_t *name) {
    auto known=originalNameToGuid(name);
    if (known) { syncNativeTexts();return known; }
    unsigned count=0;auto entries=languageEntries(count);
    for (unsigned index=16;index<count;index++) {
        auto info=customInfo(entries+index*32);
        if (info && info->name==*name) {
            std::lock_guard<std::recursive_mutex> guard(lock());
            for (auto &item:cache()) if (&item.second->value==info && !item.second->mappedReported) {
                fprintf(stderr,"[VN language bridge] Persistent name resolved: %s\n",item.first.c_str());
                item.second->mappedReported=true;
            }
            syncNativeTexts();return info->guid;
        }
    }
    syncNativeTexts();return nullptr;
}

static void setLanguage(void *settings,unsigned index) {
    if (index<16) { originalIndexSetter(settings,index);syncNativeTexts();return; }
    unsigned count=0;auto entries=languageEntries(count);
    if (index>=count || !customInfo(entries+index*32)) {
        fprintf(stderr,"[VN language bridge] Refusing unconfigured language index %u\n",index);
        return;
    }
    fprintf(stderr,"[VN language bridge] Selecting independent language index %u\n",index);
    ((void (*)(void *,const unsigned char *))address(0x100bcc810))(settings,entries+index*32);
    auto core=*(unsigned char **)address(0x102a87c00+0x150);
    auto info=customInfo(entries+index*32);
    fprintf(stderr,"[VN language bridge] Selection stored as custom name: %s\n",
            core && info && *(uintptr_t *)(core+0x38)==info->name ? "yes" : "no");
    syncNativeTexts();
}

static bool originalExecutable() {
    char path[4096];uint32_t length=sizeof(path);
    if (_NSGetExecutablePath(path,&length)) return false;
    std::ifstream input(path,std::ios::binary);if (!input) return false;
    CC_SHA256_CTX hash;CC_SHA256_Init(&hash);char bytes[65536];
    while (input) { input.read(bytes,sizeof(bytes));auto n=input.gcount();if (n) CC_SHA256_Update(&hash,bytes,(CC_LONG)n); }
    unsigned char digest[32];CC_SHA256_Final(digest,&hash);char hex[65];
    for (unsigned n=0;n<32;n++) snprintf(hex+n*2,3,"%02x",digest[n]);
    return !strcmp(hex,"0d8855638bc3faff4a2cf57dffe326b58418cf7185e348623a4d8115c23a78ca") ||
           !strcmp(hex,"e0998be72b476dcae6c562a90a7fcb2d6b136a7723e41128dbe449b9a3ad1adb");
}

using ProductionFloat = void (*)(const unsigned char *, void *);
using ProductionLocalize = void (*)(void *, void *, void *);
static ProductionFloat originalProductionFloat;
static ProductionLocalize originalProductionLocalize;
static thread_local bool localizingProductionPotential;

static bool russianProductionRate(uintptr_t caller, bool inProductionPotential, const std::string &locale) {
    return locale == "RussianVN" &&
        (caller == 0x10094ca84 || (caller == 0x100d6c2c0 && inProductionPotential));
}

static bool localizeAppendedDecimal(char16_t *text, int32_t oldLength, int32_t newLength, int16_t precision) {
    if (!text || precision <= 0 || oldLength < 0 || newLength <= oldLength ||
        newLength - oldLength >= 30 || precision >= newLength - oldLength - 1) return false;
    auto digit = [](char16_t value) { return value >= u'0' && value <= u'9'; };
    const int32_t separator = newLength - precision - 1;
    const int32_t first = oldLength + (text[oldLength] == u'-' || text[oldLength] == u'+');
    if (first >= separator || text[separator] != u'.') return false;
    for (int32_t i = first; i < separator; ++i) if (!digit(text[i])) return false;
    for (int32_t i = separator + 1; i < newLength; ++i) if (!digit(text[i])) return false;
    text[separator] = u',';
    return true;
}

static void localizeProductionFloat(const unsigned char *typed, void *output) {
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0)) - slide;
    bool applicable = false;
    if (caller == 0x10094ca84 || (caller == 0x100d6c2c0 && localizingProductionPotential)) {
        std::lock_guard<std::recursive_mutex> guard(lock());
        applicable = russianProductionRate(caller, localizingProductionPotential, nativeTextLanguage());
    }
    int32_t before = 0;
    int16_t precision = 0;
    if (applicable) {
        memcpy(&before, static_cast<unsigned char *>(output) + 8, sizeof(before));
        memcpy(&precision, typed + 0x18, sizeof(precision));
    }
    originalProductionFloat(typed, output);
    if (!applicable) return;
    char16_t *text = nullptr;
    int32_t after = 0;
    memcpy(&text, output, sizeof(text));
    memcpy(&after, static_cast<unsigned char *>(output) + 8, sizeof(after));
    localizeAppendedDecimal(text, before, after, precision);
}

static void localizeProductionPotential(void *output, void *key, void *args) {
    const auto caller = reinterpret_cast<uintptr_t>(__builtin_return_address(0)) - slide;
    if (caller != 0x10094d8aa) {
        originalProductionLocalize(output, key, args);
        return;
    }
    struct PotentialScope {
        bool previous = localizingProductionPotential;
        PotentialScope() { localizingProductionPotential = true; }
        ~PotentialScope() { localizingProductionPotential = previous; }
    } scope;
    originalProductionLocalize(output, key, args);
}

__attribute__((constructor)) static void installBridge() {
    if (!originalExecutable()) fatal("Unsupported original game executable");
    slide=_dyld_get_image_vmaddr_slide(0);
    @autoreleasepool {
        Dl_info own;if (!dladdr((void *)installBridge,&own)) fatal("Cannot locate bridge");
        const char *injected=getenv("DYLD_INSERT_LIBRARIES");
        if (injected) {
            NSMutableArray *others=[NSMutableArray array];
            for (NSString *item in [@(injected) componentsSeparatedByString:@":"])
                if (![item isEqualToString:@(own.dli_fname)]) [others addObject:item];
            if (others.count) setenv("DYLD_INSERT_LIBRARIES",[[others componentsJoinedByString:@":"] UTF8String],1);
            else unsetenv("DYLD_INSERT_LIBRARIES");
        }
        const char *configured=getenv("VN_FROSTPUNK_LOCALES");
        NSString *path=configured ? @(configured) : [[@(own.dli_fname) stringByDeletingLastPathComponent] stringByAppendingPathComponent:@"locales.json"];
        unsetenv("VN_FROSTPUNK_LOCALES");
        NSError *error=nil;
        NSData *data=[NSData dataWithContentsOfFile:path];
        if (!data) fatal("Missing locale descriptors");
        NSDictionary *document=[NSJSONSerialization JSONObjectWithData:data options:0 error:&error];
        if (error || ![document[@"languages"] isKindOfClass:[NSDictionary class]]) fatal("Missing or invalid locale descriptors");
        descriptors=document[@"languages"];
        prepareNativeTexts();
    }
    static const unsigned char indexBytes[]={0x55,0x48,0x89,0xe5,0x83,0xfe,0x10,0xb8,0x10,0,0,0,0x0f,0x42,0xc6};
    static const unsigned char nameBytes[]={0x55,0x48,0x89,0xe5,0x48,0x8b,0x0f,0x48,0x3b,0x0d,0x1a,0x23,0xcf,0x01};
    static const unsigned char infoBytes[]={0x55,0x48,0x89,0xe5,0x41,0x56,0x53,0x49,0x89,0xfe,0x48,0x8d,0x35,0x87,0x21,0xcf,0x01};
    static const unsigned char productionFloatBytes[]={0x55,0x48,0x89,0xe5,0x41,0x56,0x53,0x48,0x83,0xec,0x30,0x49,0x89,0xf6};
    static const unsigned char productionHoverBytes[]={0x55,0x48,0x89,0xe5,0x53,0x48,0x83,0xec,0x48,0x48,0x89,0xfb,0x48,0x8b,0x0e};
    if (descriptors[@"RussianVN"]) {
        VNHook production[]={
            {address(0x100d6c810),(void *)localizeProductionFloat,productionFloatBytes,sizeof(productionFloatBytes),-1,0,nullptr},
            {address(0x10094e3b4),(void *)localizeProductionPotential,productionHoverBytes,sizeof(productionHoverBytes),-1,0,nullptr},
        };
        char error[256];
        for (auto &hook:production) if (!vn_prepare_hook(&hook,error,sizeof(error))) fatal(error);
        originalProductionFloat=(ProductionFloat)production[0].original;
        originalProductionLocalize=(ProductionLocalize)production[1].original;
        for (auto &hook:production) if (!vn_install_hook(&hook,error,sizeof(error))) fatal(error);
    }
    VNHook hooks[]={
        {address(0x100bcc880),(void *)setLanguage,indexBytes,sizeof(indexBytes),-1,0,nullptr},
        {address(0x100e59400),(void *)nameToGuid,nameBytes,sizeof(nameBytes),10,14,nullptr},
        {address(0x100e59580),(void *)guidToInfo,infoBytes,sizeof(infoBytes),13,17,nullptr},
    };
    char error[256];
    for (auto &hook:hooks) if (!vn_prepare_hook(&hook,error,sizeof(error))) fatal(error);
    originalIndexSetter=(IndexSetter)hooks[0].original;
    originalNameToGuid=(NameToGuid)hooks[1].original;
    originalGuidToInfo=(GuidToInfo)hooks[2].original;
    const char *probe=getenv("VN_BRIDGE_PROBE_EXIT");
    if (probe && !strcmp(probe,"prepare")) {
        fprintf(stderr,"[VN language bridge] PASS: original executable, descriptors, three exact prologues and trampolines\n");
        fflush(stderr);_exit(0);
    }
    for (auto &hook:hooks) if (!vn_install_hook(&hook,error,sizeof(error))) fatal(error);
    fprintf(stderr,"[VN language bridge] Dynamic selector and name/GUID conversion installed; original file unchanged\n");
    if (probe) {
        fprintf(stderr,"[VN language bridge] PASS: three private code redirects installed before game initialization\n");
        fflush(stderr);_exit(0);
    }
}
