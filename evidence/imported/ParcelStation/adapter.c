// MATIEC process-image adapter. Compile with -DCP_SCAN_MS=<period in ms>.
// The original Structured Text is compiled separately and never rewritten.
#include <stdlib.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
typedef struct { PARCELSTATION_data__ plc; int ms; } CP_ADAPTED_PARCELSTATION;
void *cp_create(void) {
    CP_ADAPTED_PARCELSTATION *a = calloc(1, sizeof *a);
    if (a) PARCELSTATION_init__(&a->plc, 0);
    return a;
}
void cp_destroy(void *a) { free(a); }
void cp_scan(void *state, const int *x, int *y) {
    CP_ADAPTED_PARCELSTATION *a = state;
    PARCELSTATION_data__ *p = &a->plc;
    __CURRENT_TIME.tv_sec = a->ms / 1000;
    __CURRENT_TIME.tv_nsec = (a->ms % 1000) * 1000000;
    p->RUNENABLE.value = x[0];
    p->LINKHEALTHY.value = x[1];
    p->PHOTOCELL.value = x[2];
    p->NESTFULL.value = x[3];
    p->INMOTION.value = x[4];
    p->RESULTREADY.value = x[5];
    p->ISBAD.value = x[6];
    p->DRIVEREADY.value = x[7];
    p->BLOCKAGE.value = x[8];
    p->AXISREADY.value = x[9];
    p->CARRYING.value = x[10];
    p->RELEASEDTOREJECT.value = x[11];
    p->CARRIERNO.value = x[12];
    p->RELEASENO.value = x[13];
    PARCELSTATION_body__(p);
    y[0] = p->BELTRUN.value;
    y[1] = p->AXISENABLE.value;
    y[2] = p->GRIPREQUEST.value;
    y[3] = p->REJECTLANE.value;
    y[4] = p->REQUESTNO.value;
    y[5] = p->ACCEPTED.value;
    y[6] = p->REJECTED.value;
    y[7] = p->LASTPOSTED.value;
    y[8] = p->STATUS.value;
    a->ms += CP_SCAN_MS;
}
