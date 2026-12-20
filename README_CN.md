# LaTeX Table Miner

[English](README.md) · 简体中文

从 arXiv 论文或本地 LaTeX 项目中挑出需要的表格，直接复制表格源码、独立文档或宏包声明。程序在本地解析 TeX 源码，先展示候选表格，只编译你勾选的部分。**默认无需 API Key。**

[**下载 Windows x64 版**](https://github.com/DianxingShi/Latex-Table-Miner/releases/latest/download/LatexTableMiner.exe) · [更新说明](https://github.com/DianxingShi/Latex-Table-Miner/releases/latest) · [从源码运行](#从源码运行) · [测试报告](BENCHMARKS.md)

![BERT 论文的 8 张候选表格，已勾选第 2 张和第 6 张，缩略图旁显示 PDF 页码](assets/picker.png)

## 用 BERT 论文试一次

1. 打开 **LatexTableMiner.exe**。Windows 单文件版已包含 Tectonic，需要系统安装 [Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。首次编译时可能会联网补齐宏包和字体。
2. 粘贴 `https://arxiv.org/abs/1810.04805`，也可以直接输入 `1810.04805`，点击「预览选表」。要提取指定版本，保留版本后缀即可，例如 `1706.03762v7`。
3. 勾选 **Table 02** 和 **Table 06**，点击「提取所选」。资料库会新增 SQuAD 实验结果和模型规模消融实验两张表，其余六张不会编译或入库。
4. 打开任意一条记录，切换到「独立文档」「原始片段」或「宏包」，点击「复制」。

处理本地项目时，点击「本地 .tex」并选择主文件。程序会跟随 `\input`、`\include` 等引用读取子文件。把同名 PDF 放在主文件旁，选表时还可以看到原文截图。

> [!TIP]
> 「速览」出现后就能勾选，无需等待 PDF 下载。匹配到原文后，卡片会换成截图并标出页码。卡片编号按源码出现顺序排列，可能与论文印刷版的表号不同。

## 选择要复制的内容

| 标签页 | 适合的用途 |
| --- | --- |
| **独立文档** | 单独编译这张表。生成的 TeX 文件包含推断出的宏包和表格用到的宏定义。 |
| **原始片段** | 把表格放进已有的 LaTeX 项目。开启「隐藏数值」后，这里显示处理过的「脱敏片段」。 |
| **宏包** | 复制生成的 `\usepackage` 声明。粘贴前请检查自己的导言区，避免重复加载或选项冲突。 |
| **备注** | 记录表格用途、实验设置或关键词，方便下次检索。 |

![检查器中显示 SQuAD 表格预览和可复制的独立 TeX 文档](assets/detail.png)

点击预览图放大，再次点击可切换原始尺寸和适应宽度。遇到空白单元格时，点击「展开表注」查看作者的说明。匹配到 arXiv 原文后，可以点击页码直接打开对应页面。

## 在资料库里按样式找表格

用论文编号、表注、标签或备注搜索，然后点击资料库旁的 **纯净预览**，就能只看编号和表格。滚轮上下浏览，悬停平滑放大，点击缩略图或放大框直接进入对应详情。按 **Esc** 退出，再次打开相同结果时会恢复浏览位置。

![纯净预览中，鼠标悬停的表格在其他缩略图上方放大](assets/gallery-hover.png)

浏览资料库只读取本地记录。虚线框表示图片缺失，程序根据保存的代码绘制了速览。浏览时不会重新下载论文、编译表格或调用 AI。

## 保留版式，隐藏数值

提取前开启 **隐藏数值**，在「偏好设置」里选择用短横线或空格替换数值。程序能识别 `94.2%`、`1.5 GB`、`97m 45s` 和 `91.4 ± 0.3` 等写法，保留 `Qwen2.5-7B`、`GSM8K` 等名称。结果页会显示实际替换的单元格数。

> [!IMPORTANT]
> 选表弹窗展示原文，隐藏数值作用于提取后保存的片段和编译预览。表注、表头、混合文本、自定义宏和复杂公式中仍可能有数字。分享敏感内容前请人工复核。已有记录不会被自动改写。

## 数据保存和网络请求

- **解析与编译**都在本地进行。支持多文件项目、跨栏表、旋转表、长表和嵌套网格。Tectonic 在临时目录中以 `--untrusted` 模式运行。提取原始代码需要论文公开 TeX 源码，只有 PDF 时无法还原原始 TeX。
- **资料库**默认保存在用户主目录下的 `LT Miner`。升级后，在「偏好设置」里选回包含 `library.db` 和 `images` 的文件夹即可继续使用旧资料库。新版配置位于 `~/.ltminer/app_config.json`，首次运行时可读取旧配置。
- **AI 辅助修复**默认关闭。手动开启后，仅当本地修复失败时，才会向所选服务发送该表的独立文档和错误摘要，每张失败的表最多请求一次。程序只采纳经过筛选的定义，并重新编译验证。新输入的密钥只保留在当前会话中。

## 如何判断预览结果

| 显示内容 | 含义和处理方式 |
| --- | --- |
| **仅编译表格主体** | 外层包装命令或相邻插图影响了编译。可对照原始片段检查子表是否齐全。 |
| **原文 PDF 截图** | LaTeX 未编译通过。仍可查看原文截图，展开错误详情定位问题。隐藏数值时禁用此回退。 |
| **仅保存源码** | 没有可用的预览图，源码和错误信息仍会保留。请检查外部图片、本地样式文件和自定义宏。 |
| 引用位置出现问号 | 独立文档可能缺少参考文献。放回自己的项目后，请补齐文献和交叉引用。 |

在 [15 篇论文的回归测试](BENCHMARKS.md)中，关闭 AI 后，**245 张候选表中有 244 张在本地编译成功**。另 1 张依赖外部图片，普通模式下显示原文截图。这个结果衡量已发现表格的编译情况，无法说明是否有漏表，也不代表已逐格核准数据。

## 从源码运行

已在 Windows x64 和 Python 3.12 环境下测试。仓库包含 `tectonic.exe`，也可以用环境变量 `LTM_TECTONIC` 指定其他可执行文件的绝对路径。

```powershell
git clone --depth 1 https://github.com/DianxingShi/Latex-Table-Miner.git
Set-Location Latex-Table-Miner
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

<details>
<summary>打包 Windows 程序并运行测试</summary>

保留仓库根目录下的 `tectonic.exe`。打包完成后，程序位于 `dist\LatexTableMiner.exe`。

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller pytest
python -m pytest -q
.\build.ps1
```

Chrome 界面测试、Tectonic 编译测试及性能复测步骤见 [BENCHMARKS.md](BENCHMARKS.md)。

</details>

## 反馈与使用范围

提交 [Issue](https://github.com/DianxingShi/Latex-Table-Miner/issues) 时，请附上 arXiv 编号及版本、表号、是否开启隐藏数值和错误信息。私有项目请提供移除敏感内容后的最小示例。

本项目仅供学习和学术交流，**严禁商用或倒卖**。作者 [DianxingShi](https://github.com/DianxingShi)。

[查看 Star 历史](https://www.star-history.com/#DianxingShi/Latex-Table-Miner&type=date&legend=top-left)
