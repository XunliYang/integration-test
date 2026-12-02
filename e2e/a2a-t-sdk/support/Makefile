# Helper targets of the a2a-t-sdk harness. The test runner drives the same Python entry points (support/a2at/stack.py),
# so these targets are for running and cleaning up by hand; they need make, Python 3 and Docker on this host.

PROJECT ?= a2at-sdk
COMPOSE := docker compose -p $(PROJECT) -f support/compose/docker-compose.yml
# The runner resolves EVIDENCE_DIR against e2e/; from support/ that is two levels up.
export EVIDENCE_DIR ?= ../../evidence
export A2AT_STACK_MODE ?= compose

.PHONY: help images up down ps logs case-list case-clean

help:
	@echo "images        build the images (the pinned SDK revisions are fetched from GitHub and PyPI)"
	@echo "up            start mock-llm and the Python reference agent (A2AT_SCENARIO=<name> selects the scenario)"
	@echo "ps            list the services of the project"
	@echo "logs S=<svc>  follow the log of one service"
	@echo "down          stop and remove the whole project"
	@echo "case-list     list the case directories under EVIDENCE_DIR/a2a-t-sdk"
	@echo "case-clean    stop the services of one case and delete its directory: make case-clean CASE=<case>-<stack>"

images:
	$(COMPOSE) build

up:
	$(COMPOSE) up -d --wait mock-llm a2at-agent-python

ps:
	$(COMPOSE) ps -a

logs:
	$(COMPOSE) logs --no-log-prefix --tail=200 -f $(S)

down:
	$(COMPOSE) down --remove-orphans

case-list:
	python -m a2at.case_clean --list

case-clean:
	python -m a2at.case_clean $(CASE)
