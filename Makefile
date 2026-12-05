IMAGE ?= investflow

.PHONY: run ui test local docker-ui bench
# One command: build (runs the full test suite) and execute the evaluation inside Docker.
run:
	docker build -t $(IMAGE) . && docker run --rm $(IMAGE)

# Web UI in Docker -> http://localhost:8000
docker-ui:
	docker build -t $(IMAGE) . && docker run --rm -p 8000:8000 $(IMAGE) python src/server.py --host 0.0.0.0

# No Docker needed (Python >= 3.11, standard library only)
local:
	PYTHONPATH=src python3 src/cli.py --days 504 --seed 7 --clients 50
ui:
	PYTHONPATH=src python3 src/server.py --port 8000
test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v
bench:
	PYTHONPATH=src python3 src/evaluate.py --benchmarks --scenarios --scale
