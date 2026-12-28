# 从两个 Git 提交生成交接简报

## 要去掉的人工步骤

上版双模型完成了原文对照和优先项复核，源文件由开发者读出并整理。现在需要让产品自行固定提交、找清单、取字段、计算变化、交接并验证。默认在新目录内完成，不访问日常工作区，不调用模型。需要团队判断的项目可在本机工作区后续显式选择成员。

## 参考依据

- [Alma 的工作区 Git 调用](https://github.com/yetone/alma/blob/ac4ba9ce3f6ff79a92f5eee43b6a134f855294dc/server-go/internal/workspaces/git.go#L51-L152)将参数、工作目录和超时分开。[Git 的全局选项](https://github.com/git/git/blob/b8df996a24bc06948c56486b388fbc1434fcb18b/git.c#L198-L211)及[对象读取](https://github.com/git/git/blob/b8df996a24bc06948c56486b388fbc1434fcb18b/builtin/cat-file.c#L141-L269)允许禁用缺失对象的延迟下载，按对象号直接读取原始内容。这里不使用文件转换、检出或安装。
- [Renovate 的 Python 清单](https://github.com/renovatebot/renovate/blob/857af4beb88221cf721311408619b74d8922eebe/lib/modules/manager/pep621/extract.ts#L17-L83)把 Python 要求与项目依赖分开。[npm 清单](https://github.com/renovatebot/renovate/blob/857af4beb88221cf721311408619b74d8922eebe/lib/modules/manager/npm/extract/index.ts#L46-L101)先解析包描述。Nivri 仅检查指定文件中支持的字段，不读用户配置、私有仓库认证或安装脚本。
- 直接使用 [PyPA packaging 的 Requirement](https://github.com/pypa/packaging/blob/219904a1428b96bf7031d11738dc45b42c241b2b/src/packaging/requirements.py#L137-L158)解析包名、条件和版本范围。禁止链接型依赖流入交付。仅判断声明差异，不能据此证明已安装、可兼容或运行成功。

## 先固定行为约束

1. 用户明确给出本地工作树根目录、旧提交和新提交。只接受 Git 提交的十六进制对象号或唯一前缀。禁止路径、分支表达式和命令参数。未提交改动、目录外文件、远程仓库、子模块和链接不参与。缺少 Git 支持时停止。
2. 仅检查根目录的 pyproject.toml 和 package.json，以及 ui/package.json。限制字节、字段和条数，不解释动态代码，不发送原始清单。标明项目版本、运行环境和直接运行依赖。保留文件、对象和字段的定位。声明多时简报显示数量及校验摘要，明细保留在本机。
3. 两个时间点的资料进入隔离的新项目，由自动分工入口产生零调用交接。输出包括逐字段变更、简报、来源清单和交付核对值。检查时重新从指定提交取材，比对独立保存的核对值与当前交付。不得沿用分支最新头部，不能覆盖旧目录或通过网页传本机路径。
4. 反例先覆盖旧版被未提交修改污染、相同声明重排、输入错误、链接、重复字段、超长材料、动态声明、远端引用、已有输出、版本替换与交付篡改。实际版本另做一份复核。

## 离线使用

在已安装冻结依赖的候选版目录内运行。下列括号参数请换成实际路径、提交号及核对值。需要支持 `--no-lazy-fetch` 的本机 Git。两次提交各自至少有一份支持的、声明可静态读取的清单。

```powershell
.venv/Scripts/python.exe -I -B -X utf8 nivri.py compare-releases <仓库根目录> <旧提交> <新提交> <尚不存在的目录>
.venv/Scripts/python.exe -I -B -X utf8 nivri.py check-releases <仓库根目录> <交付目录> --expect <首次输出的proof>
```

第一条命令会在目录落成前先核对一次。把首次输出的 `proof` 在目录外另存，核对时不要从待核对象重新计算代替。第二条命令加 `--open` 可在核对通过后打开本机工作区，默认端口 7316，可加 `--port` 指定。网页中展开“核对提交与清单”可查每份证据的完整提交号。后续在界面校正证据会改变当前有效性，原始导出仍只证明交接当时的版本。

- `brief.txt` 逐项对照原文，注明未决事项和零模型调用。两版按参数顺序排列，不推断时间先后或祖先关系。
- `declarations.txt` 逐条列出新增、移除和改动。`manifests.json` 保留受支持的字段、原文件字节数、Git 对象号和内容摘要，便于核查长清单。它们不含未选字段的正文。
- `personal.sqlite3` 是独立工作区。`handover.jsonl` 是交接时的私人备份，所含交付为简报。逐项声明和 Git 源仓库不随简报迁移。回查需要保留仓库、整个交付目录和外置核对值。核对范围截至原交付，不为后来工作背书。`receipt.json` 给出本次记录、交付和备份核对值。上述文件可能含内部包名，应当留在本机。

Python 直接使用 packaging 解析静态依赖，保留 extras 和条件，规范化包名与比较符顺序。Node 版本范围按字面保留，未执行包管理器。拒绝直接链接及无法表示的形式。当前不展开动态依赖、monorepo 子包、可选组和锁文件，不能用“零处变化”推断总体无变化。

## 复验

`tests/test_release_handover.py` 使用临时 Git 工作树，检查未提交修改、同名包、条件、链接、重复字段、校验失败、导出被替换和中途退出。浏览器由 `scripts/e2e_goal.py` 的固定样例核对提交号显示、窄屏换行和实际下载字节。日常安装、订阅和本人长期使用效果不在该结果内。
