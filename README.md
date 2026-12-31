# 明州健康通 V4 · 免费部署指南

独立中文公共卫生信息辅助平台。不是 MDH、MPCA、NWS、Mayo Clinic 或任何政府机构的正式系统。不是紧急送达渠道。

## 基础功能（V2 保留，V3 改进见下节）
- 每30分钟尝试采集 NWS 明州有效天气预警 API，每12小时尝试采集 MDH 新闻公告列表。MPCA 实测返回人工验证页面，暂仅提供官方入口，不绕过验证。天气标题采用有限的中文术语映射；未收录名称保留英文。
- MDH 提取公开新闻列表标题、原文链接与日期，并进一步抓取正文、使用免费模型翻译。不是紧急事件监测，不判断新闻仍有效。
- 网页显示采集成功、失败、过期状态；天气有效期在网页上检查。抓取失败保留上次成功记录并警示，不等同于无风险；成功返回有效天气列表后，下线不再出现的记录。
- 搜索原始地区文字和标题，分类筛选、复制通知摘要（供微信、朋友圈、小红书人工发布），演示单独标注。
- 无用户登录、无收集个人数据、没有短信、邮件、微信自动发布或后台推送；后续可以加。不要把搜索当成精确地理围栏。
- 每轮更新把 JSON 快照提交到公开仓库并重新部署网页。仓库中只有公开数据。免费公开仓库预期不产生 Actions 标准 runner 和 Pages 费用；不使用付费 API，但免费服务可能改变或限制。

## 一次性部署（不需要信用卡或付费域名）
1. 注册 GitHub 免费账号。创建 **Public** 仓库，如 `mn-health-alerts`，默认分支命名为 `main`。
2. 解压本 ZIP，保留目录结构，将 `site/`、`scripts/`、`cache/`、`requirements.txt` 和 `README.md` 上传至仓库根目录。浏览器上传若遗漏隐藏文件夹，在仓库点击 Add file → Create new file，文件名填写 `.github/workflows/update.yml`，将压缩包同名文件的完整内容复制进去，再提交。不要直接把 ZIP 上传为一个文件。
3. 仓库 Settings → Pages → Build and deployment → Source 选择 **GitHub Actions**。
4. Settings → Actions → General → Workflow permissions 选择 **Read and write permissions**（若组织限制，使用个人仓库）。确认 Actions 已启用；若暂时不能推送数据文件，检查默认分支是否禁止机器人提交。
5. 可在 Settings → Secrets and variables → Actions → Variables 配置变量 `NWS_CONTACT`，填入项目公开联系网页或联系邮箱，供 NWS 请求识别（不要写私人密码）。
6. Actions → 自动采集并发布 → Run workflow → 选择 main → Run workflow。查看运行日志。完成后 Settings → Pages 查看真实网址。没有成功部署记录之前，不要分发网站二维码。
7. 等待下一轮定时运行，确认 NWS 和 MDH 来源状态与官方原文。默认每小时 UTC 分钟07和37运行（MDH 成功后间隔12小时再次检查），明州当地时间的分钟相同。GitHub 调度存在延迟；公开仓库长期无活动可能停止定时任务。定期检查 Actions。

## 本地试用
如果电脑装有 Python 3：
```sh
python -m pip install -r requirements.txt
python scripts/collect.py
python -m http.server 8000 --directory site
```
浏览器打开 http://localhost:8000 。关闭后本地服务停止；实际定时云端流程不依赖电脑。
默认的 data.json 只包含一次测试快照或初始空状态；网页不把演示当作实时数据。

## 已验证文档
- NWS API：https://www.weather.gov/documentation/services-web-api
- NWS MN Active Alerts：https://api.weather.gov/alerts/active?area=MN
- MDH：https://www.health.state.mn.us/news/pressrel/index.html
- MPCA：https://www.pca.state.mn.us/news-and-stories
- GitHub Schedule：https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- GitHub Pages：https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

## 安全与后续
上线前安排术语表专业复核、监测来源的使用条款和机器人访问规则、测试多类有效天气预警及取消更新，并试用移动设备。地方化学事故、饮水通知等可能不在新闻列表或天气 API，不能向居民承诺完整监测。普通新闻需阅读原文。英文指令不得由未经审核模型擅自改写。紧急请保留 WEA、地方官方通知和校园通知；危及生命拨911。

## V3.0：完整公告和免费本机翻译

- 保留 V2 的明州背景图片、地图轮廓、美术设计、来源状态、天气筛选、原文链接和演示。
- MDH：公开列表 -> 每个详情页 -> 核对标题 -> 提取标题后的正文段落（不抓导航、订阅、联系人或附件）；若正文结构不匹配、请求失败，明确标注。
- NWS：直接使用官方 API 结构化正文及英文行动指令，机译仅辅助理解；固定天气预警名称仍优先显示。
- MPCA：V2 实测遇到验证页面，继续保留官方入口，不绕过验证。本版尚不自动抓取 MPCA 公告。
- 免费模型 Argos English→Chinese 1.9，使用 CTranslate2 CPU int8 + SentencePiece；从官方 Argos 模型仓库下载并校验 SHA-256。模型不需要 API 密钥、信用卡和 GPU。模型首次下载约 68 MiB，GitHub Actions 缓存后重复使用。Python 依赖通过 requirements.txt 安装。
- 结构化摘要是原文开头句子的摘录及翻译，地区、人群、行动与不确定性是正则提取的原文相关句子，并非模型自由生成事实，也不是精确识别范围。找不到时标记未自动识别。全文按句翻译再按段展示。
- 自动机译可能误译政府机构、法律、地名、数字、否定和行动指令；保留英文原文，务必核对。单独的 reviewed.json 是对指定内容哈希的人工式原文核对摘要；正文变化时该摘要不再匹配，不会套用旧结论。
- cache/translations.json 按英文正文、标题、模型和处理版本的 SHA-256 缓存，保留最近 200 个条目；更新任务将缓存及最新 JSON 提交到仓库。模型二进制通过 GitHub Actions 缓存，不放入 Git 仓库。
- 默认每半小时抓取 NWS；MDH 列表及详情在成功后约每 12 小时检查一次；手动 Run workflow 会强制重新抓取正文，但仍复用翻译内容缓存。首次上传 V3 会重新处理旧索引。免费托管的额度、调度和访问权限取决于 GitHub；不存在实时送达保证。
- 复制中文摘要按钮生成可转发的文本；手机支持 Web Share 时调用系统分享面板，能否选择微信取决于系统/微信。否则复制到剪贴板。不会自动向微信发消息，不提供 SMS、邮件、后台推送。

