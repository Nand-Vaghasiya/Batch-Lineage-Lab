PYTHON ?= python3
.PHONY: bootstrap db build up seed migrate reset-demo test check audit e2e bench down
bootstrap db build up seed migrate reset-demo test check audit e2e bench down:
	$(PYTHON) lab.py $@
