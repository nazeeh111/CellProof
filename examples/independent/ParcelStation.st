(* One cycle of a serial packing station. IDs begin at one.
   The outfeed presents a persistent release number and a quality bit. *)
FUNCTION_BLOCK ParcelStation
VAR_INPUT
    ReleaseNo, CarrierNo : INT;
    NestFull, PhotoCell, InMotion, ResultReady, IsBad : BOOL;
    RunEnable, LinkHealthy, AxisReady, Carrying : BOOL;
    DriveReady, Blockage, ReleasedToReject : BOOL;
END_VAR
VAR_OUTPUT
    LastPosted, Accepted, Rejected : INT;
    Status : INT;
    RejectLane, BeltRun, GripRequest, AxisEnable : BOOL;
    RequestNo : INT;
END_VAR
VAR
    AccountedThrough, PreviousSample : INT;
    Resuming, CanTransfer : BOOL;
END_VAR

BeltRun := FALSE;
AxisEnable := FALSE;
GripRequest := FALSE;
RejectLane := FALSE;
RequestNo := 0;
Status := 0;

IF RunEnable AND LinkHealthy THEN
    (* Resume a pending transaction from the cached process image. *)
    IF ReleaseNo > AccountedThrough THEN
        IF Resuming THEN
            LastPosted := PreviousSample;
        ELSE
            LastPosted := ReleaseNo;
        END_IF;
        IF ReleasedToReject THEN
            Rejected := Rejected + 1;
        ELSE
            Accepted := Accepted + 1;
        END_IF;
        AccountedThrough := ReleaseNo;
    END_IF;
    PreviousSample := ReleaseNo;
    Resuming := FALSE;

    AxisEnable := AxisReady;
    CanTransfer := PhotoCell AND NestFull AND ResultReady
                   AND NOT InMotion AND AxisReady;
    IF Carrying THEN
        Status := 4;
    ELSIF CarrierNo = 0 THEN
        Status := 5;
    ELSIF CanTransfer THEN
        Status := 3;
    ELSIF NestFull THEN
        Status := 2;
    ELSE
        Status := 1;
    END_IF;

    CASE Status OF
        1: BeltRun := DriveReady AND NOT Blockage;
        3: RequestNo := CarrierNo;
           RejectLane := IsBad;
           GripRequest := TRUE;
    END_CASE;
ELSE
    Resuming := TRUE;
END_IF;
END_FUNCTION_BLOCK
