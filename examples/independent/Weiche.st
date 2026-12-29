(* Vereinzelung mit Quittierspeicher. Fehlerkontakte sind aktiv hoch.
   Der Auswerter liest die Meldenummer aus der Instanz. *)
FUNCTION_BLOCK Weiche
VAR_INPUT
    Sperre, KeineDaten, BandFehler, AchsFehler : BOOL;
    Licht, Anschlag, Fahrt, Geprueft, Schlecht, Stau : BOOL;
    GreiferBelegt, Unten, Wartung : BOOL;
    Marke, Quittung : UINT;
END_VAR
VAR_OUTPUT
    Vorschub, Freigabe, Greifen, Ausschuss, Leer : BOOL;
    Auftrag, Normalmenge, Restmenge : UINT;
END_VAR
VAR
    FreierTakt, Ersatz : BOOL;
    Vorher, Meldung, Laufend : UINT;
    Unterbrechung : TON;
    Startflanke : R_TRIG;
END_VAR

FreierTakt := NOT (Sperre OR KeineDaten OR Wartung);
Startflanke(CLK := FreierTakt);
Ersatz := Startflanke.Q AND Unterbrechung.Q;
Unterbrechung(IN := NOT FreierTakt, PT := T#9ms);

Vorschub := FALSE;
Freigabe := FALSE;
Greifen := FALSE;
Ausschuss := FALSE;
Leer := FALSE;
Auftrag := 0;
Meldung := Laufend;
IF NOT FreierTakt THEN
    RETURN;
END_IF;

Freigabe := NOT AchsFehler;
IF NOT GreiferBelegt THEN
    IF Marke = 0 THEN
        Leer := TRUE;
    ELSIF NOT Anschlag THEN
        Vorschub := NOT (BandFehler OR Stau);
    ELSIF Licht AND NOT Fahrt AND Geprueft AND Freigabe THEN
        Auftrag := Marke;
        Greifen := TRUE;
        Ausschuss := Schlecht;
    END_IF;
END_IF;

IF Laufend < Quittung THEN
    IF Unten THEN
        Restmenge := Restmenge + 1;
    ELSE
        Normalmenge := Normalmenge + 1;
    END_IF;
    Laufend := Quittung;
    Meldung := SEL(Ersatz AND (Quittung > 2), Quittung, Vorher);
END_IF;
Vorher := Quittung;
END_FUNCTION_BLOCK
