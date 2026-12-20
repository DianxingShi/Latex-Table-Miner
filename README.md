# LaTeX Table Miner

English · [简体中文](README_CN.md)

Pick a table from an arXiv paper or a local LaTeX project and copy the code that produced it. Table Miner reads the TeX source locally, previews the candidates, and compiles only the tables you select. **No API key is required.**

[**Download for Windows x64**](https://github.com/DianxingShi/Latex-Table-Miner/releases/latest/download/LatexTableMiner.exe) · [Release notes](https://github.com/DianxingShi/Latex-Table-Miner/releases/latest) · [Run from source](#run-from-source) · [Benchmarks](BENCHMARKS.md)

![Two of eight BERT tables selected for extraction, with thumbnails from the paper and PDF page numbers](assets/picker-en.png)

## Try it with BERT

1. Open **LatexTableMiner.exe**. The Windows build includes Tectonic. It uses the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) and may download missing TeX packages or fonts on first use. Choose **EN** in the upper right for English.
2. Paste `https://arxiv.org/abs/1810.04805` or enter `1810.04805`, then choose **Preview tables**. To work with a particular revision, include its version suffix, as in `1706.03762v7`.
3. Check **Table 02** and **Table 06**, then choose **Extract selected**. This gives you the SQuAD results and the model-size ablation. The other six tables stay out of your library.
4. Open a saved table, select **Document**, **Source** or **Packages**, and click **Copy**.

For a local project, choose **Local .tex** and open the main file. Table Miner follows common inputs such as `\input` and `\include`. If a PDF with the same name is beside the main file, the picker can use it for page previews.

> [!TIP]
> You can select a table as soon as its sketch appears. A PDF page number means the sketch has been replaced by a crop from the paper. Cards follow source order, which can differ from the printed table numbers.

## Copy the part you need

| Inspector tab | What you get |
| --- | --- |
| **Document** | A complete TeX file with inferred packages and the macro definitions used by the table. Start here to compile the table on its own. |
| **Source** | The table fragment for an existing project. For a masked extraction, **Masked source** contains the processed body. |
| **Packages** | The generated `\usepackage` lines. Check your project's preamble for duplicates or conflicting options. |
| **Notes** | A searchable note stored with the table. |

![Inspector showing the rendered SQuAD table alongside its generated LaTeX document](assets/detail-en.png)

Click a preview to enlarge it, then click the image to switch between fit-to-width and actual size. Use **Full caption** to check what blank cells mean. For matched arXiv tables, the page link opens the paper at the relevant page.

## Find a saved table by sight

Search by paper ID, caption, label or note, then click **Gallery** beside the library count. Scroll through the results, hover to enlarge a table, and click to jump to its inspector. Press **Esc** to return without selecting. The gallery remembers your place in the same results.

![A table expanding over the gallery without moving neighboring previews](assets/gallery-hover.png)

The gallery reads saved images locally. A dashed frame indicates a sketch drawn from the saved code. Browsing does not download papers, run TeX or call a model.

## Reuse a layout without its scores

Turn on **Mask numbers** before extraction. The app replaces recognized numerical cells with a dash or a space and reports how many cells changed. It recognizes values such as `94.2%`, `1.5 GB`, `97m 45s` and `91.4 ± 0.3`. Labels such as `Qwen2.5-7B` and `GSM8K` stay readable.

> [!IMPORTANT]
> The picker shows the original paper. Masking applies to the saved fragment and its rendered preview. Captions, headers, mixed text, custom macros and complex formulas may still contain numbers. Review sensitive material before sharing. Existing entries are left unchanged.

## What runs locally

- **Extraction and rendering.** The parser finds tables in TeX source, including multi-file projects, rotated tables, long tables and nested grids. Tectonic runs in temporary directories with `--untrusted`. A PDF alone cannot supply the original TeX.
- **Library.** Tables, previews and notes live in `~/LT Miner` by default. To reopen an older library, select the folder containing `library.db` and `images` in **Settings**. Preferences are in `~/.ltminer/app_config.json`. The app can read a legacy configuration on first use.
- **Optional AI repair.** This starts off. If you enable it and local repairs fail, the app can send the selected table's generated document and an error excerpt to your provider once per failed table. It accepts filtered definitions and recompiles before using them. Newly entered API keys stay in memory for the session.

## When a preview looks different

| What you see | What to check |
| --- | --- |
| **Grid only** | An outer wrapper or adjacent figure prevented compilation. Compare the extracted grids with the source. |
| **Original PDF crop** | TeX compilation failed. You can still inspect the paper image and expand the error details. Masked extractions disable this fallback. |
| **Source only** | The code and diagnostic were saved without a usable image. Check missing figures, local styles and custom macros. |
| Question marks in citations | A standalone table may lack the bibliography. Restore the references in your own project. |

In a [15-paper regression check](BENCHMARKS.md), **244 of 245 detected candidates compiled locally** with AI disabled. One table needed external images and used a PDF crop. These counts measure rendering of detected tables. They do not establish whether every table was found or every cell matches the original.

## Run from source

The tested environment is Windows x64 with Python 3.12. The repository includes `tectonic.exe`. You can also set `LTM_TECTONIC` to an absolute executable path.

```powershell
git clone --depth 1 https://github.com/DianxingShi/Latex-Table-Miner.git
Set-Location Latex-Table-Miner
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

<details>
<summary>Build the Windows executable and run tests</summary>

Keep `tectonic.exe` in the repository root. The build script writes `dist\LatexTableMiner.exe`.

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller pytest
python -m pytest -q
.\build.ps1
```

See [BENCHMARKS.md](BENCHMARKS.md) for the optional Chrome and Tectonic tests and the commands for measuring extraction and rendering.

</details>

## Feedback and use

When [reporting a problem](https://github.com/DianxingShi/Latex-Table-Miner/issues), include the arXiv ID and version, table number, masking setting and error message. For private projects, share a minimal example with sensitive content removed.

For learning and academic exchange only. **Commercial use and resale are prohibited.** Author [DianxingShi](https://github.com/DianxingShi).

[Star history](https://www.star-history.com/#DianxingShi/Latex-Table-Miner&type=date&legend=top-left)
