// Independent first-scan oracle. The caller links this with one generated
// MATIEC block and supplies a codebook measured on clean runs.
#include <stdint.h>
#include <string.h>
#include "iec_std_lib.h"
#include "accessor.h"
#include "POUS.h"
#include "POUS.c"

static void evaluate(int token, const int *x, int *y) {
    SORTCELL_data__ s = {0};
    SORTCELL_init__(&s,0);
    s.MARKER.value = token;
    s.PERMIT.value = x[0]; s.FRAMEOK.value = x[1];
    s.BEAM.value = x[2]; s.SEATED.value = x[3]; s.MOVING.value = x[4];
    s.IMAGEOK.value = x[5]; s.IMAGEREJECT.value = x[6];
    s.DRIVEOK.value = x[7]; s.JAMMED.value = x[8]; s.ARMOK.value = x[9];
    s.BUSY.value = x[10]; s.RECEIPTREJECT.value = x[11];
    s.PARTID.value = x[12]; s.RECEIPT.value = x[13];
    SORTCELL_body__(&s);
    y[0]=s.CONVEYOR.value; y[1]=s.SERVO.value; y[2]=s.PICK.value;
    y[3]=s.DIVERT.value; y[4]=s.TICKET.value;
    y[5]=s.GOOD.value; y[6]=s.SCRAP.value; y[7]=s.BOOKED.value; y[8]=s.PHASE.value;
    y[9]=s.MARKER.value; y[10]=s.DECODED.value;
}

// Enumerate every setting of the other eleven Boolean signals and the
// current part ID, including physically inconsistent combinations.
int cp_cross(int m,int r,int n,int bin,const int *tags,int *counterexample) {
    int tested=0, x[14], actual[11];
    for (int flags=0; flags<2048; ++flags) {
        for (int i=0; i<11; ++i) x[i]=(flags>>i)&1;
        x[11]=bin; x[13]=n;
        for (int part=0; part<=6; ++part) {
            x[12]=part;
            const int allowed=x[0]&&x[1];
            const int advanced=allowed&&n>m;
            const int count=m+advanced, rejects=r+advanced*bin;
            const int load=allowed && !x[10] && part;
            const int drive=load && !x[3] && x[7] && !x[8];
            const int pick=load && x[2] && x[3] && !x[4] && x[5] && x[9];
            const int phase=!allowed?0:x[10]?4:!part?5:!x[2]||!x[3]?1:pick?3:2;
            int expected[]={drive,allowed&&x[9],pick,pick&&x[6],pick?part:0,
                            count-rejects,rejects,count,phase,tags[7*count+rejects],1};
            evaluate(tags[7*m+r],x,actual);
            for (int i=0;i<11;++i) {
                if (actual[i]!=expected[i]) {
                    counterexample[0]=flags; counterexample[1]=part;
                    counterexample[2]=i; counterexample[3]=expected[i]; counterexample[4]=actual[i];
                    return -1;
                }
            }
            ++tested;
        }
    }
    return tested;
}
