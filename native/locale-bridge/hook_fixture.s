.text
.p2align 14
.globl _fixture_index
_fixture_index:
    pushq %rbp
    movq %rsp,%rbp
    cmpl $16,%esi
    movl $16,%eax
    cmovbl %esi,%eax
    popq %rbp
    retq
.globl _fixture_name
_fixture_name:
    pushq %rbp
    movq %rsp,%rbp
    movq (%rdi),%rcx
    cmpq _fixture_constant(%rip),%rcx
    sete %al
    movzbl %al,%eax
    popq %rbp
    retq
.globl _fixture_info
_fixture_info:
    pushq %rbp
    movq %rsp,%rbp
    pushq %r14
    pushq %rbx
    movq %rdi,%r14
    leaq _fixture_constant(%rip),%rsi
    movq (%rsi),%rax
    popq %rbx
    popq %r14
    popq %rbp
    retq
.p2align 14
.data
_fixture_constant:
    .quad 12345
