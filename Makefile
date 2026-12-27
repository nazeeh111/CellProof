PYTHON ?= python3
.PHONY: all bootstrap tcp test verify replay find
all: test verify replay

bootstrap: build/matiec/iec2c

build/matiec/iec2c: tools/bootstrap.py
	$(PYTHON) tools/bootstrap.py

tcp: build/loopback.so

build/loopback.so: tools/build_tcp.py native/ip/loopback.c native/ip/lwipopts.h native/ip/arch/cc.h native/ip/capture.h
	$(PYTHON) tools/build_tcp.py

replay: bootstrap tcp
	$(PYTHON) -m cellproof replay --wire

test: bootstrap tcp
	$(PYTHON) -m unittest discover -s tests -v

verify: bootstrap tcp
	$(PYTHON) -m checks.verify --wire

find: bootstrap
	$(PYTHON) -m cellproof find
