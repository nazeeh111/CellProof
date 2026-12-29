// Separate replay of measured command changes. No collector reset code.
// Link a freshly generated MATIEC block for each of the four programs.
#include "../native/scan.c"
#include "../native/twin.c"

static _Thread_local const int *commands;
static _Thread_local int remaining;

static int drive(void *unused,const int *x,int *y) {
    (void)unused; (void)x;
    if (remaining<=0) return 1;
    memcpy(y,commands,NO*sizeof(int));
    commands+=NO;
    --remaining;
    return 0;
}

int play_commands(int *p,int *f,int count,Row *rows,Event *events,int *ne,
                  const int *start,int size) {
    if (size<=0 || size!=1+p[12]/p[0]) return -1;
    commands=start;
    remaining=size;
    int k=cp_run(p,f,count,rows,events,drive,ne);
    commands=NULL;
    return remaining ? -1 : k;
}

static void from_storage(SORTCELL_data__ *s,int kind,int i,const Row *rows,const int *written) {
    memset(s,0,sizeof(*s));
    SORTCELL_init__(s,0);
    if (i<=0) return;
#ifdef HAS_TOKEN
    (void)rows;
    int pos=i-(kind==6 ? 2 : 1);
    int v=pos<0?0:written[pos];
    if (kind==7) v%=8;
    s->MARKER.value=v;
#else
    (void)written;
    if (kind==0) return;
    int totals=i-(kind==1?1:2);
    int cursor=i-(kind==1?2:1);
    if (totals>=0) {
        s->GOOD.value=rows[totals].y[5];
        s->SCRAP.value=rows[totals].y[6];
    }
    if (cursor>=0) s->BOOKED.value=rows[cursor].y[7];
#endif
}

static int read_symbol(const SORTCELL_data__ *s) {
#ifdef HAS_TOKEN
    return s->MARKER.value;
#else
    (void)s;
    return 0;
#endif
}

// cut == 0 for clean execution and all independent probes, -1 for a
// reset before every positive scan, otherwise the one scan index.
int check_commands(const Row *rows,int n,int kind,int cut,int *marks,int *masks) {
    SORTCELL_data__ s;
    if (cut < -1 || cut>=n || kind<0 || kind>7) return -1;
    for (int i=0; i<n; i++) {
        if (!i || cut==-1 || cut==i) from_storage(&s,kind,i,rows,marks);
        int actual[NO];
        cp_scan(&s,rows[i].x,actual);
        if (memcmp(actual,rows[i].y,sizeof(actual))) return i;
        marks[i]=read_symbol(&s);
    }
    if (cut==0) {
        masks[0]=0;
        for (int i=n-1; i>=1; --i) {
            from_storage(&s,kind,i,rows,marks);
            int actual[NO];
            cp_scan(&s,rows[i].x,actual);
            const int *want=rows[i].y;
            int tallies=memcmp(want+5,actual+5,3*sizeof(int))!=0;
            int outputs=memcmp(want,actual,5*sizeof(int))!=0 || actual[8]!=want[8];
            masks[i]=tallies+2*outputs+4*(read_symbol(&s)!=marks[i]);
        }
    }
    return n;
}
