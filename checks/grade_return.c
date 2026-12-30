// Independent batch readback of the public Row/Event ABI. The simulators
// and both freshly compiled programs come from the caller. This checker
// does not include the simulator, the code generator, or the search.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    int ms, age, part, position, velocity, motion, deposited, good, scrap, faults;
    int x[14], y[9];
} Row;
typedef struct { int ms, code, id, value; } Event;
typedef int (*Exchange)(void *, const int *, int *);
typedef int (*Run)(const int *, const int *, int, Row *, Event *, Exchange, int *);
typedef void *(*Create)(void);
typedef void (*Step)(void *, const int *, int *);
typedef void (*Destroy)(void *);
typedef struct {
    int release, seen, end, max_age, station, base, cap;
} Bounds;
_Static_assert(sizeof(Row)==33*sizeof(int) && sizeof(Event)==4*sizeof(int), "Unexpected record layout");

static int minimum(int x, int y) { return x<y ? x : y; }

// Return only success or rejection. Every rejection is repeated with
// the Python checker to obtain the exact offending job and obligation.
int cp_accepted(const int *p, const int *f, const Bounds *b,
                const Row *old, const Row *now, int count,
                const Event *prior, const Event *events, int ne,
                void *tape, Step scan) {
    const int n=p[9], finish=p[12], off=f[1]+f[2];
    const int limit=minimum(finish-1,b->base+minimum(f[2],b->cap));
    int grade[7]={0}, rejected[7]={0}, release[7]={0};
    int stage=0, home=0, previous=-1;
    if (count!=1+finish/p[0] || memcmp(prior,events,(size_t)ne*sizeof(Event))) return 0;
    for (int k=1;k<=n;++k) {
        grade[k]=(p[10]>>(k-1))&1;
        rejected[k]=rejected[k-1]+grade[k];
    }
    for (int i=0;i<ne;++i) {
        const Event e=events[i];
        if (e.ms<previous || e.ms>finish || e.code<0 || e.code>12) return 0;
        previous=e.ms;
        if (e.code<6) {
            if (stage>=6*n || e.id!=1+stage/6 || e.code!=stage%6) return 0; // A01
            if (e.code!=1 && e.code!=5 && e.value!=grade[e.id]) return 0; // A02
            if (e.code==4) release[e.id]=e.ms;
            if (e.code==5) home=e.ms;
            ++stage;
        } else if (e.code<=9) return 0;
    }
    if (stage!=6*n || !home || home>limit) return 0;
    int physical=0, received=0, due=0;
    previous=-1;
    for (int i=0;i<count;++i) {
        const Row *a=&old[i], *r=&now[i];
        const int *x=r->x, *y=r->y;
        const int t=i*p[0], sample=r->age<0 ? -1 : t-r->age;
        const int fresh=r->age>=0 && r->age<=b->max_age;
        const int permitted=!(f[0]==0 && f[1]<=t && t<off);
        // Protect the motion, all inputs, all commands and the phase.
        if (memcmp(a,r,29*sizeof(int)) || a->y[8]!=y[8]) return 0;
        int reply[9]={0};
        scan(tape,a->x,reply);
        if (memcmp(reply,y,sizeof reply)) return 0;
        if (t!=r->ms || sample<previous || sample>t || x[0]!=permitted || x[1]!=fresh ||
            r->position<0 || r->position>b->station) return 0; // A07
        previous=sample;
        while (physical<n && release[physical+1]<t) ++physical;
        while (received<n && release[received+1]<sample) ++received;
        if (r->deposited!=physical || r->scrap!=rejected[physical] ||
            r->good!=physical-rejected[physical] || x[13]!=received || x[11]!=grade[received]) return 0;
        if (fresh && permitted) due=received;
        else if (y[0] || y[1] || y[2]) return 0; // A03
        if (y[5]!=due-rejected[due] || y[6]!=rejected[due] || y[7]!=due) return 0; // A04
        if (y[2] && !(x[2] && x[3] && !x[4] && x[5] && y[3]==x[6] && x[9] &&
                      !x[10] && y[4]==x[12] && y[4]>=1 && y[4]<=n && y[1] && !y[0])) return 0; // A06
    }
    const Row *last=&now[count-1];
    return due==n && !last->part && !last->y[0] && !last->y[2] && last->y[8]==5; // A05
}

// Enumerate raw intervals. No use is made of scan masks or plant-state
// equivalence. 'out' contains the trial count followed by the first
// rejected start and duration (zero when all pass).
int cp_compare(Run original, Run changed, Create create, Step scan, Destroy destroy,
               const int *p, const Bounds *b, int kind, int *out) {
    if (p[0]<4 || p[9]<1 || p[9]>6 || p[12]!=1500*p[9]+450 ||
        b->release<0 || b->release>=b->seen || b->release+1>=b->end ||
        b->end>p[12] || (kind!=0 && kind!=6)) return -1;
    const int nr=1+p[12]/p[0], ne=4096;
    Row *rows=calloc(2*(size_t)nr,sizeof(Row));
    Event *events=calloc(2*ne,sizeof(Event));
    int status=-2;
    if (!rows || !events) goto done;
    out[0]=out[1]=out[2]=0;
    for (int w=1;w<b->end-b->release;++w) {
        const int last=minimum(b->seen,b->end-w);
        for (int t=b->release+1;t<=last;++t) {
            const int f[]={kind,t,w};
            int na=0, nb=0;
            if (original(p,f,1,rows,events,NULL,&na)!=nr ||
                changed(p,f,1,rows+nr,events+ne,NULL,&nb)!=nr ||
                na<0 || nb<0 || na>ne || nb>ne) { status=-3; goto done; }
            void *tape=create();
            if (!tape) goto done;
            int ok=na==nb && cp_accepted(p,f,b,rows,rows+nr,nr,events,events+ne,nb,tape,scan);
            destroy(tape);
            ++out[0];
            if (!ok) { out[1]=t; out[2]=w; status=0; goto done; }
        }
    }
    status=1;
done:
    free(rows);
    free(events);
    return status;
}
