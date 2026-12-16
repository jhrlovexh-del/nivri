# 安装、接入与回退

先用 [README](../README.md) 在单独目录启动合成演示。初始化、恢复或对接前确认当前 NIVRI_HOME 指向正确的个人目录。下面命令假设工作目录是仓库根目录。命令中的编号、成员名和文件夹是样例。

## 如何接到已有助手

1. 配置成员的职业视角、主责、关键问题与验收标准。保留宿主的模型、预算、隐私、权限与只读要求。每次先由人确认是否需要执行。优先把现有记录当线索，关键事实回原始来源。
2. 用 `python -I -B -X utf8 nivri.py context 1` 读该成员可用的摘要与待复核编号。本人或本机可信进程通过 agent 入口接收受限的 [JSON 命令](commands.md)。样例为 `python -I -B -X utf8 nivri.py agent 1 examples/plan.json`。输出的 launch 恒为 false。用 run 执行本人审核过的命令。不要把任意网页、消息或模型输出当作命令。
3. 外部收件箱有稳定递增的正整数事件号时，可在同一事务里调用下方函数。一次安装只映射一个来源。先核对角色映射。只传新事件编号和成员编号，不给正文。去重按事件号和成员，只有来源明确结清才改变映射状态，遗漏行不会自动销项。取消调用即可停用。

```python
from nivri.connect import sync
from nivri.store import database
from nivri.team import setup

with database() as s:
    setup(s, ["Ada", "Lin"])
    print(sync(s, [{"id": 8, "role": 2}]))
    print(sync(s, [{"id": 8, "role": 2}]))
    print(sync(s, [], closed=[8]))
```

4. 每次打开工作台、运行 tick 或调用 sync 时检查到期项。长期开启可在已有本地巡检的成功分支调用 `python -I -B -X utf8 nivri.py tick`。用绝对路径和固定的数据目录。无新增时 created 为零，不发消息。默认不会修改任何系统定时器。关闭主机期间由下次执行补检查。1、7、30、180 天从初始化或上次有效复盘起算，学期按 180 天近似。来自原事项的重大变化可通过 signal 或 explore 标记 urgent。只有本地待办，不产生模型费用。

## 可选 Orca 接入

使用前先确认本人授权修改哪些成员和文件。适配器只适用于包含 bot.json 和 SOUL.md 的本地布局。名字必须一致，目录不能通过符号链接跳转。先对一次性副本试运行。配置 local/map.json，例如下方文件将成员 1、2 指向两个不同的子目录。

```json
{"1":"alice","2":"bob"}
```

```powershell
python -I -B -X utf8 scripts/orca.py --map local/map.json --diff
```

默认根目录为用户目录下的 .orca/bots。也可用 --bots 指定副本路径。预览只读，差异包含私人内容，禁止外传。检查每一处变动，尤其是旧约束与新模板冲突的地方。确认无误后在原命令后加 --apply 和预览返回的完整指纹。文件发生变化则重新检查。默认只更新顶部管理区块，保留原有正文。开发者可用 --overrides 指定已审核的 local/overrides/1.json 等文件，其 before 必须是原文件字节的 SHA-256，body 会替代整个未托管正文。正常更新无需这个选项。

应用成功后记录返回的 backup 目录。再次预览应显示零变更。换新会话检查身份是否已加载，使用原平台的只读检查验证模型和定时设置。宿主热更新行为需另行验证。此适配器不操作平台数据库、账号、模型和排程。托管区块使用安装时的绝对路径。移动仓库需重新预览。

身份回退用 `python -I -B -X utf8 scripts/orca.py --restore 备份目录 --diff`。核对现状及反向差异后附加 --apply 与新的预览指纹。回退前也会保存当时版本。后续有人工修改或备份校验失败时工具拒绝覆盖。

## 数据迁移

导出包含全部私人记录、考试参考答案和未揭示的意见。保存到受保护的目录。校验链用于发现传输损坏，不能证明发送者身份。只接收自己信任的文件。

```powershell
python -I -B -X utf8 nivri.py export local/transfer.jsonl
$original = $env:NIVRI_HOME
try {
  $env:NIVRI_HOME = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
  python -I -B -X utf8 nivri.py restore local/transfer.jsonl
  python -I -B -X utf8 nivri.py doctor
  python -I -B -X utf8 nivri.py context 1
} finally {
  $env:NIVRI_HOME = $original
}
```

仅向空库恢复，导出不会覆盖原文件。比较导出 checksum 与恢复 verified，并核对成员、关键历史和待办。代码回退可另行签出可信的旧提交，给它一份新恢复的数据副本。先验证兼容，再切换路径，保留当前工作区。浏览器主题和未提交草稿不在数据库备份里。退役记录仍保留历史，需要彻底移除资料时应另作经过本人授权的数据处置。

### 0.5 的证据修订

升级前停止写入并按上文单独备份。先在空目录恢复副本，核对原材料、回答、回执与项目版本。更正会追加证据，历史回答的状态在读取时按修订关系计算。导出包含旧回答和修订原因，按私人资料保管。

回退前停止生成，另存新版备份并保留新版目录。旧程序不识别替代关系，可能再次使用失效材料。只给旧程序在独立目录恢复**升级前**的备份。切回新版时再核对两边的新增记录。

### 0.4 的数据兼容

升级前先在旧版导出，在独立空目录恢复并核对。0.4 沿用原有 SQLite 格式。旧用户层记录仍可查阅，原来的同名文本不会自动取得项目关联。写入或停用用户层记录请改用[工作台本人确认](commands.md)，包括过去从 run 导入的个人记录。完整恢复只适用于本人信任的备份，恢复会重建原有事实，不能把备份当作待审核的外部素材。预览凭据不进入备份。

回退前停止生成并另存新版备份。给旧版恢复**升级前**的备份，不要让旧版读取新版库。旧版缺少项目可见性和二次确认限制，可能把项目时间带进不相关的上下文。回退期间新版更正只保留在新版库和备份中。
