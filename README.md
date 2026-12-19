# POA 历史资料迁移与建站指南

适用于 2026 年 12 月 16 日 POA 归档和 **POA-Deploy-Avatars.zip**。Windows 是归档机，目标为校园网内的 `ubuntu@10.129.241.110`，4 核、4 GB 内存。先在管理员电脑验收内部站，再做会员访问。部署包只含程序和说明，原始史料留在你的电脑。

## 1　先判定有没有备份完

2026 年 12 月 18 日 1B 报告已更新。站内 8,464 个地址已保存，23 个旧链接返回 404，另有 490 个站外地址。下文保留 1B 操作说明，编号 6493 已核验成功。当前版额外支持头像，请先读 README-avatar.md。

| 验收对象 | 本次基线 | 怎么判定 |
| --- | --- | --- |
| 1A 可见主版 | 3,571 主题、11,451 篇可见帖子 | 保留原 ID 和楼层，跳过 50 个不可见占位 |
| 1A 精华 | 5,370 份文档、791 个目录（含根） | 文档单列，避免重复计入主版。预览站未复刻完整目录树 |
| 1B 站内资源 | 7,405 正式附件、1,059 嵌图、23 旧链接 | 合计 8,487 个地址。全取回要求 saved=8487、pending=0、failed=0 |
| 站外 | 478 个外部地址及 12 个站外跳转 | excluded=490。仅保留引用，不下载 |
| 原文关联 | 8,977 个不同地址，13,435 次引用 | 每条引用能找到文章和 file_key。同内容可只存一份 |

1A 只覆盖当时可见内容。版面计数与索引差 2 个主题和 4 篇帖子，精华目录有 140 个序号未返回，两条主题存在回复计数差异。各项可能重叠。保留 1A 的 data/audit.json 和原始文件，若需进一步补齐，可请站务对照导出。即使 1B 全部成功，也不能由此断定已取得所有删除、隐藏或缺号内容。

## 2　准备 Windows 电脑

将新版工具解压到一个新的可写目录，例如 `C:\POA-tools`，应能看到 `C:\POA-tools\POA\start.py`。旧版 POA-Deploy.zip 没有读取本次独立的 assets.sqlite3，请勿混用。用 Windows PowerShell 执行以下命令，后续 Windows 步骤保持同一窗口。

```powershell
Set-Location 'C:\POA-tools\POA'
$work = Join-Path $env:USERPROFILE 'Documents\Codex\2026-12-16\new-chat'
$src = Join-Path $work 'poa-archive'
$out = Join-Path $work 'outputs'
$server = 'ubuntu@10.129.241.110'
$key = Join-Path $env:USERPROFILE '.ssh\id_ed25519'
Get-Command py,ssh,scp
py -3 -c "import sys,sqlite3; print(sys.version,sqlite3.sqlite_version)"
Test-Path $key
Test-Path "$src\data\database\poa.sqlite3"
Test-Path "$src\phase1b\assets.sqlite3"
Test-Path "$src\phase1b\objects"
Get-ChildItem $out -Filter 'POA*' | Select-Object Name,Length,LastWriteTime
```

