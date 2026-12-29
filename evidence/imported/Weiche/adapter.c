// MATIEC process-image adapter. Compile with -DCP_SCAN_MS=<period in ms>.
// The original Structured Text is compiled separately and never rewritten.
#include <stdlib.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"
TIME __CURRENT_TIME;
typedef struct { WEICHE_data__ plc; int ms; } CP_ADAPTED_WEICHE;
void *cp_create(void) {
    CP_ADAPTED_WEICHE *a = calloc(1, sizeof *a);
    if (a) WEICHE_init__(&a->plc, 0);
    return a;
}
void cp_destroy(void *a) { free(a); }
void cp_scan(void *state, const int *x, int *y) {
    CP_ADAPTED_WEICHE *a = state;
    WEICHE_data__ *p = &a->plc;
    __CURRENT_TIME.tv_sec = a->ms / 1000;
    __CURRENT_TIME.tv_nsec = (a->ms % 1000) * 1000000;
    p->SPERRE.value = !x[0];
    p->KEINEDATEN.value = !x[1];
    p->LICHT.value = x[2];
    p->ANSCHLAG.value = x[3];
    p->FAHRT.value = x[4];
    p->GEPRUEFT.value = x[5];
    p->SCHLECHT.value = x[6];
    p->BANDFEHLER.value = !x[7];
    p->STAU.value = x[8];
    p->ACHSFEHLER.value = !x[9];
    p->GREIFERBELEGT.value = x[10];
    p->UNTEN.value = x[11];
    p->MARKE.value = x[12];
    p->QUITTUNG.value = x[13];
    p->WARTUNG.value = 0;
    WEICHE_body__(p);
    y[0] = p->VORSCHUB.value;
    y[1] = p->FREIGABE.value;
    y[2] = p->GREIFEN.value;
    y[3] = p->AUSSCHUSS.value;
    y[4] = p->AUFTRAG.value;
    y[5] = p->NORMALMENGE.value;
    y[6] = p->RESTMENGE.value;
    y[7] = p->MELDUNG.value;
    y[8] = p->LEER.value ? 5 : 0;
    a->ms += CP_SCAN_MS;
}
