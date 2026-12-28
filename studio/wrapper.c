// Included after the generated controllers and native plant.
static int arguments[13+8*3];
static Row samples[2363];
static Event changes[MAX_EVENTS];
static int n_changes;

int *args(void) { return arguments; }
Row *rows(void) { return samples; }
Event *events(void) { return changes; }
int event_count(void) { return n_changes; }

int replay(int program,int count) {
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
    return cp_run(p,p+13,count,samples,changes,NULL,&n_changes);
}
