#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    void *entry;
    void *replacement;
    const unsigned char *expected;
    size_t length;
    int displacement_offset;
    int instruction_end;
    void *original;
} VNHook;

int vn_prepare_hook(VNHook *hook, char *error, size_t capacity);
int vn_install_hook(const VNHook *hook, char *error, size_t capacity);
int vn_replace_data(void *entry,const unsigned char *expected,const unsigned char *value,
                    size_t length,char *error,size_t capacity);
#ifdef __cplusplus
}
#endif
