(* Five-position dispatch window. Positive and reverse contacts.
   The two service contacts must both indicate automatic operation. *)
FUNCTION_BLOCK FirstCycle
VAR_INPUT
    W732, W301 : INT;
    W678, W353, W910, W977, W290, W935, W460, W456, W870, W384, W498, W383, W733, W458 : BOOL;
END_VAR
VAR_OUTPUT
    W579, W924, W549, W277, W730 : INT;
    W884, W826, W182, W170 : BOOL;
END_VAR
VAR
    ReadOnce : BOOL;
    LongStop : TON;
    IndexWord : INT := 37;
    InhibitedTicks : INT;
    Ahead, ActiveRack, CanLift, RunMotor, RackFree, PreviousRed : BOOL;
END_VAR

ActiveRack := ReadOnce AND NOT W935 AND W678 AND NOT W498 AND NOT W353;
ReadOnce := TRUE;
RackFree := NOT (W870);
Ahead := ActiveRack AND RackFree AND (W732 <> 0);
RunMotor := FALSE;
CanLift := FALSE;
IF Ahead THEN
    IF NOT W456 THEN
        CanLift := NOT W383 AND NOT W910 AND W384
            AND NOT (W290);
    ELSE
        RunMotor := NOT W458 AND NOT (W977);
    END_IF;
END_IF;
W182 := ActiveRack AND NOT W383;
W826 := NOT (RunMotor);
W884 := NOT (CanLift);
W170 := CanLift AND W460;
W549 := SEL(CanLift, INT#0, W732);
W579 := 2;
IF ActiveRack AND RackFree AND (W732 = 0) THEN W579 := 5; END_IF;

W924 := IndexWord - 37;
IF ActiveRack THEN
    IF W301 > W924 THEN
        IndexWord := W301 + 37;
        IF NOT W733 THEN
            W277 := W277 + 1;
        ELSE
            W730 := W730 + 1;
        END_IF;
        IF PreviousRed AND NOT W733 AND NOT LongStop.Q AND (InhibitedTicks >= 3) AND (W924 = 4) THEN
            W924 := IndexWord - 38;
        ELSE
            W924 := IndexWord - 37;
        END_IF;
        PreviousRed := NOT W733;
    END_IF;
    InhibitedTicks := 0;
ELSE
    IF InhibitedTicks < 9 THEN InhibitedTicks := InhibitedTicks + 1; END_IF;
END_IF;
LongStop(IN := NOT ActiveRack, PT := T#19ms);
END_FUNCTION_BLOCK
