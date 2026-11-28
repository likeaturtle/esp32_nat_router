# ESP32 NAT Router 产品说明书（构建说明）

本目录包含产品说明书的源文件、构建脚本与依据的调研笔记。

## 交付物

| 文件 | 说明 |
|---|---|
| `ESP32_NAT_Router_产品说明书_V1.0.docx` | 产品说明书（Word 格式，61 页） |
| `ESP32_NAT_Router_产品说明书_V1.0.pdf` | 同一内容的 PDF（用 LibreOffice 渲染，用于校对分页） |

说明书依据仓库 `master` 分支 v2.5.0 的代码、README、Web 界面截图与固件分区/构建脚本编写，
覆盖 7 种固件变体、Web 界面、命令行、网络功能、升级方法、注意事项与 NVS 参数附录。

版式沿用参考文档 `Movio_产品说明书.docx` 的排版结构，配色改用固件 Web UI 的主题色
（`components/http_server/theme.css`）：暖中性底色、深绿强调色 `#1A5C4A`、
成功/警告/危险三种语义色，表格表头与提示框均取自该色板。

## 目录结构

```
build_manual.py     # 入口：组装文档、两遍构建（先排版，再回填目录页码）
docx_kit.py         # 样式与排版工具（页眉页脚、标题、表格、提示框、图注、目录）
content_front.py    # 封面、文档信息、前言、阅读约定
content_ch1.py … content_ch7.py
content_appendix.py # 附录 A（NVS 参数）/ B（术语表）/ C（修订记录）
prep_assets.py      # 裁剪界面截图、绘制拓扑与数据流示意图
pdf_outline.py      # 从 PDF 书签中提取各标题页码，用于生成目录页码
build/assets/       # 生成用图片（截图与自绘示意图）
research/           # 编写时依据的代码调研笔记（CLI / Web / 功能 / 构建 / NVS）
```

## 重新构建

需要 Python 3 与 python-docx、Pillow（本会话使用 DSH 内置运行时）。

```bash
python3 prep_assets.py                 # 1. 生成 build/assets 下的图片
python3 build_manual.py --pass1        # 2. 第一遍：目录页码占位
#    把 build/manual_pass1.docx 转成 PDF（LibreOffice），再提取页码：
python3 pdf_outline.py build/manual_pass1.pdf > build/pages_raw.json
python3 build_manual.py --pages build/pages_raw.json   # 3. 第二遍：回填目录页码
```

目录页码基于 LibreOffice 的排版结果；在 Word/WPS 中打开时，若缺少 微软雅黑 / Calibri
字体，分页可能有 1–2 页差异，届时按需手动调整目录页码即可。

## 内容基准

- 固件版本：`PROJECT_VER = 2.5.0`（`CMakeLists.txt`）
- 分支：`master`（提交 `a4ad86e`）
- 硬件：ESP32 / S3 / C3 / C5 / C6（WiFi 上行）+ WT32-ETH01 / Olimex ESP32-POE-ISO（以太网上行）
