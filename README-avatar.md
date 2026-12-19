# POA 历史头像 · 1C 工具

此版在 1B 内部预览站的基础上增加头像检查、补存与展示。压缩包只含程序和说明。2026 年 12 月 18 日的附件核验结果是 7,405 个正式附件地址、1,059 个嵌图地址已保存，23 个旧链接未取回，另有 490 个站外地址。这些计数不能用于证明用户头像已保存。

## 在原 Windows 电脑运行

1. 将整个 ZIP 解压到新的可写目录，保留 POA 子目录，电脑需有 Python 3.9 或更新版本。默认读取 %USERPROFILE%\Documents\Codex\2026-12-16\new-chat\poa-archive，可将包含 data 和 phase1b 的目录拖到对应的 cmd 文件上。
2. 首先双击 **AvatarCheck.cmd**。仅离线检查，不上传原库、不连接 BBS 或新服务器。等它打印汇总报告路径。avatar-report.json 仅记录计数和字段名，不含用户名、头像链接、头像图片或正文。可把这份报告用于排查。若报错请以窗口提示为准，旧报告不代表本次运行成功。
3. 如果有“运行前可尝试补存的引用”，且你有权保存这些站内公开头像，双击 **AvatarBackup.cmd**。这一步会从原站尝试补图，每秒最多一次，遇到 401、403 或 429 停止继续请求。仅处理明确的 bbs.pku.edu.cn HTTPS 无查询参数的头像路径或图片路径，不跟随跳转，不使用登录凭据，不扫描站点，不访问第三方。网络请求可能失败，需登录、站外或未识别的链接将留空。可中断后再次运行，已成功的引用优先使用缓存。
4. 再运行 AvatarCheck.cmd 核对。若没有可识别的头像地址，补存功能不会推算地址，也不会抓取用户主页。若发现头像字段但值为编号、非标准路径或其他结构，需要按实际格式继续适配。若有 raw_unread 或 raw_read 为零，检查 data/raw 是否包含归档的 JSON 或 gzip 文件。数量为零只说明在扫描范围内没有匹配。
5. 运行 Check.cmd 离线验证整个迁移。查看 check-local.json 的 avatars 字段。核对 1B 缺件情况后，如决定接受 23 个旧链接缺失，在解压出的 POA 目录打开 PowerShell 并执行下方命令，保留 SSH 隧道访问范围。仅使用头像工具不会部署。已部署的旧版也需重跑部署才显示头像。

```powershell
py -3 -X utf8 -u start.py deploy --allow-partial
```

## 指标与来源

| 报告字段 | 含义 |
| --- | --- |
| distinct_source_ids | 能解析出来源 ID 的去重数量，含识别到的精华作者。与按发帖署名统计的 792 个 ID 口径可能不同 |
| distinct_references | 提取并能分配给文章的不同头像引用数。一个链接可能被多人使用 |
| matched_1b / embedded | 对上 1B 已存文件的引用数 / 直接内嵌在 1A 记录内的图像引用数 |
| cache / fetched_now | 此前补存的引用数 / 本次新补存的引用数 |
| distinct_images | 已匹配图片按 SHA-256 去重后的数量，可能包括原站默认图 |
| distinct_ids_with_image | 至少一篇文章能匹配图像的来源 ID 数，不代表每位用户都拥有独有头像 |
| posts_with_image / docs_with_image | 可以显示图像的主版帖子数 / 精华文档数 |
| ambiguous_items / unresolved_references | 候选冲突而跳过的文章数 / 已识别但尚无可用图像的去重引用数 |

保留原帖明确的头像字段。只在来源 ID 完全一致且候选唯一时才把头像沿用到该 ID 的其他文章，区分大小写。没有稳定 ID 的记录只能使用自身明确关联的图片。不会用昵称关联不同人，不会按用户名将历史身份绑定给新账号。默认使用署名首字作为缺图占位。列表、主题和精华页面的头像通过站内鉴权接口读取，浏览器不访问原站。后补的头像标有“头像后补”。即使来自 1A/1B，图片也只代表归档时的内容，不能证明它在发帖时的样子。

## 保存与局限

- 检查 1A 可见记录、关联的作者表、常见 JSONL 导出和 data/raw 中单文件解压后不超过 16 MiB 的 JSON、gzip JSON。核对 1B 的 assets.sqlite3，离线头像检查还可读 assets.jsonl。完整部署仍依赖 1B 原工具所需的 assets.sqlite3。仅按明确的头像字段取图，不从正文、签名档或照片猜测用户身份。
- 补存缓存默认在归档根目录同级的 outputs/poa-archive-avatars.sqlite3。按地址摘要索引，保存图片字节、内容摘要及 UTC 获取时间。保留原 1A、1B 和此缓存，另存到受控设备。原 1B Snapshot.cmd 不包括头像缓存。移动归档时须保留目录名和相对位置。旧站的头像更换后，本程序不会自动覆盖已有补存。
- 仅接受不超过 2 MiB、具有 PNG、JPEG、GIF 或 WebP 文件特征的图片，做格式特征检查和摘要校验，未做完整解码或转码。显示失败时保留文字。部署将已匹配的图片写入展示数据库，按内容去重，不额外上传原始作者表和头像 URL。请限制访问并尊重作者撤回请求。
- 已用模拟数据测试同名用户、冲突、隐藏楼层、独立 1B 对象、原始压缩记录、补存缓存、头像接口鉴权及增量使用。补图请求使用模拟响应，尚未接入实际 Windows 归档、原站或目标服务器，需按实际字段和报告确认覆盖率。

## 本机归档适配记录（2026-12-19）

- 本归档不含头像 URL 字段。帖子、精华、主题及原始页面里的 `author` 对象带数值 `avatarId`（未设置时为 null，共 178 个不同非空值，无同一 uid 冲突），另有 `frameUrl`。`avatars.py` 的 `hints()` 已增加适配：`avatarId`（1–10 位正整数）映射为 `https://bbs.pku.edu.cn/media/avatars/<avatarId>`，依据是归档的原站前端代码 `Aa=(e,t)=>e?`/media/avatars/${e}`:ka(t)`。离线检查：头像引用 178，可显示帖子 5,411、精华 2,651（共 8,062 篇）；1A/1B 归档内没有对应图片。
- 原站 `/media/avatars/<id>` 与 `/api/*` 匿名访问均返回 401「请先登录」（静态 `/v2/images/user/portrait-*.png` 可匿名访问），旧的 `/attach/avatar/` 路径已 404。AvatarBackup（`--fetch`）在第一个请求即 401 停止，`avatar-report.json` 记录 `http_401: 1`、`stopped_for_access_or_rate_limit: true`，补存 0 张。
- 因此部署后头像均显示署名首字占位；要得到真实头像图片，需要已登录 bbs.pku.edu.cn 的浏览器会话协助取图，并写入补存缓存 `outputs/poa-archive-avatars.sqlite3`（表 `saved(ref,hash,bytes,utc)`，`ref` 为头像 URL 的 SHA-256）。
