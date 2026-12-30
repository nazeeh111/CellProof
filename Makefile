PYTHON ?= python3
NODE ?= node
Z3 ?= z3
STUDY_DIR ?= out/study
REPLAY_DIR ?= out/retime
PULSE_DIR ?= out/pulses
INSPECTION_DIR ?= out/inspection
MOTION_DIR ?= out/motion
export Z3

.PHONY: all bootstrap tcp projects test verify replay find check studio offline parity lint
.PHONY: paper replay-paper inspection-paper models electrical bag recording motion motion-parity
.PHONY: study report repeat compare windows transfer edges minima retime retime-report
.PHONY: pulse-audit pulses optical lab lab-parity inspection-demo inspection
.PHONY: recovery-demo recovery recovery-parity
.PHONY: camera-minima camera-parity camera-bound camera-ledger
all: test verify replay

bootstrap: build/matiec/iec2c

build/matiec/iec2c: tools/bootstrap.py
	$(PYTHON) tools/bootstrap.py

tcp: build/loopback.so

build/loopback.so: tools/build_tcp.py native/ip/loopback.c native/ip/lwipopts.h native/ip/arch/cc.h native/ip/capture.h
	$(PYTHON) tools/build_tcp.py

projects: bootstrap
	$(PYTHON) -m checks.scheduled
	cmp evidence/scheduled.json out/iec/validation.json

replay: bootstrap tcp
	$(PYTHON) -m cellproof replay --wire

test: bootstrap tcp
	$(PYTHON) -m unittest discover -s tests -v

verify: bootstrap tcp
	$(PYTHON) -m checks.verify --wire
	$(PYTHON) -m checks.controls
	$(PYTHON) -m checks.release

find: bootstrap
	$(PYTHON) -m cellproof find

check: all parity lab restart-demo restart-proof ticket-demo robot-readback
	$(PYTHON) -m checks.job examples/compound.st evidence/compound --seed 759984838
	$(PYTHON) -m checks.job examples/edge.st evidence/edge --seed 1797442087

studio: bootstrap
	$(PYTHON) -m tools.build_studio
	$(PYTHON) -m tools.pack_studio
	$(NODE) tests/browser.mjs

offline:
	$(NODE) checks/offline.mjs

parity: bootstrap
	$(NODE) tests/browser.mjs
	$(NODE) tests/camera.mjs
	$(NODE) tests/motion.mjs
	$(PYTHON) -m checks.parity

paper: replay-paper inspection-paper restart-paper attribution-paper
	$(PYTHON) -m tools.paper_data
	$(PYTHON) -m tools.paper --render

inspection-paper:
	$(PYTHON) -m tools.inspection_data
	$(PYTHON) -m tools.paper --inspection --render

replay-paper:
	$(PYTHON) -m tools.replay_data
	$(PYTHON) -m tools.paper --replay --render

lab: bootstrap tcp
	$(NODE) tests/timing.mjs
	$(PYTHON) -m checks.lab examples/cellproof-restart-timing.json --wire --require milestone --out out/timing-lab.json
	cmp evidence/timing-lab.json out/timing-lab.json

lab-parity:
	$(PYTHON) -m checks.retime_web

retime-report:
	$(PYTHON) -m experiments.retime_report --source results/retime --out out/retime-report.json
	cmp results/retime/summary.json out/retime-report.json
	$(PYTHON) -m checks.estimate > out/retime-estimates.json
	cmp evidence/retime-estimates.json out/retime-estimates.json

retime: bootstrap
	$(PYTHON) -m experiments.retime --out "$(REPLAY_DIR)"
	$(PYTHON) -m checks.retime --source "$(REPLAY_DIR)" --out "$(REPLAY_DIR)"
	$(PYTHON) -m experiments.retime_report --source "$(REPLAY_DIR)" --out "$(REPLAY_DIR)/summary.json"
	$(PYTHON) -m checks.archive retime "$(REPLAY_DIR)"

pulses: bootstrap
	$(PYTHON) -m experiments.pulses --out "$(PULSE_DIR)"
	$(PYTHON) -m checks.archive pulses "$(PULSE_DIR)"

pulse-audit: bootstrap
	$(PYTHON) -m checks.pulse_cost --out "$(PULSE_DIR)"
	cmp evidence/pulse-cost.json "$(PULSE_DIR)/cost.json"

