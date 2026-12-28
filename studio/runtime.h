// Standalone ABI for these generated BOOL/DINT function blocks only.
// No vendor runtime, RETAIN storage, forced variables or IEC time primitives.
#include <stddef.h>
typedef int BOOL;
typedef int DINT;
typedef unsigned UINT;
typedef int VA_ARGS_DINT;
#define TRUE 1
#define FALSE 0
#define __BOOL_LITERAL(n) (n)
#define __DINT_LITERAL(n) (n)
#define __DECLARE_FB_TYPE(name,...) typedef struct { __VA_ARGS__ } name##_data__;
#define __DECLARE_VAR(t,n) struct { t value; } n;
#define __INIT_VAR(field,v,keep) (field).value=(v);
#define __SET_VAR(base,name,sub,v) (base name sub).value=(v)
#define __GET_VAR(field,...) ((field).value)
#define ___MIN__DINT__DINT(en,eno,n,a,b) ((a)<(b)?(a):(b))

// This module has fixed buffers and no imported WASI or host functions.
void *memcpy(void *dst,const void *src,size_t count) {
    unsigned char *p=dst;
    const unsigned char *q=src;
    for (size_t i=0;i<count;i++) p[i]=q[i];
    return dst;
}
void *memset(void *dst,int fill,size_t count) {
    unsigned char *p=dst;
    for (size_t i=0;i<count;i++) p[i]=(unsigned char)fill;
    return dst;
}
static int selected;
