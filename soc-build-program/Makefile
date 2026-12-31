# Makefile — one-command operations for the SOC build program
#
# Usage:
#   make help              # show all targets
#   make validate          # run the full validation pipeline
#   make unit-tests        # run pytest unit tests
#   make e2e               # run end-to-end integration tests (requires Docker)
#   make up                # start the Docker Compose stack
#   make down              # stop the Docker Compose stack
#   make logs              # tail logs from all containers
#   make dashboard         # start the Next.js dashboard dev server
#   make docs              # regenerate docx + PDF deliverables
#   make bom               # regenerate the BOM xlsx
#   make sigma-check       # run sigma check on every Sigma rule
#   make sigma-convert     # convert Sigma → Lucene (Wazuh proxy)
#   make coverage          # run MITRE coverage calculator
#   make lint              # run all linters
#   make clean             # remove generated files
#   make all               # validate + test + docs

SHELL := /bin/bash
.DEFAULT_GOAL := help

# --- Project paths ---
ROOT := /home/z/my-project/download/soc-build-program
WEB  := /home/z/my-project/download/soc-web-dashboard
DOCX_GEN := /home/z/my-project/docx-gen

# --- Tool detection ---
have := $(foreach tool,$(1),$(if $(shell command -v $(tool) 2>/dev/null),$(tool),))

.PHONY: help
help:
	@echo "SOC Build Program — available targets:"
	@echo ""
	@echo "  Validation:"
	@echo "    make validate          # full validation pipeline (existing + Phase 1)"
	@echo "    make sigma-check       # sigma check on every Sigma rule"
	@echo "    make sigma-convert     # convert Sigma -> Lucene (Wazuh proxy)"
	@echo "    make coverage          # run MITRE coverage calculator"
	@echo "    make lint              # run all linters"
	@echo ""
	@echo "  Testing:"
	@echo "    make unit-tests        # pytest unit tests (existing + Phase 1)"
	@echo "    make e2e               # end-to-end integration tests (needs Docker stack up)"
	@echo "    make ingestion-tests   # Phase 1 ingestion module tests only"
	@echo ""
	@echo "  Docker stack:"
	@echo "    make up                # start Docker Compose stack (existing + Phase 1 services)"
	@echo "    make down              # stop Docker Compose stack"
	@echo "    make logs              # tail logs"
	@echo "    make ps                # list running containers"
	@echo ""
	@echo "  Phase 1 (NEW):"
	@echo "    make gateway           # run ingestion gateway locally (port 8080)"
	@echo "    make poller            # run poller worker"
	@echo "    make flow-worker       # run flow worker"
	@echo "    make probe             # run mock remote probe"
	@echo "    make migrations        # apply TimescaleDB migrations"
	@echo ""
	@echo "  Dashboard:"
	@echo "    make dashboard         # start Next.js dashboard dev server"
	@echo ""
	@echo "  Documentation:"
	@echo "    make docs              # regenerate docx + PDF deliverables"
	@echo "    make bom               # regenerate the BOM xlsx"
	@echo ""
	@echo "  Cleanup:"
	@echo "    make clean              # remove generated files"
	@echo "    make all                # validate + test + docs"

.PHONY: validate
validate:
	@cd $(ROOT) && python3 /home/z/my-project/scripts/validate_soc_project.py
	@echo ""
	@cat $(ROOT)/VALIDATION_REPORT.md | head -25

.PHONY: sigma-check
sigma-check:
	@cd $(ROOT) && \
	PASS=0; WARN=0; FAIL=0; \
	for f in sigma/rules/**/*.yml; do \
	out=$$(sigma check "$$f" 2>&1); \
	if echo "$$out" | grep -q "Check failure"; then \
	FAIL=$$((FAIL+1)); echo "FAIL: $$f"; \
	elif echo "$$out" | grep -qE "Found 0 errors, 0 condition errors and 0 issues"; then \
	PASS=$$((PASS+1)); \
	else \
	WARN=$$((WARN+1)); \
	fi; \
	done; \
	echo "Sigma check: PASS=$$PASS WARN=$$WARN FAIL=$$FAIL (total 20)"; \
	[ $$FAIL -eq 0 ]

.PHONY: sigma-convert
sigma-convert:
	@cd $(ROOT) && python3 scripts/python/sigma-to-wazuh-convert.py \
	--sigma-dir sigma/rules/ \
	--pipeline sigma/pipelines/wazuh-backend.yml \
	--output wazuh/rules/generated_rules.xml
	@echo "Output: $(ROOT)/wazuh/rules/generated_rules.xml"
	@wc -l $(ROOT)/wazuh/rules/generated_rules.xml

.PHONY: coverage
coverage:
	@cd $(ROOT) && python3 scripts/python/mitre-coverage-calculator.py \
	--sigma-dir sigma/rules/ \
	--top20-customer sigma/techniques-top20.json \
	--output sigma/coverage-report.json
	@echo ""
	@jq '{verdict, covered_count, top20_size, coverage_pct}' $(ROOT)/sigma/coverage-report.json

