# What happens between two scans?

The robot model specifies a 3 m/s velocity limit on each axis. A controller can complete the work order and satisfy the count and sequencing requirements while the requested kinematic path exceeds a modeled velocity limit. The studio checks both properties separately.

![Continuous slide return velocity and estimates from sampled positions for a missed peak and a rounding artifact](return-speed.svg)

## Reproduce two discrepancies

Open **Timing lab**. Hatching identifies service settings where at least one requested ticket would exceed an axis speed using the modeled path. Select a hatched square. The readout shows the peak return speed and offers a second run at the shortest service setting that respects the speed limits in this model. Only the nominal robot service time changes. The button reruns the controller comparison, which can change the outcome. No controller or machine configuration is written.

The two panels show the first piece. The blue curve is the modeled slide speed. Orange steps are the average speeds inferred from each consecutive pair of recorded positions. The dashed line is the velocity limit in the [URDF](../models/robotics/assets/sorter.urdf).

- On a one-piece job with 25 ms scans and 240 ms service, the robot grips at 328 ms. The largest recorded change is from 108 mm at 525 ms to 40.625 mm at 550 ms. Dividing by 25 ms gives 2.695 m/s. The continuous return reaches **3.75 m/s**. At 300 ms service it reaches 3 m/s. Both jobs pass the original functional requirements.
- With 4 ms scans and 300 ms service the curve peaks at 3 m/s. The displayed progress is truncated to thousandths before evaluating the path. The largest recorded change implies **3.125 m/s** when rounded to three decimal places. Reconstructing exact progress from the grip time and elapsed active ticks gives 2.978 m/s over the fastest sampled interval.

The [reconstruction](../checks/motion_samples.py) uses integer times and rational arithmetic. It recomputes the unrounded position and the position derived from the truncated progress for each relevant scan. All 27 apparent crossings in the second category disappear when using exact progress. These are effects of the chosen simulation and display representation. No axis was measured on hardware.

## Compute the continuous peak

A stroke traverses distance $d$ in fraction $f$ of an active transfer of duration $D$. During the stroke the position follows the cubic $d(3u^2-2u^3)$, where $u$ goes from zero to one. The magnitude of its velocity reaches its maximum at the midpoint.

$$
v_{\mathrm{peak}} = \frac{3 |d|}{2 f D}.
$$

Using millimetres and milliseconds gives the same numerical value as metres per second. The slide returns 108 mm during the final 18% of the transfer, so the peak speed is $900/D$. The fastest vertical stroke needs $450/D$. With both limits at 3 m/s the slide determines the minimum active service duration of **300 ms**.

The alternate plant adds 46, 69 and 23 ms to the first three tickets, repeating by ticket ID. A three-piece order in that plant therefore requires a base setting of at least 277 ms for this path. The display uses the requested order even when a failed controller never starts a transfer. A pause can hold the service clock. The model has no acceleration or jerk limit at pause boundaries. No claim is made about motor response, payload, mechanical stress or physical safeguards.

## Audit the setting range

Cross 22 scan periods from 4 through 25 ms with 9 belt speeds from 600 through 1,400 mm/s in steps of 100, 13 service settings from 240 through 600 ms in steps of 30 and both plant laws. This diagnostic uses the repaired retained-receipt program, a good–reject–good order and no disturbances. All 5,148 jobs complete under the original contract. Their requested motion is examined separately.

| Plant | Jobs | Continuous peak above limit | Sample estimate above limit | Missed by sampling | Flagged only by sampling |
|---|---:|---:|---:|---:|---:|
| Nominal | 2,574 | 396 | 351 | 72 | 27 |
| Alternate | 2,574 | 396 | 225 | 171 | 0 |

These are grid counts. They do not estimate the probability of an event in production. The [plot generator](../tools/motion_figure.py), [raw grid](../results/motion/grid.csv.gz), [summary](../results/motion/summary.json) and [boundary checks](../evidence/motion-sampling.json) are included. The WebAssembly comparison checks scan and event hashes against the native run, and independently evaluates the displayed motion. The [recorded ROS 2 example](../models/robotics/README.md) uses a 360 ms service setting, with a 2.5 m/s continuous return peak.

~~~sh
make motion
make motion-parity
python3 -m checks.motion --case examples/fast-return.json
python3 -m checks.motion --case examples/cellproof-restart-timing.json
~~~

The last command uses the target line of an exported Timing lab comparison. The speed report is a design diagnostic. Use the separate functional checker for the controller verdict.
