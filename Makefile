PYTHON ?= python3
NODE ?= node
Z3 ?= z3
STUDY_DIR ?= out/study
export Z3

.PHONY: all bootstrap tcp projects test verify replay find check studio offline parity paper models electrical bag recording study report repeat compare windows transfer edges minima lint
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

check: all parity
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
	$(PYTHON) -m checks.parity

paper:
	$(PYTHON) -m tools.paper_data
	$(PYTHON) -m tools.paper --render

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

edges: bootstrap
	$(PYTHON) -m checks.receipt_edges
	cmp results/receipt-edges.csv out/receipt-edges.csv

lint:
	ruff check cellproof checks controllers experiments models tests tools
	ruff format --check cellproof checks controllers experiments models tests tools
