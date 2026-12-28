(* Scan-edge controller for the simulated sorter.
   The line settles for two consecutive stopped samples before gripping.
   The last-receipt input is a level from the robot, independent of run permit. *)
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
    Enabled, AtRest, LastRest, NewReceipt : BOOL;
    PreviousInput : DINT;
    OpinionID, ElapsedScans : DINT;
    OpinionReject, Eligible, Confirmed : BOOL;
END_VAR

(* Wait 10 elapsed task periods. Repeated scans can share one image. *)
Eligible := Permit AND FrameOK AND ImageOK AND Seated AND Beam
            AND NOT Busy AND (PartID > 0);
ElapsedScans := MIN(1000, ElapsedScans + 1);
IF Eligible AND ((OpinionID <> PartID) OR (OpinionReject <> ImageReject)) THEN
    OpinionID := PartID;
    OpinionReject := ImageReject;
    ElapsedScans := 0;
END_IF;
Confirmed := Eligible AND (ElapsedScans >= 10);

Enabled := FrameOK AND Permit;
AtRest := Enabled AND Seated AND Beam AND NOT Moving AND NOT Busy;
NewReceipt := Receipt <> PreviousInput;
IF Permit AND FrameOK THEN
    PreviousInput := Receipt;
END_IF;

IF Enabled AND NewReceipt THEN
    Booked := Receipt;
    IF ReceiptReject THEN
        Scrap := Scrap + 1;
    ELSE
        Good := Good + 1;
    END_IF;
END_IF;

Servo := Enabled AND ArmOK;
Phase := 0;
IF Enabled THEN
    IF Busy THEN
        Phase := 4;
    ELSIF PartID = 0 THEN
        Phase := 5;
    ELSIF NOT Seated THEN
        Phase := 1;
    ELSIF AtRest AND LastRest AND ImageOK AND Confirmed AND Servo THEN
        Phase := 3;
    ELSE
        Phase := 2;
    END_IF;
END_IF;
LastRest := AtRest;

Conveyor := FALSE;
Pick := FALSE;
Divert := FALSE;
Ticket := 0;
CASE Phase OF
    1: Conveyor := DriveOK AND NOT Jammed;
    3: Pick := TRUE;
       Divert := ImageReject;
       Ticket := PartID;
END_CASE;
END_FUNCTION_BLOCK
