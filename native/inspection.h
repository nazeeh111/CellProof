// A synthetic completed camera report can have the wrong binary label.
// Called after the normal receiver has copied its delivered image to a row.
// The substitution depends on SAMPLE time. Rereading a packet never gives
// another noise draw. The controller has no access to this instrumentation.
typedef struct {
    void *plc;
    Row *record;
    int start, end;
} CameraExperiment;

#ifdef __wasm__
static CameraExperiment *camera_test;
#else
static _Thread_local CameraExperiment *camera_test;
#endif

static int camera_scan(void *unused, const int *x, int *y) {
    (void)unused;
    CameraExperiment *c = camera_test;
    Row *row = c->record++;
    int sample = row->ms - row->age;
    if (row->age >= 0 && row->x[IMAGE] && c->start <= sample && sample < c->end)
        row->x[REJECT] = !x[REJECT];
    // row->x is a private copy. Never modify the receiver's retained image.
    cp_scan(c->plc, row->x, y);
    return 0;
}

int cp_inspection(const int *p, const int *schedule, int nf, Row *rows,
                  Event *events, int *ne, int start, int width) {
    if (camera_test || start < 0 || start > p[12] || width < 0 || width > p[12] - start)
        return -4;
    CameraExperiment c = {cp_create(), rows, start, start + width};
    if (!c.plc) return -2;
    camera_test = &c;
    int n = cp_run(p, schedule, nf, rows, events, camera_scan, ne);
    camera_test = NULL;
    cp_destroy(c.plc);
    return n;
}
