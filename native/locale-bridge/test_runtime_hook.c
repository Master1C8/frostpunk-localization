#include "runtime_hook.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
extern int fixture_index(void *,unsigned);
extern int fixture_name(const unsigned long *);
extern unsigned long fixture_info(void *);
static int replacement_index(void *unused,unsigned n) { return (int)n+100; }
static int replacement_name(const unsigned long *n) { return (int)*n+10; }
static unsigned long replacement_info(void *unused) { return 54321; }
int main(void) {
    unsigned long equal=12345,different=7;
    assert(fixture_index(0,8)==8 && fixture_index(0,50)==16);
    assert(fixture_name(&equal)==1 && fixture_name(&different)==0);
    assert(fixture_info(0)==12345);
    unsigned char expected[3][32];
    void *entries[3]={(void *)fixture_index,(void *)fixture_name,(void *)fixture_info};
    size_t lengths[3]={15,14,17};
    for (int i=0;i<3;i++) memcpy(expected[i],entries[i],lengths[i]);
    VNHook hooks[3]={
        {entries[0],replacement_index,expected[0],15,-1,0,0},
        {entries[1],replacement_name,expected[1],14,10,14,0},
        {entries[2],replacement_info,expected[2],17,13,17,0},
    };
    char error[256];
    VNHook rejected=hooks[0];unsigned char wrong[32];memcpy(wrong,expected[0],15);wrong[0]^=1;
    rejected.expected=wrong;
    assert(!vn_prepare_hook(&rejected,error,sizeof(error)));
    assert(strstr(error,"Unsupported function bytes"));
    for (int i=0;i<3;i++) {
        if (!vn_prepare_hook(&hooks[i],error,sizeof(error))) { puts(error);return 1; }
    }
    for (int i=0;i<3;i++) {
        if (!vn_install_hook(&hooks[i],error,sizeof(error))) { puts(error);return 1; }
    }
    assert(fixture_index(0,8)==108 && fixture_index(0,50)==150);
    assert(((int (*)(void *,unsigned))hooks[0].original)(0,50)==16);
    assert(fixture_name(&equal)==12355 && fixture_name(&different)==17);
    assert(((int (*)(const unsigned long *))hooks[1].original)(&equal)==1);
    assert(((int (*)(const unsigned long *))hooks[1].original)(&different)==0);
    assert(fixture_info(0)==54321);
    assert(((unsigned long (*)(void *))hooks[2].original)(0)==12345);
    mach_vm_address_t data=0;
    assert(mach_vm_allocate(mach_task_self(),&data,16384,VM_FLAGS_ANYWHERE)==KERN_SUCCESS);
    const unsigned char before[]={1,2,3,4},after[]={9,8,7,6},wrongState[]={0,0,0,0};
    memcpy((void *)data,before,4);
    assert(mach_vm_protect(mach_task_self(),data,16384,FALSE,VM_PROT_READ|VM_PROT_EXECUTE)==KERN_SUCCESS);
    assert(!vn_replace_data((void *)data,wrongState,after,4,error,sizeof(error)));
    assert(strstr(error,"Unexpected native text state") && !memcmp((void *)data,before,4));
    assert(vn_replace_data((void *)data,before,after,4,error,sizeof(error)));
    assert(!memcmp((void *)data,after,4));
    assert(vn_replace_data((void *)data,after,before,4,error,sizeof(error)));
    assert(!memcmp((void *)data,before,4));
    puts("PASS: redirects, original callbacks, RIP relocations, byte guard, conditional data and restoration");
}
