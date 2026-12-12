# ShelfReady — developer commands

PY ?= python3
export PYTHONPATH := $(CURDIR)

.PHONY: help test demo serve mcp check diff agent record visuals video clean frames

help:
	@echo "make test      run the 48 unit tests"
	@echo "make demo      scripted end-to-end demonstration"
	@echo "make serve     web review desk on http://127.0.0.1:8000"
	@echo "make mcp       MCP server on stdio"
	@echo "make check     verify all markets for the cocoa oat bar"
	@echo "make diff      one recipe, three labels"
	@echo "make agent     plan, verify, repair, record"
	@echo "make record    issue and verify a compliance record"
	@echo "make visuals   regenerate cover, chart and slides.pdf"
	@echo "make video     regenerate demo/shelfready-demo.mp4"
	@echo "make clean     remove caches and video frames"

test:
	$(PY) -m unittest discover -s tests -v

demo:
	$(PY) -m shelfready demo

serve:
	$(PY) -m shelfready serve

mcp:
	$(PY) -m shelfready mcp

check:
	-$(PY) -m shelfready check cocoa-oat-bar
	-$(PY) -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm

diff:
	$(PY) -m shelfready diff cocoa-oat-bar

agent:
	$(PY) -m shelfready agent cocoa-oat-bar --keep-claims "High fibre;Source of protein" --remove-allergens milk --memo

record:
	$(PY) -m shelfready record cocoa-oat-bar --out /tmp/shelfready-record.json
	$(PY) -m shelfready verify-record /tmp/shelfready-record.json

visuals:
	$(PY) scripts/make_visuals.py

video:
	$(PY) scripts/make_video.py

frames:
	$(PY) scripts/make_video.py && ls demo/frames | wc -l

clean:
	rm -rf **/__pycache__ .pytest_cache demo/frames
