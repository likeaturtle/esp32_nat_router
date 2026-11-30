# 淘宝商品详情图（MetaMate-Router）

面向淘宝详情页的图文卡片系列：把说明书与快速指南里的卖点、参数和注意事项
做成图片。共 10 张，**宽 1440 px，单张最高 2113 px**（要求：宽 ≥1440、高 ≤3000）。

## 文件

| 序号 | 文件 | 内容 |
|---|---|---|
| 01 | `out/01-cover.png` | 首屏：品牌、产品名、三个核心卖点、关键参数条 |
| 02 | `out/02-scenes.png` | 适用场景：访客 / IoT / 小办公室 / 企业网转普通 Wi-Fi |
| 03 | `out/03-ports.png` | 实物照片 + ①–④ 接口按键标注 + 接口参数 |
| 04 | `out/04-three-steps.png` | 三步连上网 + 快速开始页截图 |
| 05 | `out/05-webui.png` | Web 管理界面：系统状态页与六个入口 |
| 06 | `out/06-network.png` | 网络能力：NAT/DHCP、端口转发、固定地址、ACL、统计、双 OTA |
| 07 | `out/07-vpn.png` | WireGuard VPN：导入、MSS/PMTU、断网保护、分流 |
| 08 | `out/08-specs.png` | 规格参数表 |
| 09 | `out/09-notice.png` | 买前须知：2.4 GHz、8 台、5–15 Mbps、HTTP、串口权限 |
| 10 | `out/10-faq.png` | 六个常见问题 |

`contact-sheet.png` 是全部页面的缩略预览，**不要上传**，由生成脚本自动重绘。

> 原「包装、保修与支持」页（`11-service`）已按要求移除，不再生成；
> 如需找回，见提交 `2d0e572`。

## 设计规范

- 版心：1440 px 宽，左右留白 110 px，内容 1220 px；页脚统一为品牌 + 固件版本。
- 字号按手机阅读设定：详情图在淘宝上约按 750 px 宽显示，因此正文 37–39 px
  （缩到 750 宽约 19–20 px），标题 96 px，卡片标题 46 px。
- 配色沿用固件 Web 界面与说明书：暖纸白 `#FFFFFF / #F9F8F4`、深绿 `#1A5C4A`、
  发丝线 `#E3E2DC`；警告块用 `#FBF0EE` + 深红 `#B3261E`。
- 字体：macOS 的 冬青黑体（Hiragino Sans GB），粗体用 ttc 的 bold 索引。

## 重新生成

```bash
python3 docs/manual/prep_assets.py                  # 生成 build/assets（截图、拓扑图等）
python3 docs/manual/marketing/build_detail_images.py
```

脚本会校验每张图宽度为 1440、高度不超过 3000。文案与数字来自
《MetaMate Router 产品说明书》与《快速上手指南》，改动时请同步核对：

- 默认值：AP `192.168.4.1/24`、DHCP 池 `192.168.4.2–101`、最多 8 台客户端；
- 能力边界：仅 2.4 GHz、转发约 5–15 Mbps、Web 为 HTTP、串口无鉴权；
- 恢复出厂：长按 BOOT 5 秒；Reset 仅重启。

图片可整体等比缩放（如上传前压到 750 或 1200 宽），版式不变。
