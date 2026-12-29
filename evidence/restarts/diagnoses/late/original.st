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

(* tray decoder. Only Marker is restored by the test runtime. *)
IF FirstCycle THEN
    FirstCycle := FALSE;
    Decoded := FALSE;
    CASE Marker OF
        0:
            IF ((Receipt = 0) AND NOT ReceiptReject) OR (Receipt = 1) THEN
                Booked := 0; Scrap := 0; Decoded := TRUE;
            ELSIF (Receipt = 2) OR (Receipt = 3) THEN
                Booked := 2; Scrap := 1; Decoded := TRUE;
            ELSIF (Receipt = 4) OR (Receipt = 5) THEN
                Booked := 4; Scrap := 2; Decoded := TRUE;
            ELSIF (Receipt = 6) THEN
                Booked := 6; Scrap := 3; Decoded := TRUE;
            END_IF;
        1:
            IF ((Receipt = 1) AND NOT ReceiptReject) OR (Receipt = 2) THEN
                Booked := 1; Scrap := 0; Decoded := TRUE;
            ELSIF (Receipt = 3) OR (Receipt = 4) THEN
                Booked := 3; Scrap := 1; Decoded := TRUE;
            ELSIF (Receipt = 5) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 2; Decoded := TRUE;
            END_IF;
        2:
            IF ((Receipt = 3) AND NOT ReceiptReject) OR (Receipt = 4) THEN
                Booked := 3; Scrap := 0; Decoded := TRUE;
            ELSIF (Receipt = 5) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 1; Decoded := TRUE;
            END_IF;
        3:
            IF ((Receipt = 2) AND NOT ReceiptReject) OR (Receipt = 3) THEN
                Booked := 2; Scrap := 0; Decoded := TRUE;
            ELSIF (Receipt = 4) OR (Receipt = 5) THEN
                Booked := 4; Scrap := 1; Decoded := TRUE;
            ELSIF (Receipt = 6) THEN
                Booked := 6; Scrap := 2; Decoded := TRUE;
            END_IF;
        6:
            IF ((Receipt = 4) AND NOT ReceiptReject) OR (Receipt = 5) THEN
                Booked := 4; Scrap := 0; Decoded := TRUE;
            ELSIF (Receipt = 6) THEN
                Booked := 6; Scrap := 1; Decoded := TRUE;
            END_IF;
        7:
            IF ((Receipt = 5) AND NOT ReceiptReject) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 0; Decoded := TRUE;
            END_IF;
        8:
            IF ((Receipt = 1) AND ReceiptReject) OR (Receipt = 2) THEN
                Booked := 1; Scrap := 1; Decoded := TRUE;
            ELSIF (Receipt = 3) OR (Receipt = 4) THEN
                Booked := 3; Scrap := 2; Decoded := TRUE;
            ELSIF (Receipt = 5) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 3; Decoded := TRUE;
            END_IF;
        9:
            IF ((Receipt = 2) AND ReceiptReject) OR (Receipt = 3) THEN
                Booked := 2; Scrap := 2; Decoded := TRUE;
            ELSIF (Receipt = 4) OR (Receipt = 5) THEN
                Booked := 4; Scrap := 3; Decoded := TRUE;
            ELSIF (Receipt = 6) THEN
                Booked := 6; Scrap := 4; Decoded := TRUE;
            END_IF;
        10:
            IF ((Receipt = 4) AND ReceiptReject) OR (Receipt = 5) THEN
                Booked := 4; Scrap := 4; Decoded := TRUE;
            ELSIF (Receipt = 6) THEN
                Booked := 6; Scrap := 5; Decoded := TRUE;
            END_IF;
        11:
            IF ((Receipt = 3) AND ReceiptReject) OR (Receipt = 4) THEN
                Booked := 3; Scrap := 3; Decoded := TRUE;
            ELSIF (Receipt = 5) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 4; Decoded := TRUE;
            END_IF;
        14:
            IF ((Receipt = 5) AND ReceiptReject) OR (Receipt = 6) THEN
                Booked := 5; Scrap := 5; Decoded := TRUE;
            END_IF;
        15:
            IF ((Receipt = 6) AND NOT ReceiptReject) THEN
                Booked := 6; Scrap := 0; Decoded := TRUE;
            ELSIF ((Receipt = 6) AND ReceiptReject) THEN
                Booked := 6; Scrap := 6; Decoded := TRUE;
            END_IF;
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
        9: Marker := 8;
        16: Marker := 3;
        17: Marker := 0;
        18: Marker := 9;
        24: Marker := 2;
        25: Marker := 1;
        26: Marker := 8;
        27: Marker := 11;
        32: Marker := 6;
        33: Marker := 3;
        34: Marker := 0;
        35: Marker := 9;
        36: Marker := 10;
        40: Marker := 7;
        41: Marker := 2;
        42: Marker := 1;
        43: Marker := 8;
        44: Marker := 11;
        45: Marker := 14;
        48: Marker := 15;
        49: Marker := 6;
        50: Marker := 3;
        51: Marker := 0;
        52: Marker := 9;
        53: Marker := 10;
        54: Marker := 15;
    END_CASE;
END_IF;
END_FUNCTION_BLOCK
