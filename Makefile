PYTHON ?= pipeline/.venv/bin/python
NAADI_DATA_DIR ?= $(HOME)/NAADI-data
PMTILES ?= pmtiles

.PHONY: data download build validate

data: download build validate

download:
	$(PYTHON) -m naadi_pipeline.download_india --data-dir $(NAADI_DATA_DIR) --only boundaries
	$(PYTHON) -m naadi_pipeline.download_india --data-dir $(NAADI_DATA_DIR) --only osm --only population --only ucdb --only dem
	$(PYTHON) -m naadi_pipeline.download_india --data-dir $(NAADI_DATA_DIR) --only basemap --pmtiles $(PMTILES)

build:
	$(PYTHON) -m naadi_pipeline.build_india_layers --data-dir $(NAADI_DATA_DIR)
	$(PYTHON) -m naadi_pipeline.build_national_graph --data-dir $(NAADI_DATA_DIR)
	$(PYTHON) -m naadi_pipeline.build_urban_centres --data-dir $(NAADI_DATA_DIR)
	$(PYTHON) -m naadi_pipeline.build_india_tiles --data-dir $(NAADI_DATA_DIR)

validate:
	$(PYTHON) -m naadi_pipeline.validate_india --data-dir $(NAADI_DATA_DIR)
