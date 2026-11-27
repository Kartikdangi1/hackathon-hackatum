# Reproducing the literature scan

The scan uses [Eidothea](https://github.com/Kartikdangi1/Eidothea), branch `claude/jolly-galileo-gney38`
(adds the `scan-arxiv-vip` probes, the `vip` taxonomy and `probe-landscape`). Results are stored here,
not in Eidothea (its `data/` folder is git-ignored).

```bash
pip install -e ".[dev]"
```

```bash
eidothea scan-arxiv-vip --out data/vip/probes --top 60
```

```bash
cat data/vip/probes/*.jsonl | gzip > data/vip/records.jsonl.gz   # dedupe by id first
eidothea analyze-robotics-sweep data/vip/records.jsonl.gz --taxonomy vip --primary cs.CL --since 2023-01-01 --out data/vip/sweep
```

```bash
eidothea fetch-citations data/vip/sweep/catalog.tsv.gz --primary '' --out data/vip/cites
```

```bash
eidothea probe-landscape data/vip/probes --citations data/vip/cites/citations.tsv --top 6 --out data/vip/LANDSCAPE.md
```

The arXiv run takes about an hour (polite pacing, 3.5 s between requests). Not yet done: citation
edges (`fetch-references`) and the graph build; journals outside arXiv.
