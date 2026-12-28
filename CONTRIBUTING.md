# Contributing a reproducible failure

Start with a simulated work order and a trusted local SortCell function block. Remove private station identifiers, credentials, customer traces, vendor-licensed files and machine endpoints before sharing anything. Keep examples self-contained and free of field connections.

1. Record the model parameters, the work order, the requirement and the smallest failing disturbance you can establish.
2. Separate a controller edit from any model or specification change. Include a competing explanation and an observation that discriminates between them.
3. Check the recorded input tape as well as a closed-loop rerun. When the edit changes the trajectory, explain why replaying frozen inputs cannot by itself establish recovery.
4. Run the native tests and reserve cases before accepting the change. Include a negative control that a weak checker would accept.
5. Keep published observations versioned. New timing studies should use a fresh directory and record the profile set, solver version and cost model. Changes to the frozen experiment code require fresh evidence or an explicitly separate version.

Never test against live operational networks or connect an output path to hardware as part of a contribution.
