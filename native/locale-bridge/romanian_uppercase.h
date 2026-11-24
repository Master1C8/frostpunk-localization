#pragma once

// Extend the game's uppercase conversion for Romanian comma-below letters.
// Its UTF-16 conversion uses paired bars for protected formatting directives.
static inline void completeRomanianUppercase(char16_t *text,bool protectMarkup) {
    if (!text) return;
    for (; *text; ++text) {
        if (protectMarkup && *text==u'|') {
            while (*++text && *text!=u'|') {}
            if (!*text) return;
        } else if (*text==u'\u0219') {
            *text=u'\u0218';
        } else if (*text==u'\u021b') {
            *text=u'\u021a';
        }
    }
}
