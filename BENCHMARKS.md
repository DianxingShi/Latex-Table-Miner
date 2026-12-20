# Testing Table Miner

## Test suite

From an activated environment with `requirements.txt` installed, run the offline tests.

```powershell
python -m pip install pytest
python -m pytest -q
```

For the full suite, install Playwright and use a machine with Chrome and Tectonic. The UI test drives the HTML and Python adapter against a fixture. The TeX tests render English, Chinese and longtable examples. Tectonic can fetch missing resources on its first run.

```powershell
python -m pip install playwright
$env:LTM_TEST_UI = '1'
$env:LTM_TEST_TEX = '1'
python -m pytest -q
```

## Eight-paper rendering check

This run used Windows x64, Python 3.12.13, Tectonic 0.15.0, cached TeX resources and two compilation workers. The paper sources and PDFs were already on disk. The benchmark does not require model credentials or send anything to a model.

| Paper | Candidates | PDF crops | Rendered |
|---|---:|---:|---:|
| [ResNet](https://arxiv.org/abs/1512.03385) | 12 | 11 | 12 |
| [Attention Is All You Need](https://arxiv.org/abs/1706.03762) | 4 | 4 | 4 |
| [BERT](https://arxiv.org/abs/1810.04805) | 8 | 8 | 8 |
| [GPT-3](https://arxiv.org/abs/2005.14165) | 21 | 21 | 21 |
| [CLIP](https://arxiv.org/abs/2103.00020) | 17 | 17 | 17 |
| [LoRA](https://arxiv.org/abs/2106.09685) | 18 | 18 | 18 |
| [LLaMA](https://arxiv.org/abs/2302.13971) | 16 | 16 | 16 |
| [DeepSeek-R1](https://arxiv.org/abs/2501.12948) | 32 | 32 | 32 |
| **Total** | **128** | **127** | **128** |

ResNet contains an uncaptioned grid with no PDF caption to match. It received a cell sketch. One CLIP float includes an extra figure. The renderer retained the source and compiled just the grid. The other 127 candidates compiled with their local wrappers. These figures measure preview generation on detected candidates. They do not establish recall, exact cropping or cell-level accuracy. The same papers were used while developing the heuristics.

- Source reading, scanning and card preparation took 6–70 ms per paper in this run. Network and PDF processing are excluded.
- Rendering all 128 candidates took 21.59 s of elapsed time across the eight papers. The median individual job took 311 ms, including PNG generation. The generated documents averaged 1.52 explicit package declarations.
- A separate single-table comparison used the first Transformer table. Both variants compiled the same body with the same cached Tectonic binary and `--untrusted`. After one warm-up each, seven alternating runs per variant gave medians of **846 ms** for the previous standalone template with 21 fixed packages and **262 ms** for the new inferred preamble with zero extra passes. This comparison isolates TeX compilation. It excludes AI, PDF rasterization, downloads and UI time.

## Preview regression check

An additional seven-paper sample exposed missing indirect citation commands, hyperlink settings, forwarded color options and `NiceTabular` environments. An intermediate development build produced images for 96 of 117 candidates. One of those previews had silently lost the first of two grids. The revised build compiled 116 candidates and displayed one labeled PDF fallback. The mixed-grid test checks both grids survive.

| arXiv ID | Candidates | Previously compiled | Now compiled | PDF fallback |
|---|---:|---:|---:|---:|
| [2210.11416](https://arxiv.org/abs/2210.11416) | 26 | 26 | 26 | 0 |
| [2305.18290](https://arxiv.org/abs/2305.18290) | 11 | 11 | 11 | 0 |
| [2310.06825](https://arxiv.org/abs/2310.06825) | 5 | 5 | 5 | 0 |
| [2312.11805](https://arxiv.org/abs/2312.11805) | 22 | 19 | 21 | 1 |
| [2407.21783](https://arxiv.org/abs/2407.21783) | 33 | 18 | 33 | 0 |
| [2412.19437](https://arxiv.org/abs/2412.19437) | 9 | 9 | 9 | 0 |
| [2610.33684](https://arxiv.org/abs/2610.33684) | 11 | 8 | 11 | 0 |

Across all 15 papers, 244 of 245 candidates compiled locally. One multimodal table required external image files. The inspector used a matched crop from the original PDF and retained the compilation error. The check used a temporary library with AI disabled. The results are a regression check on known examples, with no independent recall or cell-by-cell accuracy estimate.

## Numeric masking checks

- The 95 data values in [Attention Is All You Need, Table 3](https://arxiv.org/pdf/1706.03762#page=9) matched in reading order between the PDF, the matched crop and the unmasked compiled document. Empty cells are intentional. The caption states that unlisted values are the same as in the base model. Masking replaced the 95 values and preserved the empty cells.
- In [MORE, Table 2](https://arxiv.org/pdf/2610.33684#page=8), masking replaced all 24 response-length values and all 24 wall times, including bold entries and multi-part values such as `97m 45s`. The model names and headers remain visible.
- Unit tests exercise sparse rows, grouped labels, nested formatting, percentages, time units, scientific notation, column spans, spacing and both placeholder options. A changed-cell count is a review aid. It does not certify the absence of sensitive data.
- In the 15-paper run, both normal and masked modes compiled 244 of 245 candidates. The remaining image-dependent table kept its original PDF crop only in normal mode. Masked mode retained the processed source without an image. These are compilation counts, not an audit of every cell.

## Reproduce

Put each arXiv source archive and matching PDF in the same directory, for example `papers/1706.03762.tar.gz` and `papers/1706.03762.pdf`. Use the paper's source download and PDF links. Paper revisions and machine performance can change the results.

```powershell
python bench.py papers
python bench.py papers --render --compare 1706.03762.tar.gz
python bench.py papers --mask
```

The first command measures discovery and counts PDF thumbnails. The second also renders every candidate and runs the template comparison. The comparison uses the fixed package list in revision `12bdf94`. Its warm-up may need the network. Run again after all fonts and packages are cached. The third command runs numeric masking, prints the count for each table and disables PDF fallback.
