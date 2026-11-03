#include "runtime_hook.h"
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <libkern/OSCacheControl.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static void jump(unsigned char *at, const void *destination) {
    static const unsigned char op[6] = {0xff,0x25,0,0,0,0};
    memcpy(at,op,6);
    memcpy(at+6,&destination,8);
}

static int fail(char *error,size_t capacity,const char *message,int code) {
    snprintf(error,capacity,"%s (%d)",message,code);
    return 0;
}

int vn_prepare_hook(VNHook *hook,char *error,size_t capacity) {
    if (hook->length<14 || hook->length>64 ||
        memcmp(hook->entry,hook->expected,hook->length))
        return fail(error,capacity,"Unsupported function bytes",0);
    const mach_vm_size_t size=16384;
    mach_vm_address_t original=(mach_vm_address_t)hook->entry;
    mach_vm_address_t allocation=0;
    for (uint64_t distance=0x2000000;distance<0x70000000;distance+=0x1000000) {
        mach_vm_address_t candidate=(original+distance)&~(size-1);
        if (mach_vm_allocate(mach_task_self(),&candidate,size,VM_FLAGS_FIXED)==KERN_SUCCESS) {
            allocation=candidate;
            break;
        }
    }
    if (!allocation) return fail(error,capacity,"No nearby trampoline memory",0);
    unsigned char *code=(unsigned char *)allocation;
    memcpy(code,hook->entry,hook->length);
    if (hook->displacement_offset>=0) {
        if (hook->instruction_end<0 || (size_t)hook->displacement_offset+4>hook->length ||
            (size_t)hook->instruction_end>hook->length)
            return fail(error,capacity,"Invalid relocation bounds",0);
        int32_t before;
        memcpy(&before,code+hook->displacement_offset,4);
        int64_t address=(int64_t)original+hook->instruction_end+before;
        int64_t displacement=address-(int64_t)allocation-hook->instruction_end;
        if (displacement<INT32_MIN || displacement>INT32_MAX)
            return fail(error,capacity,"Trampoline relocation out of range",0);
        int32_t after=(int32_t)displacement;
        memcpy(code+hook->displacement_offset,&after,4);
    }
    jump(code+hook->length,(unsigned char *)hook->entry+hook->length);
    kern_return_t result=mach_vm_protect(mach_task_self(),allocation,size,FALSE,VM_PROT_READ|VM_PROT_EXECUTE);
    if (result!=KERN_SUCCESS) return fail(error,capacity,"Cannot protect trampoline",result);
    sys_icache_invalidate(code,hook->length+14);
    hook->original=code;
    return 1;
}

int vn_install_hook(const VNHook *hook,char *error,size_t capacity) {
    if (!hook->original || memcmp(hook->entry,hook->expected,hook->length))
        return fail(error,capacity,"Function changed before installation",0);
    uintptr_t page=(uintptr_t)hook->entry&~((uintptr_t)getpagesize()-1);
    size_t size=((uintptr_t)hook->entry+hook->length-page+getpagesize()-1)&~((size_t)getpagesize()-1);
    kern_return_t result=mach_vm_protect(mach_task_self(),page,size,FALSE,
                                        VM_PROT_READ|VM_PROT_WRITE|VM_PROT_COPY);
    if (result!=KERN_SUCCESS) return fail(error,capacity,"Cannot prepare private code page",result);
    unsigned char patch[64];memset(patch,0x90,sizeof(patch));jump(patch,hook->replacement);
    memcpy(hook->entry,patch,hook->length);
    sys_icache_invalidate(hook->entry,hook->length);
    result=mach_vm_protect(mach_task_self(),page,size,FALSE,VM_PROT_READ|VM_PROT_EXECUTE);
    if (result!=KERN_SUCCESS) return fail(error,capacity,"Cannot restore code protection",result);
    return 1;
}

int vn_replace_data(void *entry,const unsigned char *expected,const unsigned char *value,
                    size_t length,char *error,size_t capacity) {
    if (!length || length>4096 || memcmp(entry,expected,length))
        return fail(error,capacity,"Unexpected native text state",0);
    uintptr_t page=(uintptr_t)entry&~((uintptr_t)getpagesize()-1);
    size_t size=((uintptr_t)entry+length-page+getpagesize()-1)&~((size_t)getpagesize()-1);
    kern_return_t result=mach_vm_protect(mach_task_self(),page,size,FALSE,
                                        VM_PROT_READ|VM_PROT_WRITE|VM_PROT_COPY);
    if (result!=KERN_SUCCESS) return fail(error,capacity,"Cannot prepare private text data",result);
    memcpy(entry,value,length);
    result=mach_vm_protect(mach_task_self(),page,size,FALSE,VM_PROT_READ|VM_PROT_EXECUTE);
    if (result!=KERN_SUCCESS) return fail(error,capacity,"Cannot restore text protection",result);
    return 1;
}
