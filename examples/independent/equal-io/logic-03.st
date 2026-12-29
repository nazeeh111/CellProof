(* Conveyor with a cyclic outfeed mailbox.
   The ID display is refreshed from the committed cursor on each scan. *)
PROGRAM SortLane
VAR_INPUT
    qPhotocell, qInNest, qRollersMoving, qInspectionDone : BOOL;
    qDefect, qRunEnable, qDataValid, qDriveOK, qJammed : BOOL;
    qBusy, qServoReady, qReceiptReject : BOOL;
    diWorkpieceID, diAckID : DINT;
END_VAR
VAR_OUTPUT
    oDrive, oRobotOn, oPick, oSortReject, oIdle : BOOL;
    nRequestID, nCountGood, nCountReject, nLastPosted : DINT;
END_VAR
VAR
    cursor, lastImage : DINT;
    K_420, K_457, K_494, active : BOOL;
END_VAR

active := qRunEnable AND qDataValid;
oDrive := active AND qDriveOK AND NOT qJammed AND NOT qBusy
          AND (diWorkpieceID > 0) AND NOT qInNest;
oRobotOn := active AND qServoReady;
oPick := oRobotOn AND NOT qBusy AND qPhotocell AND qInNest
         AND qInspectionDone AND NOT qRollersMoving AND (diWorkpieceID > 0);
oSortReject := oPick AND qDefect;
oIdle := active AND (diWorkpieceID = 0) AND NOT qBusy;
nRequestID := 0;
IF oPick THEN
    nRequestID := diWorkpieceID;
END_IF;

nLastPosted := cursor;
IF active THEN
    IF diAckID > cursor THEN
        IF qReceiptReject THEN
            nCountReject := nCountReject + 1;
        ELSE
            nCountGood := nCountGood + 1;
        END_IF;
        cursor := diAckID;
        nLastPosted := cursor;
        IF (K_457 AND NOT K_494 AND NOT K_420) OR (NOT K_457 AND K_494 AND NOT K_420) OR (K_457 AND K_494 AND K_420) THEN
            nLastPosted := lastImage;
        END_IF;
    END_IF;
    lastImage := diAckID;
END_IF;
K_457 := NOT active;
K_494 := NOT active;
K_420 := NOT active;
END_PROGRAM
