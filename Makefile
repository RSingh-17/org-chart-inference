.PHONY: generate sample validate test eval-titles
PY ?= python3
export PYTHONPATH := src

generate:   ## full dataset (520 companies, ~145k people) -> data/full (git-ignored)
	$(PY) -m orgchart.generator.build --n-companies 520 --seed 42 --out data/full

sample:     ## small committed sample -> data/sample
	$(PY) -m orgchart.generator.build --n-companies 12 --seed 7 --out data/sample

validate:
	$(PY) scripts/validate_dataset.py data/full

test:
	$(PY) -m unittest discover -s tests -v

eval-titles: ## grade the title parser against the hidden truth
	$(PY) scripts/eval_title_parser.py data/full --errors 10
