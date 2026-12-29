// MATIEC process-image adapter. Compile with -DCP_SCAN_MS=<period in ms>.
// The original Structured Text is compiled separately and never rewritten.
#include <stdlib.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
typedef struct { SORTLANE_data__ plc; int ms; } CP_ADAPTED_SORTLANE;
void *cp_create(void) {
    CP_ADAPTED_SORTLANE *a = calloc(1, sizeof *a);
    if (a) SORTLANE_init__(&a->plc, 0);
    return a;
}
void cp_destroy(void *a) { free(a); }
void cp_scan(void *state, const int *x, int *y) {
    CP_ADAPTED_SORTLANE *a = state;
    SORTLANE_data__ *p = &a->plc;
    __CURRENT_TIME.tv_sec = a->ms / 1000;
    __CURRENT_TIME.tv_nsec = (a->ms % 1000) * 1000000;
    p->QRUNENABLE.value = x[0];
    p->QDATAVALID.value = x[1];
    p->QPHOTOCELL.value = x[2];
    p->QINNEST.value = x[3];
    p->QROLLERSMOVING.value = x[4];
    p->QINSPECTIONDONE.value = x[5];
    p->QDEFECT.value = x[6];
    p->QDRIVEOK.value = x[7];
    p->QJAMMED.value = x[8];
    p->QSERVOREADY.value = x[9];
    p->QBUSY.value = x[10];
    p->QRECEIPTREJECT.value = x[11];
    p->DIWORKPIECEID.value = x[12];
    p->DIACKID.value = x[13];
    SORTLANE_body__(p);
    y[0] = p->ODRIVE.value;
    y[1] = p->OROBOTON.value;
    y[2] = p->OPICK.value;
    y[3] = p->OSORTREJECT.value;
    y[4] = p->NREQUESTID.value;
    y[5] = p->NCOUNTGOOD.value;
    y[6] = p->NCOUNTREJECT.value;
    y[7] = p->NLASTPOSTED.value;
    y[8] = p->OIDLE.value ? 5 : 0;
    a->ms += CP_SCAN_MS;
}
