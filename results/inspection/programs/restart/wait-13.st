(* One cyclic instance per simulated line. Positive, consecutive ticket IDs.
   The acknowledgement register holds the last committed physical deposit. *)
FUNCTION_BLOCK SortCell
VAR_INPUT
    Permit, FrameOK, Beam, Seated, Moving, ImageOK, ImageReject : BOOL;
    DriveOK, Jammed, ArmOK, Busy, ReceiptReject : BOOL;
    PartID, Receipt : DINT;
END_VAR
VAR_OUTPUT
    Conveyor, Servo, Pick, Divert : BOOL;
    Ticket, Good, Scrap, Booked, Phase : DINT;
END_VAR
VAR
    JamTrip, HoldArm, Ready, Located, Stopped : BOOL;
    WaitScans, BrakeScans : DINT;
    OpinionID, ElapsedScans : DINT;
    OpinionReject, Eligible, Confirmed : BOOL;
END_VAR

(* Wait 13 elapsed task periods. Repeated scans can share one image. *)
Eligible := Permit AND FrameOK AND ImageOK AND Seated AND Beam
            AND NOT Busy AND (PartID > 0);
ElapsedScans := MIN(1000, ElapsedScans + 1);
IF Eligible AND ((OpinionID <> PartID) OR (OpinionReject <> ImageReject)) THEN
    OpinionID := PartID;
    OpinionReject := ImageReject;
    ElapsedScans := 0;
END_IF;
Confirmed := Eligible AND (ElapsedScans >= 13);

Conveyor := FALSE;
Servo := FALSE;
Pick := FALSE;
Divert := FALSE;
Ticket := 0;
Phase := 0;

IF FrameOK THEN
    IF Jammed THEN
        JamTrip := TRUE;
    ELSIF DriveOK THEN
        JamTrip := FALSE;
    END_IF;
    IF NOT ArmOK AND Busy THEN
        HoldArm := TRUE;
    ELSIF ArmOK THEN
        HoldArm := FALSE;
    END_IF;
    IF Seated AND NOT ImageOK THEN
        WaitScans := MIN(1000, WaitScans + 1);
    ELSE
        WaitScans := 0;
    END_IF;
    IF Seated AND Moving THEN
        BrakeScans := MIN(1000, BrakeScans + 1);
    ELSE
        BrakeScans := 0;
    END_IF;
END_IF;

IF Permit AND FrameOK THEN
    IF Receipt > Booked THEN
        IF ReceiptReject THEN
            Scrap := Scrap + 1;
        ELSE
            Good := Good + 1;
        END_IF;
        Booked := Receipt;
    END_IF;
    Servo := ArmOK AND NOT HoldArm;
    Located := Seated AND Beam;
    Stopped := NOT Moving;
    Ready := ImageOK AND Confirmed;
    IF Busy THEN
        Phase := 4;
    ELSIF PartID > 0 THEN
        IF NOT Located THEN
            Phase := 1;
            Conveyor := DriveOK AND NOT JamTrip AND NOT Seated;
        ELSIF NOT Stopped OR NOT Ready OR NOT Servo THEN
            Phase := 2;
        ELSE
            Phase := 3;
            Ticket := PartID;
            Divert := ImageReject;
            Pick := TRUE;
        END_IF;
    ELSE
        Phase := 5;
    END_IF;
END_IF;
END_FUNCTION_BLOCK
