SUBDIRS =

.PHONY: pytest

pytest:
	@if command -v pytest >/dev/null 2>&1; then \
		pytest -v $(PYTEST_ARGS); \
	elif command -v python3 >/dev/null 2>&1; then \
		python3 -m pytest -v $(PYTEST_ARGS); \
	else \
		echo "ERROR: pytest not found"; exit 1; \
	fi