四个 Test-Path 均应为 True。本机需 Python 3.9+ 和 Windows OpenSSH 客户端。没有 py 但装有 Python 3 时，可将 `py -3` 换成 `python`。可从 [Python 官方下载页](https://www.python.org/downloads/windows/) 安装。Node.js 24 仅供复核原采集程序生成的归档。原目录不动，换盘时只修改变量，路径含空格时保持引号。双击各 cmd 使用原来的默认目录。

## 3　查进度、保存独立副本

```powershell
.\Status.cmd "$src"
.\Snapshot.cmd "$src"
.\Check.cmd "$src"
Get-Content -Encoding UTF8 -Raw .\check-local.json
```

- **Status** 只读数据库。关注 saved、pending、failed、failures 和 last_utc。隔几分钟再看同一组字段，last_utc 为 UTC。大文件会暂时不更新。如果长时间停滞，确认原电脑上的 BBS 登录、下载页面与本地接收程序还在。工具不会启动采集，也不会读取登录凭证。
- **Snapshot** 以 SQLite 备份接口取一致快照，拷贝当时已成功的去重对象，逐个从 ZIP 回读并对照 SHA-256。默认写在归档根目录同级的 outputs 中，建议先留至少 8 GiB 空间。文件名含 partial 代表存在待处理或失败项，all-internal 代表站内清单都成功。它只包含 1B 数据库、对象和校验清单，不含 1A。保留 1A ZIP、两份 .sha256 和此次 1B ZIP。若已有原版 1B 成包且独立校验通过，可略过再次生成。不要使用 .part。
- **Check** 只在本地生成临时展示库、读取附件并核对哈希。确认本次运行成功，报告时间是刚刚更新的。应有 counts=[3571,11451,5370]、skipped_posts=50、mapped_refs=13435、unlinked_refs=0、verified_objects=phase1b.unique_files。unavailable_keys 通常等于 490 + pending + failed。verified_objects 统计不同内容，不要求等于 8,487。留意 missing_author、missing_stamp、missing_body 和 missing_title 中的异常数量。查看失败时以本次控制台报错为准。
- 如果目录仍在采集，Snapshot 和 Check 可能对应不同时间点。建议在任务停稳后重做最终快照。为固定版本，可把 1A ZIP 与 1B 快照分别解压至同一个全新空目录，让其直接包含 data 和 phase1b，同时将 $src 指向这个目录。不要覆盖正在下载的工作目录。切勿单独拷贝运行中的 SQLite 主文件而忽略 WAL。

**失败项怎么处理**　pending>0 表示还有未处理项，failed>0 表示至少有一项未通过。回到原 Windows 工作环境和已登录 BBS 的会话继续 1B，依据 assets.sqlite3 只补缺件。最近一次的特殊项是编号 6493 的 split-result-list-sprint-qual-m1.html，来源为[精华区原文](https://bbs.pku.edu.cn/highlights/1906110)。原标注 112,677 字节，首次响应大小相同，但被通用网页过滤器拦下。需用更新后的原接收程序重新核验，不能直接改成 ok。缺件长期不可用时保留原因，并明确标记部分备份。下载器与本部署工具分开，单独启动接收程序不会自动下载。

**复核并异地保存**　复制 1A、选定的 1B ZIP 及配套摘要到受控的另一块硬盘。下面函数分别对本机和第二份拷贝运行。例子选择指定文件，避免误选更晚的 partial 版本。

```powershell
function Confirm-PoaArchive([string]$ZipPath) {
    $expected = ((Get-Content -LiteralPath "$ZipPath.sha256" -Raw).Trim() -split '\s+')[0]
    $actual = (Get-FileHash -LiteralPath $ZipPath -Algorithm SHA256).Hash
    if ($actual -ne $expected) { throw "SHA-256 校验失败 $ZipPath" }
    Write-Output "通过 $ZipPath"
}
Confirm-PoaArchive "$out\POA-Phase1A-20261216.zip"
Get-ChildItem $out -Filter '*1B*.zip'
# 用上一步选定的实际 ZIP 文件名替换下一行示例
Confirm-PoaArchive "$out\POA-1B-all-internal-YYYYMMDD-HHMMSS.zip"
```

在新解压目录中再次运行 Check.cmd 指向新目录，验证可恢复性。若有原站采集包自带的 verify-archive.mjs 或 verify-phase1b.mjs，可在其所在目录用 `node --no-warnings verify-archive.mjs` 或 `node --no-warnings verify-phase1b.mjs` 复核。新版 Snapshot 快照使用自身的 SHA256SUMS 和 Check.cmd。摘要证明保存内容一致，无法证明源站当年提供了全部历史资料。

## 4　服务器预检

连上北大校园网或 VPN，只在本机 OpenSSH 提示中输入口令。首次连接通过服务器控制台或管理员核对 SSH 主机指纹。主机指纹发生变化时，查明原因后再继续。不要把私钥、口令或临时访问链接发给他人。

```powershell
Test-NetConnection 10.129.241.110 -Port 22
ssh -i "$key" -o IdentitiesOnly=yes $server
```

以下命令在登录后的 Ubuntu 终端执行。

```bash
whoami
python3 -c 'import sys,sqlite3; print(sys.version, sqlite3.sqlite_version)'
df -h "$HOME"
ss -ltn | grep ':18761 ' || true
systemctl --user is-system-running || true
exit
```

预期账户 ubuntu，Python 3.8+，可导入 sqlite3，SSH 允许本地端口转发。首次安装需确保 18761 没有被其他程序占用。给预览站建议预留 10 GiB 以上可用空间，以实际附件体积和版本数量为准。服务端会核对本次新增文件、展示库和 256 MiB 余量。4 核 4 GB 可先做单人试运行，未做多人负载测试。

## 5　部署、访问和增量更新

在 Windows 工具目录选择以下一种方式。**命令执行后会向服务器传输资料**，先确认该账号和目录适合存放协会内部资料。首次先做私有预览。

```powershell
# 站内清单全部取回时
.\Deploy.cmd "$src"

# 或者，只在接受缺件的情况下执行下行，先做内部预览
py -3 -X utf8 -u start.py deploy "$src" --allow-partial
```

两种方式都会核验源库和对象，校验失败不会靠 partial 跳过。只上传筛选后的展示库、站点代码和已核验有引用的附件。原始 HTML、账号凭据和完整快照不上传。对象按内容去重，远端复算后跳过已有相同文件。保持窗口打开，等“远端校验通过”和“站点就绪”两条提示。浏览器将通过 SSH 隧道访问本机随机端口，服务器仅监听 127.0.0.1:18761。不要开放这个端口。

关闭访问时在启动窗口按 Enter。下次使用 `Open.cmd`。若无用户级 systemd，关闭 SSH 后进程结束，数据仍保留。有用户级 systemd 时使用 poa-new-bbs.service，退出后是否继续运行取决于主机配置。浏览器临时凭证有效期 12 小时。补件后重跑 Check 和 Deploy，旧版已有而新版缺少的对象会触发保护。不要同时运行多个部署。

## 6　验收与回滚

| 检查 | 应看到的结果 |
| --- | --- |
| 初次访问且未发新帖 | 3,571 个主题、11,451 篇帖子、5,370 份精华。已有新帖时看导入日志核对历史数量 |
| 抽查新旧文章 | 选择 2006 年及近期各一篇，核对中文、署名、北京时间和楼层。原站从二楼起的主题不得重排 |
| 检索 | 搜“队记”和熟悉的作者 ID，检查精华及主版。纯文本预览不保留 HTML 排版 |
| 附件 | 主版和精华各下载一份图片或 PDF，与本机 Get-FileHash 比对。站外及缺件显示“待补”。不要直接运行历史附件 |
| 访问边界 | 不带临时凭证的新浏览器会话不可读取帖子或附件。仅静态页面可被加载 |
| 持久性 | 如需试发，使用明确的管理员测试帖，关闭隧道再 Open.cmd。测试帖会保留，本版没有删除界面 |

若新版本展示异常，先退出启动窗口，再执行 `Rollback.cmd`。需要上一版存在。此操作切换站点代码和历史展示库，保留新帖及附件。首次部署没有上一版；若校验不通过，保留原始备份和报错，修正后重新部署。中途断网先 Open.cmd 确认是否已经切换，再决定是否重传。

| 症状 | 优先检查 |
| --- | --- |
| 找不到库或表 | $src 应直接包含 data 和 phase1b，核对新版工具和 check-local.json 的 schema。不要手动修改源库或放宽数量校验 |
| 缺件、大小或哈希不符 | 用独立副本重新核验，检查文件是否齐全，补齐后重跑。不要删除原备份 |
| SSH 连接失败 | VPN、端口 22、用户名、主机指纹、密钥路径。手工 SSH 成功后若隧道失败，请管理员确认允许本地端口转发 |
| 提示地址占用 | 先关旧预览窗口，检查 ss 结果和用户服务，勿停其他人的进程 |
| 页面过期、服务不可达 | 重新运行 Open.cmd。服务器可查看 systemctl --user status poa-new-bbs.service 或 journalctl --user -u poa-new-bbs.service -n 50 |

## 7　新站备份和灾难恢复

原始 1A+1B 不能恢复建站后发的新帖。远端根目录是 `~/.local/share/poa-new-bbs/`，current 指向当前 rev-*，previous 指向上一版，objects 存放附件，live.db 存放新讨论。每次更新前和有新帖时每日做一次 live.db 备份，另存至受控的独立设备。下列示例在服务器以 ubuntu 执行。备份时暂停发帖以便核对数量。

```bash
umask 077
cd "$HOME/.local/share/poa-new-bbs" || exit 1
python3 - <<'PY'
import sqlite3, datetime, pathlib, hashlib
from contextlib import closing
p=pathlib.Path.home()/('poa-live-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.db')
with p.open('xb'): pass
with closing(sqlite3.connect('file:live.db?mode=ro',uri=True)) as a, closing(sqlite3.connect(p)) as b:
    a.backup(b)
    assert b.execute('pragma integrity_check').fetchone()==('ok',)
    print('rows',b.execute('select count(*) from live').fetchone()[0])
print(p,hashlib.sha256(p.read_bytes()).hexdigest())
PY
exit
```

在 Windows 的受控备份目录内，替换实际文件名后执行 `scp -i "$key" "ubuntu@10.129.241.110:poa-live-YYYYMMDD-HHMMSS.db" .` 并用 Get-FileHash 对照服务器打印的摘要。保存对应版本的程序、1A、1B、核验记录和新帖备份，不要将服务器签名 key 或 SSH 私钥放进共享包。

**恢复演练**　在隔离的测试机按同一版 1A 和 1B 重建历史站。脚本默认主机是正式地址，测试时须在独立副本中先改 start.py 的 TARGET，确认不会连接原机。上传已核验的新帖备份到测试机家目录。关闭所有预览 SSH 窗口，有用户服务时执行 `systemctl --user stop poa-new-bbs.service`，确认端口已释放。仅对刚建成、无新业务数据的测试站执行下列步骤。

```bash
cd "$HOME/.local/share/poa-new-bbs" || exit 1
# 修改为刚刚校验过的备份路径
backup="$HOME/poa-live-YYYYMMDD-HHMMSS.db"
test -s "$backup" && test -f live.db || exit 1
test ! -e live.db-wal && test ! -e live.db-shm && test ! -e live.db-journal || exit 1
python3 - "$backup" <<'PY'
import sqlite3,sys,pathlib
p=pathlib.Path(sys.argv[1]).resolve()
c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
assert c.execute('pragma integrity_check').fetchone()==('ok',)
print(c.execute('select count(*) from live').fetchone())
PY
test $? -eq 0 || exit 1
stamp=$(date +%Y%m%d-%H%M%S)
cp -p live.db "live.before-$stamp.db" && install -m 600 "$backup" "live.restore-$stamp" && mv "live.restore-$stamp" live.db
```

用对应测试副本的 Open.cmd 重启并核对新帖数、回复位置及附件哈希。恢复失败时停服并换回留存的 live.before 文件。实际灾难恢复时先冻结写入，再按演练通过的步骤切换，确保未覆盖任何未备份的新数据。

## 8　从预览站转为协会会员站

这套程序是单管理员预览站。仅支持管理员发帖和回复，历史作者为显示署名。没有会员登录、版主权限、精华完整目录、附件上传或内容审核。不要将当前 Python http.server 直接暴露给公网。若要让全协会使用，建议按以下顺序实施。

1. 先确定哪些主版、精华和附件可以迁移、哪些仅限会员。默认内部访问，核对含联系方式、个人成绩等的旧文，建立作者更正和撤回渠道。
2. 正式站可采用 Django + PostgreSQL，附件放私有存储，站点由生产级应用服务器和 HTTPS 反向代理提供访问。按管理员、版主、会员、访客划分权限。先做邀请注册和人工身份核验，禁止按同名自动绑定历史署名。
3. 在测试库导入主题、可见帖子、精华目录和文档，保留 (来源, 类型, 原 ID) 唯一键。先入文再关联回复，缺失父帖保留原 ID，精华与主版分开。用 attachment_refs 的 owner_type、owner_id、ord 关联 file_key，再匹配 1B assets 的 sha，按哈希存储。为每次引用保存独立文件名和权限，下载时校验原文访问权。禁止执行旧 HTML 或附件。
4. 如预览期间已发帖，另导入 live.db 的 new- 标识和回复关系；将这些标识保留为独立来源。以相同输入运行两次，确保重复导入不会新增重复文章和对象。对照第 6 节数量，逐项验证未登录、普通会员、版主和管理员的权限。
5. 切换前暂停预览站写入，补齐快照之后的新增、编辑、隐藏记录并逐条核对，再导入最后一次 live.db 备份。当前工具固定在 12 月 16 日的基线，不能自动拉取 BBS 后续增量。由协会负责人确认再开放会员访问。保留旧站只读副本。出现异常先冻结新站写入，导出切换后新增数据，再恢复旧入口。
6. 设定每日数据库备份、附件增量备份、每月恢复演练和空间告警。将至少一份加密副本放在独立设备，指定值班管理员和交接流程。

## 交付边界和参考

本工具基于原 POA-Deploy.zip 修改。使用与该快照等量的模拟记录、37 份去重测试对象在 Linux 临时目录测试了归档快照、缺件拦截、哈希损坏拒绝、导入、访问控制、检索、附件下载、新帖保留、重连、二次更新和回滚。测试通过本机进程管道和回环 HTTP 完成。未接入你的 Windows 实库、VPN 或目标主机，未执行真实部署；Windows 启动器、SSH、systemd 和浏览器界面需现场验收。

参考文档：[OpenSSH 的本地端口转发](https://man.openbsd.org/ssh.1#L) · [Python SQLite 备份接口](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup) · [Python HTTP 服务器适用范围](https://docs.python.org/3/library/http.server.html)。
