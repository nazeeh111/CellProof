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
    FirstCycle : BOOL := TRUE;
    Decoded : BOOL;
END_VAR
VAR RETAIN
    Marker : DINT := 0;
END_VAR

(* blind decoder. Only Marker is restored by the test runtime. *)
IF FirstCycle THEN
    FirstCycle := FALSE;
    Decoded := FALSE;
    CASE Marker OF
        0:
            Booked := 0; Scrap := 0; Decoded := TRUE;
        1:
            Booked := 1; Scrap := 0; Decoded := TRUE;
        2:
            Booked := 3; Scrap := 0; Decoded := TRUE;
        3:
            Booked := 2; Scrap := 0; Decoded := TRUE;
        5:
            Booked := 6; Scrap := 0; Decoded := TRUE;
        6:
            Booked := 4; Scrap := 0; Decoded := TRUE;
        7:
            Booked := 5; Scrap := 0; Decoded := TRUE;
        8:
            Booked := 3; Scrap := 3; Decoded := TRUE;
        9:
            Booked := 4; Scrap := 3; Decoded := TRUE;
        10:
            Booked := 6; Scrap := 3; Decoded := TRUE;
        11:
            Booked := 5; Scrap := 3; Decoded := TRUE;
        12:
            Booked := 4; Scrap := 4; Decoded := TRUE;
        13:
            Booked := 5; Scrap := 4; Decoded := TRUE;
        15:
            Booked := 6; Scrap := 4; Decoded := TRUE;
        16:
            Booked := 1; Scrap := 1; Decoded := TRUE;
        17:
            Booked := 2; Scrap := 1; Decoded := TRUE;
        18:
            Booked := 4; Scrap := 1; Decoded := TRUE;
        19:
            Booked := 3; Scrap := 1; Decoded := TRUE;
        20:
            Booked := 6; Scrap := 6; Decoded := TRUE;
        22:
            Booked := 5; Scrap := 1; Decoded := TRUE;
        23:
            Booked := 6; Scrap := 1; Decoded := TRUE;
        24:
            Booked := 2; Scrap := 2; Decoded := TRUE;
        25:
            Booked := 3; Scrap := 2; Decoded := TRUE;
        26:
            Booked := 5; Scrap := 2; Decoded := TRUE;
        27:
            Booked := 4; Scrap := 2; Decoded := TRUE;
        28:
            Booked := 5; Scrap := 5; Decoded := TRUE;
        29:
            Booked := 6; Scrap := 5; Decoded := TRUE;
        30:
            Booked := 6; Scrap := 2; Decoded := TRUE;
    END_CASE;
    Good := Booked - Scrap;
END_IF;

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

IF Permit AND FrameOK AND Decoded THEN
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
    Ready := ImageOK;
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

(* Persist this symbol at publication. No clock or order inputs. *)
IF Decoded THEN
    CASE (8 * Booked + Scrap) OF
        0: Marker := 0;
        8: Marker := 1;
        9: Marker := 16;
        16: Marker := 3;
        17: Marker := 17;
        18: Marker := 24;
        24: Marker := 2;
        25: Marker := 19;
        26: Marker := 25;
        27: Marker := 8;
        32: Marker := 6;
        33: Marker := 18;
        34: Marker := 27;
        35: Marker := 9;
        36: Marker := 12;
        40: Marker := 7;
        41: Marker := 22;
        42: Marker := 26;
        43: Marker := 11;
        44: Marker := 13;
        45: Marker := 28;
        48: Marker := 5;
        49: Marker := 23;
        50: Marker := 30;
        51: Marker := 10;
        52: Marker := 15;
        53: Marker := 29;
        54: Marker := 20;
    END_CASE;
END_IF;
END_FUNCTION_BLOCK