optical: bootstrap tcp
	$(PYTHON) -m cellproof find --project beam --case examples/coasting-eye.json --out out/optical
	$(PYTHON) -m checks.verify --incidents out/optical --project beam --wire --rounds 16 --seed 139531 --out out/optical/verification
	$(PYTHON) -m checks.dispatch
	cmp evidence/optical/dispatch.json out/dispatch.json
	diff -r evidence/optical/beam out/optical/beam
	cmp evidence/optical/verification/beam.json out/optical/verification/beam.json

inspection-demo: bootstrap
	$(PYTHON) -m cellproof.inspection_demo --out "$(INSPECTION_DIR)/demo"
	$(PYTHON) -m checks.inspection_demo --source results/inspection --out "$(INSPECTION_DIR)/demo/verification.json"
	diff -r results/inspection/demo "$(INSPECTION_DIR)/demo"
	$(PYTHON) -m checks.camera_record examples/cellproof-camera.json --require timed --out out/camera-record.json
	cmp evidence/camera-record.json out/camera-record.json

camera-minima: bootstrap
	$(PYTHON) -m experiments.inspection_minima
	$(PYTHON) -m checks.camera_minima --archive out/camera-minima.json.gz
	cmp evidence/camera-minima.json out/camera-minima.json

camera-ledger: bootstrap
	$(PYTHON) -m checks.camera_ledger
	cmp evidence/camera-ledger.json out/camera-ledger.json

camera-bound: bootstrap
	$(PYTHON) -m checks.camera_bound
	cmp evidence/camera-bounds.json out/camera-bounds.json

camera-parity:
	$(NODE) tests/camera.mjs --full

inspection: bootstrap
	$(PYTHON) -m experiments.inspection --out "$(INSPECTION_DIR)"
	$(PYTHON) -m checks.inspection --source "$(INSPECTION_DIR)" --out "$(INSPECTION_DIR)"
	$(PYTHON) -m cellproof.inspection_demo --out "$(INSPECTION_DIR)/demo"
	$(PYTHON) -m checks.inspection_demo --source "$(INSPECTION_DIR)" --out "$(INSPECTION_DIR)/demo/verification.json" --package out/inspection-projects.zip
	cmp output/inspection-projects.zip out/inspection-projects.zip
	$(PYTHON) -m checks.archive inspection "$(INSPECTION_DIR)"

motion: bootstrap
	$(PYTHON) -m checks.motion --out "$(MOTION_DIR)"
	$(PYTHON) -m checks.archive motion "$(MOTION_DIR)"
	$(PYTHON) -m checks.motion_samples
	cmp evidence/motion-sampling.json out/motion-sampling.json

motion-parity:
	$(NODE) tests/motion.mjs --full

models:
	$(PYTHON) -m models.design
	$(PYTHON) -m models.robot
	mkdir -p build
	$(CXX) -std=c++17 -Wall -Wextra -pedantic checks/trajectory.cpp -o build/trajectory
	build/trajectory models/robotics/assets/trajectory.csv

electrical: bootstrap
	$(PYTHON) -m checks.electrical

recording:
	$(PYTHON) -m checks.recording
	cmp evidence/ros2/reconciliation.json out/ros2/reconciliation.json

bag:
	$(PYTHON) -m models.bag

study: bootstrap
	$(PYTHON) -m experiments.study --out "$(STUDY_DIR)"
	$(PYTHON) -m checks.study --out "$(STUDY_DIR)"
	$(PYTHON) -m experiments.report --source "$(STUDY_DIR)" --out out/replication
	$(PYTHON) -m checks.replication "$(STUDY_DIR)"

report:
	$(PYTHON) -m experiments.report

repeat:
	mkdir -p out/repeat
	$(PYTHON) -m checks.replication results/repeat/raw > out/repeat/replication.json
	cmp results/repeat/replication.json out/repeat/replication.json
	$(PYTHON) -m experiments.report --source results/repeat/raw --out out/repeat > out/repeat/report.log
	cmp results/repeat/comparison.json out/repeat/comparison.json
	cmp results/repeat/summary.csv out/repeat/summary.csv
	cmp results/repeat/campaigns.csv out/repeat/campaigns.csv
	cat out/repeat/replication.json

compare:
	$(PYTHON) -m checks.replication "$(STUDY_DIR)"

windows: bootstrap
	$(PYTHON) -m experiments.phase_map

transfer: bootstrap
	$(PYTHON) -m checks.transfer
	cmp results/transfer.csv out/transfer/transfer.csv
	cmp results/transfer.json out/transfer/transfer.json

minima: bootstrap
	$(PYTHON) -m checks.witnesses audit
	cmp results/minima.json out/minima.json

