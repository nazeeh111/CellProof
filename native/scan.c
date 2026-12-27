// Isolated ABI for MATIEC. Each replay owns its instance and clock.
#include <stdint.h>
#include <stdlib.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"

void *cp_create(void) {
    SORTCELL_data__ *line = calloc(1, sizeof(SORTCELL_data__));
    if (line) SORTCELL_init__(line, 0);
    return line;
}
void cp_destroy(void *line) { free(line); }

void cp_scan(void *instance, const int *x, int *y) {
    SORTCELL_data__ *p = instance;
    p->PERMIT.value = x[0];
    p->FRAMEOK.value = x[1];
    p->BEAM.value = x[2];
    p->SEATED.value = x[3];
    p->MOVING.value = x[4];
    p->IMAGEOK.value = x[5];
    p->IMAGEREJECT.value = x[6];
    p->DRIVEOK.value = x[7];
    p->JAMMED.value = x[8];
    p->ARMOK.value = x[9];
    p->BUSY.value = x[10];
    p->RECEIPTREJECT.value = x[11];
    p->PARTID.value = x[12];
    p->RECEIPT.value = x[13];
    SORTCELL_body__(p);
    y[0] = p->CONVEYOR.value;
    y[1] = p->SERVO.value;
    y[2] = p->PICK.value;
    y[3] = p->DIVERT.value;
    y[4] = p->TICKET.value;
    y[5] = p->GOOD.value;
    y[6] = p->SCRAP.value;
    y[7] = p->BOOKED.value;
    y[8] = p->PHASE.value;
}
