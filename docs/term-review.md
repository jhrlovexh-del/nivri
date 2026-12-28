# C2 · 按学期核对成果和下一步

用本人本地的 `nivri run request.json`。日期必须带时区，包含开始时刻，不含结束时刻。沿用原来的 180 天跟进提醒，学期清单单独按给定日期生成，不自动调整任务或能力等级。

## 先登记目标，或直接复盘既有学期

在开始前登记不重叠的真实学期和预定用途。一个目标对应一个项目和一种采用场景。`target` 是给本人回看的原目标，程序只核对相应项目和用途是否有独立采用记录。

```json
{"op":"term_plan","key":"spring","start":"2026-02-23T00:00:00+08:00","end":"2026-06-19T00:00:00+08:00","goals":[{"project":"sim","use":"course","target":"课程采纳仿真报告"},{"project":"sim","use":"research","target":"实验室复用仿真报告"}]}
```

以上为合成日历示例，需要替换成实际学期。未经事前登记的历史学期只能回看。直接用 `{"op":"term_review","key":"history","start":"2026-02-23T00:00:00+08:00","end":"2026-06-19T00:00:00+08:00"}` 读取，完成率留空，不补登记旧目标。

## 记录签收后的采用

沿用 `route_review`，指定负责成长规划的角色和当前项目版本，在原请求增加 `term_work`。以下仅为合成格式，内容摘要、项目号和角色须换用本人已有的实际记录。未加该字段的旧记录保留在清单里，不能推断独立采用。

```json
{"op":"route_review","key":"sim","role":5,"expected":33,"previous":0,"course":"used","course_basis":"课程实验第2节","research":"used","research_basis":"研究图3","engineering":"possible","engineering_basis":"尚待补齐边界测试","competition":"unsuitable","competition_basis":"已经截止","displaced":"压缩选修课预习","next_check":"核实实验室复用","term_work":{"source":"无线仿真","location":"归档A","sha256":"ab6ba1e8ce99df4d233e702fbc067d7adfb9dfe58acf26ca2bbaf8656af9c1cd","minutes":120,"log":"工时1","prior":0,"change":"","adopted":{"course":"课程签收行1","research":"课题接收行3"}}}
```

- `source` 是稳定的成果源编号，`location` 为证据位置编号，网址可变，不能用作这两项。`sha256` 是本人按实际成果内容提供的小写摘要。程序不读取个人文件，不请求网址，也无法验证本人申报的摘要是否属实。
- 内容一致只记一个成果。修订需变更项目版本，填 `prior` 指向上一版路线记录并在 `change` 说明增量。原版凭据失效不能支撑新修订。跨项目引用还要核对引用当时前版是否已退回。同项目正常换版可以经过退回实现。`previous` 仍指同项目的前一次路线核对号。
- `used` 表示报告了用途。`adopted` 为已被接收的用途分别填独立凭据定位。未被采用的用途不填。成果位置、工时行和采用回执跨项目也不能相互替代。明确否定或待定的文字不能作采用回执。同一学期内同一签收件可分次填报，只有用途一直是 `used` 且用途依据不变时才沿用先前回执。改为 `possible` 或 `unsuitable` 会撤回相应用途，恢复时须再提供采用依据。缺工时请将 `minutes` 和 `log` 均填 `null`。同一工时行不重复计入，补录增量要用另一行。

## 读出结果

已登记的学期用 `{"op":"term_review","key":"spring","expected":8}` 读取，`expected` 替换为计划号。学期末前不报完成率。

按记录时刻回看学期结束前的状态。`new_artifacts` 为当期新增，`revisions` 为有前版依据的修订，`adopted_uses` 按内容和用途去重。`items` 给出采用原件的记录号和字段、投入分钟、推迟的事项与下次复核。缺失工时保留 `known_minutes`，不把已知小计报告为全部投入。`completion` 只列已核采用数和期初目标数。缺件与不适合要分开，对应保留、缩减、停止或继续核对的建议，由本人决定。

[合成检查](../tests/test_term_review.py)覆盖跨学期、未采用、镜像网址、原件变化和本人入口。实际效果和本人能力仍需另验。