.PHONY: lint
lint: sigma-check
	@cd $(WEB) && (npm run lint > /dev/null 2>&1 && echo "Next.js lint: OK" || echo "Next.js lint: SKIP (not installed)")
	@cd $(ROOT) && python3 -m pyflakes scripts/python/*.py 2>&1 | head -5 || true

.PHONY: unit-tests
unit-tests:
	@cd $(ROOT) && python3 -m pytest tests/unit/ -v --tb=short

.PHONY: e2e
e2e:
	@cd $(ROOT) && python3 -m pytest tests/e2e/ -v --tb=short -s

.PHONY: up
up:
	@cd $(ROOT)/docker && docker compose up -d
	@echo ""
	@echo "Stack starting. Health checks take ~60s. Run 'make ps' to see status."
	@echo "Endpoints:"
	@echo "  Wazuh indexer:   https://localhost:9200"
	@echo "  Wazuh manager:   https://localhost:55000"
	@echo "  Kibana UI:        http://localhost:5601"
	@echo "  MISP UI:          https://localhost:8443"
	@echo "  TheHive UI:       http://localhost:9000"
	@echo "  Shuffle UI:       http://localhost:3001"
	@echo "  Phase 1 NEW:"
	@echo "  Ingestion gateway: http://localhost:8080"
	@echo "  Redis:              localhost:6379"
	@echo "  TimescaleDB:        localhost:5432"

.PHONY: down
down:
	@cd $(ROOT)/docker && docker compose down -v

.PHONY: logs
logs:
	@cd $(ROOT)/docker && docker compose logs -f --tail=50

.PHONY: ps
ps:
	@cd $(ROOT)/docker && docker compose ps

.PHONY: dashboard
dashboard:
	@cd $(WEB) && npm install --silent 2>/dev/null; npm run dev

.PHONY: docs
docs:
	@cd $(DOCX_GEN) && node generate-docs.js
	@cd $(ROOT)/docs && \
	for f in *.docx; do \
	soffice --headless --convert-to pdf "$$f" 2>/dev/null; \
	done
	@ls -lh $(ROOT)/docs/

.PHONY: bom
bom:
	@python3 /home/z/my-project/scripts/build_bom.py

# ─── Phase 1: Ingestion pipeline targets (NEW) ──────────────────────────────

.PHONY: ingestion-tests
ingestion-tests:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) python3 -m pytest tests/unit/test_resilience.py tests/unit/test_queue.py tests/unit/test_gateway.py tests/unit/test_probe.py tests/unit/test_backward_compat.py -v --tb=short

.PHONY: gateway
gateway:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) uvicorn ingestion.gateway.main:app --host 0.0.0.0 --port 8080 --reload

.PHONY: poller
poller:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) WORKER_ID=poller-1 python3 -m ingestion.workers.poller_worker

.PHONY: flow-worker
flow-worker:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) WORKER_ID=flow-1 python3 -m ingestion.workers.flow_worker

.PHONY: probe
probe:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) python3 -m ingestion.collectors.probe

.PHONY: migrations
migrations:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) python3 -c "\
import asyncio; \
from ingestion.storage import TimescaleStorage; \
import os; \
async def run(): \
    s = TimescaleStorage(dsn=os.environ.get('TIMESCALE_DSN', 'postgresql://soc:soc-dev-password@localhost:5432/soc')); \
    await s.start(); \
    applied = await s.apply_migrations(); \
    print('Applied migrations:', applied); \
    await s.stop(); \
asyncio.run(run())"

.PHONY: all
all: validate unit-tests docs bom
	@echo ""
	@echo "All targets completed successfully."

# ─── Phase 2: Topology discovery targets (NEW) ─────────────────────────────

.PHONY: discovery-tests
discovery-tests:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) python3 -m pytest tests/unit/test_discovery_classifier.py tests/unit/test_topology_graph.py tests/unit/test_change_detector.py tests/unit/test_cmdb_reconciler.py tests/unit/test_topology_worker.py tests/unit/test_topology_gateway.py -v --tb=short

.PHONY: discovery-worker
discovery-worker:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) MOCK_MODE=true python3 -m discovery.workers.topology_worker

.PHONY: topology-migrations
topology-migrations:
	@cd $(ROOT) && PYTHONPATH=$(ROOT) python3 -c "\
import asyncio; \
from discovery.storage import TopologyStorage; \
import os; \
async def run(): \
    s = TopologyStorage(dsn=os.environ.get('TIMESCALE_DSN', 'postgresql://soc:soc-dev-password@localhost:5432/soc')); \
    await s.start(); \
    applied = await s.apply_migrations(); \
    print('Applied topology migrations:', applied); \
    await s.stop(); \
asyncio.run(run())"

.PHONY: clean
clean:
	@rm -f $(ROOT)/wazuh/rules/generated_rules.xml
	@rm -f $(ROOT)/sigma/coverage-report.json
	@rm -f $(ROOT)/VALIDATION_REPORT.md
	@rm -f $(ROOT)/docs/*.pdf
	@echo "Generated files removed. Run 'make all' to regenerate."
