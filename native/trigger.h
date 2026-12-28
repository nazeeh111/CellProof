// Include after the ordinary plant. This observer sees only delivered input
// words and the scan clock. It may arm one future simulation disturbance.
// No controller state, unsampled physical data or future observations.
typedef struct {
    void *plc;
    int *slot;
    int milestone, ticket, delay, scan, end;
    int now, hit;
} Observer;

#ifdef __wasm__
static Observer *running;
#else
static _Thread_local Observer *running;
#endif

static int matches(const int *x, int key, int id) {
    if (!x[PERMIT] || !x[VALID]) return 0;
    if (key == 7) return x[RECEIPT] == id;
    if (x[PART] != id) return 0;
    switch (key) {
        case 1: return 1;
        case 2: return x[MOVING];
        case 3: return x[SEATED];
        case 4: return x[SEATED] && !x[MOVING];
        case 5: return x[SEATED] && x[IMAGE];
        case 6: return x[BUSY];
        default: return 0;
    }
}

static int observe_scan(void *unused, const int *x, int *y) {
    (void)unused;
    Observer *o = running;
    if (o->hit < 0 && matches(x, o->milestone, o->ticket)) {
        o->hit = o->now;
        int at = o->hit + o->delay;
        if (at + o->slot[2] <= o->end) o->slot[1] = at;
    }
    cp_scan(o->plc, x, y);
    o->now += o->scan;
    return 0;
}

// The caller reserves the last schedule slot for the new injection. Its
// start is outside the horizon until a match. The ordinary twin samples
// that schedule on every tick. Delay is strictly positive for a sensor rule.
int cp_observe(const int *p, int *schedule, int background, Row *rows,
               Event *events, int *ne, int *rule) {
    if (running || background < 0 || background >= 8 ||
        rule[0] < 0 || rule[0] > 7 || rule[1] < 0 || rule[1] > 6 ||
        rule[2] < 0 || rule[2] > 9450 || (rule[0] && (!rule[1] || !rule[2])))
        return -4;
    int *slot = schedule + 3 * background;
    Observer current = {NULL,slot,rule[0],rule[1],rule[2],p[0],p[12],0,-1};
    if (!current.milestone) {
        current.hit = 0;
        if (current.delay + slot[2] <= current.end) slot[1] = current.delay;
        else slot[1] = current.end + 1;
    } else slot[1] = current.end + 1;
    current.plc = cp_create();
    if (!current.plc) return -2;
    running = &current;
    int n = cp_run(p, schedule, background+1, rows, events, observe_scan, ne);
    running = NULL;
    cp_destroy(current.plc);
    rule[3] = current.hit;
    rule[4] = slot[1] > current.end ? -1 : slot[1];
    return n;
}
