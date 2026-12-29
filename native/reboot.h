// Shared native and WebAssembly fault fixture. A reset happens BETWEEN
// completed scans. The robot, network and physical clock are untouched.
// Modes 0..2 use the original block, 3..7 use the generated IEC decoders.
enum { CP_LOSS, CP_TOTALS_FIRST, CP_ID_FIRST, CP_BLIND, CP_NUMBER, CP_TRAY, CP_LATE, CP_SHORT_WORD };

typedef struct {
    int ledger[3];
    int marker;
} Durable;

static void cp_install(void *cell, int policy, const Durable *last, const Durable *older) {
    int ledger[3] = {0, 0, 0}, marker = 0;
    if (policy == CP_TOTALS_FIRST || policy == CP_ID_FIRST) {
        const Durable *totals = (policy == CP_TOTALS_FIRST) ? last : older;
        ledger[0] = totals->ledger[0];
        ledger[1] = totals->ledger[1];
        ledger[2] = (policy == CP_TOTALS_FIRST ? older : last)->ledger[2];
    } else if (policy >= CP_BLIND) {
        marker = (policy == CP_LATE ? older : last)->marker;
        if (policy == CP_SHORT_WORD && marker >= 0) marker &= 7;
    }
    cp_restore(cell, ledger, marker);
}

typedef struct {
    const int *cut;
    int policy, *words, index;
    Durable last, older;
    void *plc;
} ResetPlan;
#ifdef __wasm__
static ResetPlan *cp_job;
#else
static _Thread_local ResetPlan *cp_job;
#endif

static int cp_boundary_scan(void *unused, const int *x, int *y) {
    (void)unused;
    ResetPlan *r = cp_job;
    int i = r->index++;
    if (r->cut[i]) {
        cp_destroy(r->plc);
        r->plc = cp_create();
        if (!r->plc) return -1;
        cp_install(r->plc,r->policy,&r->last,&r->older);
    }
    cp_scan(r->plc,x,y);
    r->older = r->last;
    memcpy(r->last.ledger,y+GOOD,3*sizeof(int));
    r->words[i] = r->last.marker = cp_mark(r->plc);
    return 0;
}

int cp_restart(const int *p, const int *schedule, int nf, Row *rows, Event *events,
               int *ne, int policy, const int *cut, int *words) {
    if (cp_job || policy < CP_LOSS || policy > CP_SHORT_WORD || cut[0]) return -4;
    ResetPlan r = {0};
    r.cut = cut; r.words = words; r.policy = policy;
    r.plc = cp_create();
    if (!r.plc) return -2;
    cp_job = &r;
    int n = cp_run(p,schedule,nf,rows,events,cp_boundary_scan,ne);
    cp_job = NULL;
    cp_destroy(r.plc);
    return n;
}

// Independent cuts on a passing reference tape. The first pass establishes
// that this compiled variant produces exactly that tape without a reset.
// The second initializes a new POU at every boundary, executes ONE scan,
// and records a bit mask. A probe is not counted as a complete work order.
int cp_cuts(const Row *rows, int n, int policy, int *masks, int *words) {
    if (n < 1 || policy < CP_LOSS || policy > CP_SHORT_WORD) return -1;
    int y[NO];
    void *ref = cp_create();
    if (!ref) return -2;
    for (int i = 0; i < n; ++i) {
        cp_scan(ref,rows[i].x,y);
        for (int k = 0; k < NO; ++k) {
            if (y[k] != rows[i].y[k]) { cp_destroy(ref); return -3; }
        }
        words[i] = cp_mark(ref);
        if (words[i] < 0) { cp_destroy(ref); return -4; }
    }
    cp_destroy(ref);
    Durable older = {{0,0,0},0}, last = {{0,0,0},0};
    masks[0] = 0;
    for (int i = 1; i < n; ++i) {
        older = last;
        memcpy(last.ledger,rows[i-1].y+GOOD,3*sizeof(int));
        last.marker = words[i-1];
        void *fresh = cp_create();
        if (!fresh) return -2;
        cp_install(fresh,policy,&last,&older);
        cp_scan(fresh,rows[i].x,y);
        int different = 0;
        for (int k = 0; k < NO; ++k)
            if (y[k] != rows[i].y[k]) different |= (k >= GOOD && k <= BOOKED) ? 1 : 2;
        if (cp_mark(fresh) != words[i]) different |= 4;
        masks[i] = different;
        cp_destroy(fresh);
    }
    return n;
}