recovery-demo: bootstrap tcp
	$(PYTHON) -m cellproof find --project restart --case examples/receipt-reset.json --out out/credit-reset
	$(PYTHON) -m checks.verify --incidents out/credit-reset --project restart --rounds 16 --seed 902717 --wire --out out/credit-reset/verification
	cmp out/credit-reset/restart/controller.patch evidence/incidents/restart/controller.patch
	diff -r evidence/credit-reset out/credit-reset

recovery: recovery-demo
	$(PYTHON) -m checks.recovery
	cmp results/recovery/jobs.csv out/recovery/jobs.csv
	cmp results/recovery/summary.json out/recovery/summary.json

recovery-parity:
	$(NODE) tests/recovery.mjs

edges: bootstrap
	$(PYTHON) -m checks.receipt_edges
	cmp results/receipt-edges.csv out/receipt-edges.csv

lint:
	ruff check cellproof checks controllers experiments models tests tools
	ruff format --check cellproof checks controllers experiments models tests tools

.PHONY: robot-readback
robot-readback: recording
	$(PYTHON) -m checks.live

.PHONY: restart-demo restart-projects restart-proof restart-process restart-parity restarts
restart-projects: bootstrap
	$(PYTHON) -m checks.restart_tasks
	cmp evidence/restarts/tasks.json out/iec/restart-validation.json

restart-demo: bootstrap
	$(PYTHON) -m checks.restart_record examples/restart-blackout.json --require tray --out out/restart-blackout.json
	cmp evidence/restarts/blackout.json out/restart-blackout.json
	$(PYTHON) -m checks.restart_archive demo
	$(NODE) tests/restarts.mjs

restart-proof: bootstrap
	$(PYTHON) -m checks.restart_theory
	cmp results/restarts/theory.json out/restart-theory.json
	$(PYTHON) -m checks.restore_matrix
	cmp evidence/restore-matrix.json out/restore-matrix.json

restart-process: bootstrap tcp
	$(PYTHON) -m checks.restart_archive process

restart-parity:
	$(NODE) tests/restarts.mjs --full

restarts: restart-demo restart-proof restart-projects restart-process
	$(PYTHON) -m checks.restart_archive experiments

.PHONY: ticket-demo ticket-checks ticket-exports mapping order-demo order-checks order-exports
mapping: bootstrap
	$(NODE) tests/inference.mjs
	$(PYTHON) -m checks.mapping --compare

order-demo:
	$(PYTHON) -m checks.return_results
	$(NODE) tests/orders.mjs
	$(PYTHON) -m checks.order_results

order-exports:
	$(PYTHON) -m tools.order_examples

order-checks: bootstrap tcp order-demo order-exports
	$(PYTHON) -m checks.order_results --rerun

# Full return grids execute every millisecond pair natively. The fast
# archive reader above runs with the ordinary checks.
.PHONY: return-demo return-checks
return-demo:
	$(PYTHON) -m checks.return_results
	$(NODE) tests/return.mjs

return-checks: bootstrap tcp
	$(PYTHON) -m checks.return_results --rerun
	$(PYTHON) -m experiments.return_window --compare
	$(NODE) tests/return.mjs --exports

ticket-demo: bootstrap tcp mapping order-demo
	$(NODE) tests/imported.mjs
	$(NODE) tests/ticket_controls.mjs
	$(PYTHON) -m checks.imported --compare
	$(NODE) output/regressions/SortLane-link.mjs --baseline
	$(NODE) output/regressions/SortLane-link.mjs examples/independent/SortLaneFixed.st

ticket-checks: bootstrap tcp
	$(PYTHON) -m checks.imported --compare --challenge
	$(PYTHON) -m checks.dropin output/regressions/SortLane-link.html --original examples/independent/SortLane.st --fix examples/independent/SortLaneFixed.st --wire --out out/sortlane-independent.json

ticket-exports:
	$(NODE) tools/ticket_examples.mjs
	diff -r evidence/imported/ParcelStation out/ticket-examples/ParcelStation
	diff -r evidence/imported/SortLane out/ticket-examples/SortLane
	diff -r evidence/imported/Weiche out/ticket-examples/Weiche
	diff -r output/regressions out/ticket-examples/regressions


.PHONY: restart-paper
restart-paper:
	$(PYTHON) -m tools.restart_data
	$(PYTHON) -m tools.paper --restart --render


.PHONY: state-challenge attribution-paper
state-challenge: bootstrap
	$(PYTHON) -m checks.state_challenge --compare

attribution-paper:
	$(PYTHON) -m tools.attribution_data
	$(PYTHON) -m tools.paper --attribution --render
