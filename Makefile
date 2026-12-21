# Daily commands. Run `make setup` once.
PYTHON := venv/bin/python
TESTS := results public feeds access panel translations

.PHONY: setup run demo test lint e2e check translations
setup:
	python3 -m venv venv
	$(PYTHON) -m pip install -q -r requirements-dev.txt
	$(PYTHON) manage.py migrate
run:
	$(PYTHON) manage.py runserver 127.0.0.1:8012
demo:
	$(PYTHON) manage.py seed_avg
# One process per module: `make -j6 test` runs them side by side.
test: $(TESTS:%=test-%)
test-%:
	$(PYTHON) manage.py test club.tests.test_$*
lint:
	venv/bin/ruff check .
	$(PYTHON) manage.py makemigrations --check --dry-run
e2e:
	$(PYTHON) e2e/run.py
translations:
	$(PYTHON) manage.py compile_locales
check: lint test e2e
