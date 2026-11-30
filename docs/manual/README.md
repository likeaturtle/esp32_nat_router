# MetaMate Router 产品说明书（构建说明）

本目录包含 MetaMate Router（ESP32-S3 整机）产品说明书的源文件、构建脚本与
编写时依据的代码调研笔记。说明书只面向 ESP32-S3 整机，不涉及其他芯片、派生项目、
开源仓库或用户自行刷机的内容。

## 交付物

| 文件 | 说明 |
|---|---|
| `MetaMate_Router_产品说明书_V1.0.docx` | 产品说明书（Word 格式，58 页） |
| `MetaMate_Router_产品说明书_V1.0.pdf` | 同一内容的 PDF（用于校对分页） |
| `MetaMate_Router_快速上手指南_V1.0.docx` | 面向普通用户的快速上手指南（Word 格式，12 页） |
| `MetaMate_Router_快速上手指南_V1.0.pdf` | 同一内容的 PDF |

说明书依据仓库 `master` 分支 v2.5.0 的设备行为、Web 界面截图与固件分区信息编写，
覆盖 S3 硬件规格、Web 界面、命令行、网络功能、OTA 在线升级、售后 USB 恢复、
使用注意事项与精简后的 NVS 参数附录。

版式沿用参考文档 `Movio_产品说明书.docx` 的排版结构，配色采用固件 Web UI 的主题色
（`components/http_server/theme.css`）：暖中性底色、深绿强调色 `#1A5C4A`、
成功/警告/危险三种语义色，表格表头与提示框均取自该色板。

## 目录结构

```
build_manual.py     # 入口：组装文档、两遍构建（先排版，再回填目录页码）
docx_kit.py         # 样式与排版工具（页眉页脚、标题、表格、提示框、图注、目录）
content_front.py    # 封面、文档信息、前言、阅读约定
content_ch1.py … content_ch7.py
content_appendix.py # 附录 A（NVS 参数）/ B（术语表）/ C（修订记录）
quickstart/build_quickstart.py
                    # 快速上手指南：独立入口，复用 docx_kit 样式与同一批截图
prep_assets.py      # 裁剪界面截图（页面整体 + 内容栏局部）、绘制拓扑与数据流示意图
tools/preview_ui.py # 按固件页面模板 + 示例数据渲染中文界面截图（headless Chrome）
pdf_outline.py      # 从 PDF 书签中提取各标题页码，用于生成目录页码
media/              # 中文界面整页截图（快速开始 / 映射 / 防火墙 / VPN 的裁剪源）
build/assets/       # 生成用图片（截图与自绘示意图）
research/           # 编写时依据的代码调研笔记（CLI / Web / 功能 / 构建 / NVS）
```

第 3 章的每个页面配 “页面整体 + 关键表单局部” 两张截图：整体图裁到卡片边界
（不会在半张卡片中间截断），局部图取页面内容栏（x 220–980），使打印时字段名
与取值可读。截图统一使用 Web 界面的简体中文（切到英文一样，只是文案不同）。

界面截图来源：`UI_Index_zh.png`、`UI_Scan_zh.png`、`UI_Config_zh.png` 是设备截图；
映射、防火墙、VPN、快速开始四页只有英文截图，改由 `tools/preview_ui.py` 渲染——
它展开 `components/http_server` 里的页面模板，按 `http_server.c` 的格式串重放示例
数据，内联 `theme.css` 与中英词典，用 headless Chrome 以 1200 px 视口截图，因此
版式、配色与中文文案都来自固件本身。页面模板改动后重新渲染：

```bash
python3 tools/preview_ui.py            # -> media/*.png（重新截图）
python3 tools/preview_ui.py --report   # 打印卡片边界，用于更新 prep_assets.py 的裁剪框
```

## 快速上手指南

`quickstart/build_quickstart.py` 生成面向普通用户的 12 页指南：不需要命令行、
不展开参数细节，只讲“连热点 → 打开 192.168.4.1 → 填写两个 Wi-Fi → 确认能上网”，
再追加日常使用、常见问题与安全售后。版式、配色、页眉页脚与说明书一致
（复用 `docx_kit.Manual`），插图复用同一批中文界面截图；第 1 章的实物标注图取自
`media/device_ports.jpg`（由产品照片加 1–4 号标注）。

```bash
python3 quickstart/build_quickstart.py                       # 生成 docx
python3 quickstart/build_quickstart.py --out /tmp/quick.docx # 输出到别处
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
- 硬件：MetaMate Router（ESP32-S3-DevKitC-1-N8R8 规格：8 MB QIO Flash + 8 MB OPI PSRAM，
  无 OLED，仅板载天线，电源指示灯 + WS2812B 全彩 LED（数据脚 GPIO48））
- 固件已同步改为 MetaMate Router 品牌（Web 界面、启动横幅、默认热点/主机名、MQTT 主题）；
  文档截图均隐藏了页面顶栏（品牌工具栏），图形在正文中只说明页面内容
