// Compile next to a MATIEC POU. No controller reads a physical device.
#include "scan.c"
#include "twin.c"

static void cp_restore(void *ptr, const int *ledger, int marker) {
    SORTCELL_data__ *s = ptr;
#ifdef CP_HAS_MARK
    (void)ledger;
    s->MARKER.value = marker;
#else
    (void)marker;
    s->GOOD.value = ledger[0];
    s->SCRAP.value = ledger[1];
    s->BOOKED.value = ledger[2];
#endif
}

static int cp_mark(void *ptr) {
#ifdef CP_HAS_MARK
    SORTCELL_data__ *s = ptr;
    return s->MARKER.value;
#else
    (void)ptr;
    return 0;
#endif
}
#include "reboot.h"

// Expose precisely these two operations for the separate tape checker.
void cp_load(void *p, const int *ledger, int marker) { cp_restore(p, ledger, marker); }
int cp_read(void *p) { return cp_mark(p); }
