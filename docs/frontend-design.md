# Phase 05.1–05.4 前端设计、动效与凭证

已完成设计系统、英文电脑界面、统一动效和 SVG/PNG/PDF 凭证导出。保持编码静止，动效绑定实际扫描结果；实体拍屏复验及真实打印机验收仍待现场完成。

## 05.1 · Design System

Institutional Modernism：左对齐现代主义排版、12 列网格、直角规则线、充分留白。背景 #F4F4EF、正文 #111111、辅助 #888888、处理/许可强调 #C6FF00、拒绝 #D82C20。

IBM Plex Sans 400/500/600 和 IBM Plex Mono 400 均从 IBM 官方仓库固定提交下载至 `frontend/assets/fonts/`，保留许可证与来源说明。运行时不访问外部字体服务。

- `styles/tokens.css`：颜色、字体、字号、间距、边框及预留动效参数。
- `typography.css`：本地字体加载。
- `layout.css`：电脑一屏构图与全局网格。
- `screens.css`：Welcome、Questionnaire、Inspection、Processing、Result。
- `components.css`：按钮、进度条、维度指标。
- `motion.css`：只有控件反馈，编码完全静止，支持 reduced-motion。
- `debug.css`：独立操作台布局。

不单独开发手机版，也不继续手机尺寸验收。小窗口只保留基础溢出保护；桌面全屏是设计目标。

## 05.2 · 内容与流程

全部展示文案均为英文，包括 Debug、错误提示、按钮、状态和无障碍标签。后台中文错误在 `js/copy.js` 的展示层翻译；未知中文诊断给出英文通用提示，后台接口和算法保持不变。

Welcome 保留机构、FORM、首字母大写的评估标题和 START。三行标题在屏幕正中央居中，句号改为同尺寸黑色小眼睛，移除原右侧栏。START 后以独立覆盖层让眼睛从标点位置移动放大至屏幕中央，眨眼一次、淡出；随后黑底准备画面显示 Initializing assessment / Awaiting responses，再进入第一题。约 2.6 秒，不伪造扫描成功；reduced-motion 跳过开场。删除介绍、顶部程序编号和页脚栏，仅保留左下角 Restart。问卷八题及顺序不变，每次一题，问题居中，保留 Previous。第八题后自动调用既有 `/api/session/ready`，同步旧照片、建立新扫描基线，成功后一次性插入编码，不再要求确认。

Inspection：沿用原始 `frontend/encoder.js`，几何仍读取同一 JSON。新增 `js/encoder.js` 仅重导出原函数，不改变坐标、边界、方向标记或静区。按容器等比适配，不做动画、闪烁、opacity、filter 或 transform。错误行占固定空间，重扫提示不会移动编码。

Processing 对应后端真实 decoding/classification 状态。成功收到 session.result 后，以约 5 秒展示已确认的序列、Profile 和评估完成，再揭示判决；使用过去式文案说明这是已完成结果的呈现，不声称仍在计算。只有成功解码的数据进入序列显示，不读问卷答案填充。失败保留静止编码并显示英文重试提示。

开场准备与扫描成功后共用 `machineSequence`：开场约 4.8 秒、成功约 5.2 秒，含重复文本突现／错位、标题局部切片、8×8 区域像素坏屏与末段稳定。故障图层 aria-hidden，不进入分类和光学图形，也不改变原始八位数据。局部跳切、不做全屏闪白。动效时间集中于 `motionTiming`；切换／重置清除图层及计时器，中途开启 reduced-motion 直接完成展示，不停在处理中。

Result：放大的身份标签和入境判决为两大视觉元素，保留简短描述、四维几何指标、行政通知与 Record ID。详细评分和长行政报告只在 Debug。Issue document 读取当前后端结果生成凭证，生成前后复核会话，防止跨参与者签发。凭证页的 Next applicant 清空前端记录、编码和结果，并调用原重置接口。

Exhibition 不含设备参数、实时图、开发控制或 Mock 按钮。Mock 测试从 `/debug` 触发，模拟页面显示 `Preview / Not an issued record`，浏览器标题带 `[MOCK]`，不会冒充已签发设备记录。Debug 的“Use current questionnaire answers”只设置模拟测试图案；实体模式仍禁止模拟接口。

`js/questionnaire.js` 管理本地回答；`js/app.js` 管理兼容 API 与界面状态；根目录 `app.js` 保留兼容入口。`js/motion.js` 管理时序、文字遮罩、取消和 reduced-motion。扫描等待从不进入动画；切换或重置取消未完成效果与结果展示序列。

## 05.4 · 独立凭证模块

`js/document.js` 仅接收完整分类 JSON，验证 source.mode、照片哈希、扫描 revision、Record ID、binary、profile 与 decision，不接收问卷答案。模板 `templates/admission-card.svg` 独立编辑，源数据进行 XML 转义；凭证有机构、标签、判决、行政通知、编号、UTC 签发时间、八位数据、Profile、光学装饰和 FICTIONAL DOCUMENT。装饰图形不是正式扫描码。

SVG 内嵌三个本地字体，85.6 × 54 mm；PNG 为 2022 × 1276 像素（按 600 dpi 换算）；PDF 将同一 600 dpi 渲染图封装为标准单页图像 PDF，MediaBox 为 242.646 × 153.071 pt，非可编辑文字。无新增服务、外网依赖或后端接口。Print record 使用同一 SVG 和独立打印样式；实际打印机及纸张支持尚未验收。

Mock 的界面、SVG、PNG、PDF 均保留 Preview 标记；实体记录仍声明 FICTIONAL DOCUMENT。签发时间每次生成时固定，同次三格式保持一致；重置后内存清空，不保存参与者历史。保存文件由浏览器下载到用户本地目录。

## 验证与边界

61 项后端回归测试通过。另用隔离 Mock 服务在桌面浏览器检查首页、逐题/返回、第八题自动编码、真实处理状态、失败重扫、两种判决、长标签、连续参与者及 Debug；测试服务首张图故意无效、解码延迟仅用于观察状态，不写入生产后端。

1280×720 桌面检查中主要页面内容完整一屏，无额外纵向滚动。错误重扫前后编码的 SVG、坐标、宽高一致；动画为 none、transition 为 0s。纯英文界面及错误分支另行检查。固件、设备通信、光学算法、分类规则和数据、原始编码生成器共 13 份受保护文件的 SHA-256 未变。

05.3–05.4 补充验证：61 项 Pytest、6 项 Node 测试通过；16 标签 × 两种判决模板数据、来源拒绝、XML 转义、PDF 字节偏移／物理尺寸、光学等待无动画及 reduced-motion。桌面浏览器完成实际三格式下载、允许／拒绝两版、失败重扫及连续会话清空检查；Poppler 复核两版 PDF 渲染，PNG 为 2022 × 1276 像素。13 份受保护文件哈希不变。

视觉重构后尚未重新手持设备拍屏；等比显示使用相同 SVG 结构，但现场拍摄距离、亮度与取景仍需实机复验。下一步 05.5 现场集成与实体打印机验收。
