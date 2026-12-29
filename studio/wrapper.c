// Included after the generated controllers and native plant.
static int arguments[13+8*3];
static Row samples[2363];
static Event changes[MAX_EVENTS];
static int n_changes;

int *args(void) { return arguments; }
Row *rows(void) { return samples; }
Event *events(void) { return changes; }
int event_count(void) { return n_changes; }

static int select_program(int program,int count) {
    if (program<0 || program>=N_PROGRAMS || count<0 || count>8) return -1;
    int *p=arguments;
    const int lo[]={4,2,0,0,550,3,10,210,0,1,0,0,1950};
    const int hi[]={25,21,17,14,1500,60,150,700,1,6,63,20,9450};
    for (int i=0;i<13;i++) if (p[i]<lo[i] || p[i]>hi[i]) return -2;
    if (p[12]!=1500*p[9]+450) return -3;
    for (int i=13;i<13+3*count;i+=3)
        if (p[i]<0 || p[i]>14 || p[i+1]<0 || p[i+1]>=p[12] || p[i+2]<1 ||
            p[i+2]>1500 || p[i+1]+p[i+2]>p[12]) return -4;
    selected=program;
    n_changes=0;
    return 0;
}

int replay(int program, int count) {
    int err = select_program(program, count);
    if (err) return err;
    return cp_run(arguments,arguments+13,count,samples,changes,NULL,&n_changes);
}

static int rule[5];
int hit_time(void) { return rule[3]; }
int fire_time(void) { return rule[4]; }

int react(int program, int count, int key, int id, int delay, int kind, int width) {
    int err = select_program(program, count);
    if (err) return err;
    if (count >= 8 || key < 0 || key > 7 || id < 0 || id > 6 ||
        ((key == 0) != (id == 0)) || delay < 0 || (key && !delay) ||
        delay > 9450 || kind < 0 || kind > 14 || width < 1 || width > 1500 ||
        delay + width > 9450) return -5;
    rule[0] = key;
    rule[1] = id;
    rule[2] = delay;
    rule[3] = rule[4] = -1;
    int *slot=arguments+13+3*count;
    slot[0]=kind;
    slot[2]=width;
    return cp_observe(arguments,arguments+13,count,samples,changes,&n_changes,rule);
}

int camera(int program, int count, int start, int width) {
    int err = select_program(program, count);
    if (err) return err;
    return cp_inspection(arguments, arguments+13, count, samples, changes,
                         &n_changes, start, width);
}


// A negative cut requests a reset before every positive scan. Zero
// requests one independent first-scan probe at every possible boundary.
static int marks[2363], masks[2363], resets[2363];
int *restart_words(void) { return marks; }
int *restart_masks(void) { return masks; }
int reboot(int program,int count,int policy,int cut) {
    if (policy<0 || policy>=8 || program!=cp_model[policy]) return -6;
    int err=select_program(program,count);
    if (err) return err;
    int size=1+arguments[12]/arguments[0];
    if (cut < -1 || cut >= size) return -7;
    if (!cut) {
        int n=cp_run(arguments,arguments+13,count,samples,changes,NULL,&n_changes);
        if (n!=size) return -8;
        return cp_cuts(samples,n,policy,masks,marks);
    }
    for (int i=0;i<size;++i) resets[i]=i && (cut==-1 || cut==i);
    return cp_restart(arguments,arguments+13,count,samples,changes,&n_changes,
                      policy,resets,marks);
}

// The studio's declaration adapter emits a local WebAssembly scan function.
// It replaces only this reserved callback, never an existing library item.
// The input and output images use the normal cp_run ABI.
static int unbound_scan(void *ctx,const int *x,int *y) {
    (void)ctx; (void)x; (void)y;
    return -1;
}
int adapter_slot(void) { return (int)(unsigned long)&unbound_scan; }
int custom_run(int count,int slot) {
    int err=select_program(0,count);
    if (err) return err;
    volatile int reserved=adapter_slot();
    if (slot!=reserved) return -9;
    Scan bound=(Scan)(unsigned long)reserved;
    return cp_run(arguments,arguments+13,count,samples,changes,bound,&n_changes);
}
