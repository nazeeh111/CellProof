// Deterministic, offline plant. Distances in micrometres, time in ms.
// This translation unit has no knowledge of the ST policy or its internal state.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { PAUSE, GLINT, BRAKE, JAM, ARM, CAMERA, LINK,
       BOUNCE, REFLECTION, INERTIA, WEDGE, BROWNOUT, LENS, REORDER, OCCLUSION };
enum { LOAD, SEAT, INSPECT, GRIP, DROP, HOME, DRY, COAST, BLIND, WRONG,
       DISCARDED, SUSPEND, RESUME };
enum { PERMIT, VALID, BEAM, SEATED, MOVING, IMAGE, REJECT, DRIVE_OK,
       JAMMED, ARM_OK, BUSY, RECEIPT_REJECT, PART, RECEIPT, NI };
enum { DRIVE, SERVO, PICK, DIVERT, TICKET, GOOD, SCRAP, BOOKED, PHASE, NO };
enum { STATION = 240000, MAX_AGE = 42, RING = 128, MAX_EVENTS = 4096 };

typedef struct {
    int ms, age, part, position, velocity, motion, deposited, good, scrap, faults;
    int x[NI], y[NO];
} Row;
typedef struct { int ms, code, id, value; } Event;
typedef struct { int next, stamp, x[NI]; } Packet;
typedef int (*Scan)(void *, const int *, int *);
void *cp_create(void);
void cp_destroy(void *);
void cp_scan(void *, const int *, int *);

static int min_i(int a, int b) { return a < b ? a : b; }
static int max_i(int a, int b) { return a > b ? a : b; }
static int quality(int mask, int id) { return id && ((mask >> (id-1)) & 1); }
#define ACTIVE(k) ((faults >> (k)) & 1)
#define LOG(kind, who, val) do { if (ne >= MAX_EVENTS) { cp_destroy(plc); return -1; } \
    events[ne++] = (Event){t,kind,who,val}; } while (0)

