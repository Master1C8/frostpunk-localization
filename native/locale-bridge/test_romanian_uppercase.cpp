#include <cassert>
#include <cstdio>
#include <string>
#include "romanian_uppercase.h"

static void check(const char16_t *before, const char16_t *after, bool protect) {
    std::u16string input=before;
    completeRomanianUppercase(input.data(),protect);
    assert(input==after);
    completeRomanianUppercase(input.data(),protect);
    assert(input==after);
}

int main() {
    completeRomanianUppercase(nullptr,true);
    check(u"",u"",true);
    check(u"Refugia\u021bii",u"Refugia\u021aii",true);
    check(u"Eficien\u021b\u0103: 100%",u"Eficien\u021a\u0103: 100%",true);
    check(u"\u0219\u021b ȘȚ ăâî şţ ж \U0001F600",u"\u0218\u021a ȘȚ ăâî şţ ж \U0001F600",true);
    check(u"ș|#if șț|ț|#endif|ș",u"Ș|#if șț|Ț|#endif|Ș",true);
    check(u"ș||ț|șț",u"Ș||Ț|șț",true);
    check(u"ș|ț|ș",u"Ș|Ț|Ș",false);
    puts("PASS: Romanian letters, existing case, shared alphabet, UTF-16 supplementary text, protected markup and unterminated markup");
}
