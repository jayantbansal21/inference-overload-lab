.PHONY: style check_code_quality test smoke

check_dirs := lab tests repro

style:
	.venv/bin/black $(check_dirs)
	.venv/bin/isort $(check_dirs)

check_code_quality:
	.venv/bin/black --check $(check_dirs)
	.venv/bin/isort --check-only $(check_dirs)
	.venv/bin/flake8 $(check_dirs) --count --max-line-length=88 --extend-ignore=E203,E501,W503 --statistics

test:
	.venv/bin/pytest

smoke:
	.venv/bin/pytest -m smoke