### 本地运行 V3（Python 3.12）
```
python -m pip install -r requirements.txt
python scripts/collect.py
python -m http.server 8000 --directory site
```
首次运行会下载免费模型。如已有 V2 仓库，更新所有文件（特别是 .github/workflows/update.yml、requirements.txt、scripts/、cache/、site/）；重新执行一次手动 Actions。不要删除 reviewed.json：其核对内容只在正文内容哈希一致时使用。
在线网页必须通过 HTTP/HTTPS 访问；另附的独立 HTML 预览不会联网采集，只展示已测试的快照，部分公告可能仍等待首次部署采集。不要将预览版当实时预警。

### 免费开源项目
https://github.com/argosopentech/argos-translate
https://github.com/argosopentech/argospm-index
https://github.com/OpenNMT/CTranslate2
https://github.com/google/sentencepiece

## V4.0：风险筛选、天气历史与地点匹配

- **全部天气信息源均为 NWS 官方 API**。当前有效警报每次任务查询；历史接口 `/alerts?area=MN&limit=500` 每约3小时回填（官方通常只提供最近7天）；每次采集保存到历史缓存，不误把旧警报当现行警报。若警报消失但无取消记录，只标历史，不宣称官方解除；只有明确 Cancel 才标解除。
- 官方 HWO 危险天气展望每约3小时获取 ARX、MPX、DLH、FGF、FSD、ABR 发布的明州相关天气区内容。它是展望，不是警报；个别办公室可能没有产品或抓取失败。有部分产品中文模型失败时保留英文原文。HWO 官方正文保留 DAY ONE / DAYS TWO THROUGH SEVEN 相关段落。
- 首页默认显示有效警报、未超过24小时的展望、最近7日风险公告；历史/全部风险选项可以查看以前记录。此显示窗口不是官方健康风险结束日期。不能保证恢复超过 API 回溯窗、尚未被本项目保存的全部历史警报。历史接口一次最多请求500条，极端事件大量发生时可能无法完整回填（本次108条无分页）。
- `site/geography.json` 使用 NWS 87郡、98个天气区名称及 Census 2020 place-by-county 文件，共907个不同城市／统计地点名称。地区框或原搜索框精确输入城市／郡，可包含所属郡、全州相关公告及标注为范围待核实的公告。NWS 使用原始 SAME/FIPS 与 UGC 区名辅助匹配；天气区可能跨郡、只覆盖部分郡，不能代替警报实际几何边界。州级新闻从正文判断全州相关内容或全民防护建议，并不意味着整个州发生同一次事件；范围未知的新闻不会被默默排除。若不认识城市名称，退回文字搜索。地理底表为2020 Census及本轮NWS数据快照，需定期维护。
- MDH 按标题与正文相关性规则保留健康风险、暴发、暴露、召回、饮水/环境风险及影响居民的医疗服务中断；排除单纯表彰、纪念、人事、行政与宣传。无法确定相关性的内容留在后端历史缓存，暂不公开。规则可能有误筛，需定期审核。
- 详情请求延长至45秒；临时网络、HTTP 5xx等错误间隔5秒再试；第二次仍临时失败时，可尝试已确认官方 MDH 备用域名 www.web.health.state.mn.us 的相同路径，核对文章标题及正文。401/403/429或含 Retry-After 时不立即换域绕过；失败排入持久队列，退避30分钟至12小时（更长 Retry-After 优先）。每次任务最多处理6条待抓取详情。手动触发不强制越过退避。
- `cache/history.json` 保存成功正文与各版本天气记录；`cache/retry.json` 保存失败任务、原因及下次时间；`cache/diagnostics.json` 保存最近500条尝试与结果；`cache/translations.json` 保留翻译复用。失败保留旧正文并明确标注。缓存长期会增长，需维护仓库大小。
- MPCA仍只有官方网址入口，不绕过验证。未接入内部HAN或邮件，不能保证全灾种覆盖或及时推送。零额外费用目标限 GitHub 标准公开仓库免费资源；网站不能代替官方应急渠道。
- 在 GitHub 更新 V3 时，将 V4 的整个内容覆盖（不要删除既存更近期的历史缓存，先合并同 ID 记录；如果从本包新建，直接上传即可）。需要提交新增 `site/geography.json`、`scripts/policy.py`、`cache/` 和 GitHub workflow。第一次手动运行后检查 Actions 日志及网页来源状态。

官方文档：
https://www.weather.gov/documentation/services-web-api
https://www.weather.gov/documentation/services-web-alerts
https://www2.census.gov/geo/docs/reference/codes2020/place_by_cou/st27_mn_place_by_county2020.txt
