# 换绑后核对当前团队

同一项目把审校解绑，模型中心仍有原来的两个模型。修复前，桌面端完成解绑后依旧显示旧团队的派工按钮。

[协作面板](../ui/src/Mission.tsx)保留项目编辑状态。工作区更新时，用当前项目的成员编号、档案编号、绑定编号和模型登记版本核对名单。名单变化即隐藏旧进度与预览，清除本次额度许可，向本机请求新名单。旧的额度答复迟到也不能让确认按钮重新生效。执行与复核资格仍由[后端](../nivri/missions.py)判断。

本机草稿、订阅草稿和本次选中的两个模型留在当前页面的内存里。切换来源或结束本次选择后仍按原规则清空临时模型。名单刷新不读取订阅目录、不查额度、不派工。若在另一页面完成换绑，请用顶部刷新按钮拉取最新工作区。

实现参考 [TanStack Query 在组件内保留观察者并更新选项](https://github.com/TanStack/query/blob/7e8f207e0ff5d28b6ee984a2941a075610001401/packages/react-query/src/useBaseQuery.ts#L95-L127)和 [React 丢弃过期答复的示例](https://github.com/reactjs/react.dev/blob/3d9862bce9612a3aefb110d6e1f623e907e8bce2/src/content/reference/react/useEffect.md#L908-L927)。没有新增依赖。

构建前端后运行 `python -X utf8 scripts/e2e_seat_refresh.py`。用临时库、合成成员及模拟订阅核对解绑、增绑、换绑、延迟回执、草稿保留和重复刷新。检查桌面、390 和 320 像素布局，拦截任何派工或接续请求。此检查不证明真实账号或模型可用。