// The caller supplies one row per scan through the fixed deadline, including
// the idle tail. All ring delays are below 128 ms. No implicit run-to-success.
int cp_run(const int *p, const int *schedule, int nf, Row *rows, Event *events,
           Scan exchange, int *n_events) {
    const int scan=p[0], bus=p[1], rx=p[2], tx=p[3], speed=p[4], coast=p[5],
              dwell=p[6], cycle=p[7], alt=p[8], size=p[9], rejects=p[10],
              offset=p[11], end=p[12];
    int nr=0, ne=0, t=0, previous=1, next_sample=offset;
    int id=1, pos=0, v=0, seen=0, exposure=0, seated=0;
    int busy=0, motion=0, duration=cycle, bin=0, released=0;
    int last=0, last_bin=0, count[2]={0}, stamp=-1000;
    int x[NI]={0}, u[NO]={0}, due[16]={0}, pending[16][NO]={0};
    Packet packets[RING]={0};
    int heads[RING]={0}, tails[RING]={0}, refused=0;
    void *plc = exchange ? NULL : cp_create();
    if (!exchange && !plc) return -2;
    LOG(LOAD,1,quality(rejects,1));
    for (t=0; t<=end; ++t) {
        int faults=0;
        for (int j=0; j<nf; ++j) {
            const int *a=schedule+3*j;
            if (a[1]<=t && t<a[1]+a[2]) faults |= 1<<a[0];
        }
        const int permit=!(ACTIVE(PAUSE) || (ACTIVE(BOUNCE) && (t/17)%3!=0));
        const int jam=ACTIVE(JAM) || (ACTIVE(WEDGE) && pos>=85000);
        const int drive_ok=!ACTIVE(BROWNOUT);
        const int arm_ok=!(ACTIVE(ARM) || ACTIVE(BROWNOUT));
        if (previous!=permit) LOG(permit?RESUME:SUSPEND,id,busy);
        previous=permit;

        // A held packet cannot restore power. The permit is a direct local
        // input to this simulation, independent of the sampled bus image.
        if (due[t%16]==t+1) memcpy(u,pending[t%16],sizeof u);
        if (t==next_sample) {
            next_sample+=bus+(alt ? ((t*7+id*3)%5) : 0);
            if (!ACTIVE(LINK)) {
                int latency=rx+(alt ? (3*t+id)%4 : 0);
                if (ACTIVE(REORDER)) latency+=((t/83)%3==0) ? 68 : 51;
                // Delays can coincide. At most one frame per sample is in
                // flight, stored by its sample time, never by arrival time.
                Packet *q=&packets[t%RING];
                q->stamp=t;
                int slot=(t+latency)%RING;
                q->next=0;
                if (heads[slot]) packets[tails[slot]-1].next=t%RING+1;
                else heads[slot]=t%RING+1;
                tails[slot]=t%RING+1;
                int beam=seated || ACTIVE(GLINT) ||
                        (ACTIVE(REFLECTION) && pos>60000 && ((t/11)%3==1));
                q->x[BEAM]=beam && !ACTIVE(OCCLUSION);
                q->x[SEATED]=seated;
                q->x[MOVING]=v>0;
                q->x[IMAGE]=seen;
                q->x[REJECT]=seen && quality(rejects,id);
                q->x[DRIVE_OK]=drive_ok;
                q->x[JAMMED]=jam;
                q->x[ARM_OK]=arm_ok;
                q->x[BUSY]=busy;
                q->x[RECEIPT_REJECT]=last_bin;
                q->x[PART]=id;
                q->x[RECEIPT]=last;
            }
        }
        // Process coincident arrivals oldest first, rejecting regressions.
        for (int i=heads[t%RING]; i; i=packets[i-1].next) {
            Packet *q=&packets[i-1];
            if (q->stamp>stamp) {
                stamp=q->stamp;
                memcpy(x,q->x,sizeof x);
            } else LOG(DISCARDED,q->stamp,stamp);
        }
        heads[t%RING]=0;
        if (t%scan==0) {
            Row *r=&rows[nr++];
            x[PERMIT]=permit;
            x[VALID]=(t-stamp<=MAX_AGE);
            r->ms=t; r->age=stamp<0 ? -1 : t-stamp;
            r->part=id; r->position=pos; r->velocity=v;
            r->motion=busy ? (1000*motion/duration) : 0;
            r->deposited=last; r->good=count[0]; r->scrap=count[1];
            r->faults=faults;
            memcpy(r->x,x,sizeof x);
            if (exchange) {
                if (exchange(NULL,x,r->y)) return -3;
            } else cp_scan(plc,x,r->y);
            if (tx) {
                due[(t+tx)%16]=t+tx+1;
                memcpy(pending[(t+tx)%16],r->y,sizeof u);
            } else memcpy(u,r->y,sizeof u);
        }
        // A ticket is consumed at most once by the robot. No equivalently
        // helpful assumption is made about the controller's counters.
        if (!u[PICK]) refused=0;
        if (!busy && permit && arm_ok && u[SERVO] && u[PICK] && u[TICKET]>last) {
            if (!seated || u[TICKET]!=id) {
                if (!refused) LOG(DRY,u[TICKET],pos);
                refused=1;
            } else {
                if (v) LOG(COAST,id,v);
                if (!seen) LOG(BLIND,id,exposure);
                busy=1; motion=0; bin=u[DIVERT]!=0; released=0;
                duration=cycle+(alt ? (id%3+1)*23 : 0);
                LOG(GRIP,id,bin);
                seated=seen=0; exposure=0;
            }
        }
        if (busy && permit && arm_ok && u[SERVO]) {
            ++motion;
            if (!released && 10*motion>=7*duration) {
                released=1; last=id; last_bin=bin;
                ++count[bin];
                LOG(DROP,id,bin);
                if (bin!=quality(rejects,id)) LOG(WRONG,id,bin);
            }
            if (motion>=duration) {
                LOG(HOME,id,0);
                busy=0; motion=pos=0;
                id=last<size ? last+1 : 0;
                if (id) LOG(LOAD,id,quality(rejects,id));
            }
        }
        // The stop locates the part while the rollers coast. The mismatch
        // model has load-dependent acceleration, drag and slip, and longer
        // transfers. It does not merely change the nominal scan period.
        int powered=permit && u[DRIVE] && drive_ok && !jam && !busy;
        int target=powered ? speed : 0;
        int tau=coast+(ACTIVE(BRAKE)?175:0)+(ACTIVE(INERTIA)?110:0);
        if (v<target) {
            int rise=alt ? max_i(3,(target-v)/13) : (speed+9)/10;
            v=min_i(target,v+rise);
        } else if (v>target) {
            int drag=alt ? max_i(1,(v+speed/2)/tau) : max_i(1,(speed+tau-1)/tau);
            v=max_i(target,v-drag);
        }
        if (id && !busy && !seated && !jam) {
            pos+=alt ? (v*(880+(id*29)%91))/1000 : v;
            if (pos>=STATION) {
                pos=STATION; seated=1;
                LOG(SEAT,id,v);
            }
        }
        if (seated && !seen) {
            if (ACTIVE(LENS)) exposure=0;
            else if (!ACTIVE(CAMERA)) ++exposure;
            if (exposure>=dwell+(alt ? id*5 : 0)) {
                seen=1;
                LOG(INSPECT,id,quality(rejects,id));
            }
        }
    }
    cp_destroy(plc);
    *n_events=ne;
    return nr;
}
