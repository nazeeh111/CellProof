// Run exactly one compiled IEC configuration against a fixed simulated work order.
// No device addresses, system clock, sockets, actuators, or arbitrary runtime inputs.
#include <stdio.h>
#include <string.h>
#include "twin.c"
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "fixture.h"
#ifdef CAMERA_SAMPLE_MS
#include "inspection.h"
#endif

extern void config_init__(void);
extern void config_run__(unsigned long);
extern unsigned long long common_ticktime__;
extern COMMISSIONING_data__ SIMCPU__STATION;
static unsigned long ticks;
static int invalid_cycle;

void *cp_create(void) {
    config_init__();
    ticks = 0;
    invalid_cycle = SIMCPU__STATION.SCANS.value != 0;
    return &SIMCPU__STATION.SORTER;
}

void cp_destroy(void *state) { (void)state; }

void cp_scan(void *state, const int *x, int *y) {
    SORTCELL_data__ *s = state;
    s->PERMIT.value = x[PERMIT];
    s->FRAMEOK.value = x[VALID];
    s->BEAM.value = x[BEAM];
    s->SEATED.value = x[SEATED];
    s->MOVING.value = x[MOVING];
    s->IMAGEOK.value = x[IMAGE];
    s->IMAGEREJECT.value = x[REJECT];
    s->DRIVEOK.value = x[DRIVE_OK];
    s->JAMMED.value = x[JAMMED];
    s->ARMOK.value = x[ARM_OK];
    s->BUSY.value = x[BUSY];
    s->RECEIPTREJECT.value = x[RECEIPT_REJECT];
    s->PARTID.value = x[PART];
    s->RECEIPT.value = x[RECEIPT];

    // This is the compiler's configuration entry point. Only the generated
    // resource scheduler decides whether the structured-text program runs.
    config_run__(ticks++);
    if ((unsigned long)SIMCPU__STATION.SCANS.value != ticks)
        invalid_cycle = 1;

    y[DRIVE] = s->CONVEYOR.value;
    y[SERVO] = s->SERVO.value;
    y[PICK] = s->PICK.value;
    y[DIVERT] = s->DIVERT.value;
    y[TICKET] = s->TICKET.value;
    y[GOOD] = s->GOOD.value;
    y[SCRAP] = s->SCRAP.value;
    y[BOOKED] = s->BOOKED.value;
    y[PHASE] = s->PHASE.value;
}

int main(int argc, char **argv) {
    const int trace = argc == 2 && strcmp(argv[1], "--trace") == 0;
    if (argc > 1 && !trace) {
        fputs("usage: program [--trace]\n", stderr);
        return 2;
    }
    static Row rows[2363];
    static Event events[MAX_EVENTS];
    int ne = 0;
    if (common_ticktime__ != (unsigned long long)timing[0] * 1000000ULL) {
        fputs("Task interval differs from simulated scan period\n", stderr);
        return 3;
    }
#ifdef CAMERA_SAMPLE_MS
    int nr = cp_inspection(timing, disturbances, disturbance_count, rows, events, &ne,
                           CAMERA_SAMPLE_MS, CAMERA_WIDTH_MS);
#else
    int nr = cp_run(timing, disturbances, disturbance_count, rows, events, NULL, &ne);
#endif
    if (nr < 1 || ticks != (unsigned long)nr || invalid_cycle) {
        fputs("Task did not execute exactly once per simulated scan\n", stderr);
        return 4;
    }
    const Row *last = &rows[nr-1];
    if (!trace) {
        printf("Simulated %d ms task | %lu scans | deposits %d good, %d reject | "
               "PLC %d good, %d reject\n", timing[0], ticks, last->good, last->scrap,
               last->y[GOOD], last->y[SCRAP]);
        return 0;
    }
    // First the scheduler accounting, then all scan fields and physical events.
    printf("T,%llu,%lu\n", common_ticktime__, ticks);
    for (int i=0; i<nr; ++i) {
        const Row *r = &rows[i];
        printf("S,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d", r->ms, r->age, r->part, r->position,
               r->velocity, r->motion, r->deposited, r->good, r->scrap, r->faults);
        for (int j=0; j<NI; ++j) printf(",%d", r->x[j]);
        for (int j=0; j<NO; ++j) printf(",%d", r->y[j]);
        putchar('\n');
    }
    for (int i=0; i<ne; ++i)
        printf("E,%d,%d,%d,%d\n", events[i].ms, events[i].code, events[i].id, events[i].value);
    return ferror(stdout) ? 5 : 0;
}
