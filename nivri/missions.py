"""Owner-started, bounded team runs with optional per-goal ChatGPT authorization."""

import secrets
import threading
import time

from . import (
    action_intent,
    blind_session,
    bpsk,
    brief_flow,
    brief_material,
    calculation_changes,
    calculation_lineage,
    check_application,
    check_trial,
    connections,
    document_trace,
    engine,
    failure_review,
    goal_routing,
    group_challenge,
    group_flow,
    group_grants,
    group_reuse,
    group_runtime,
    group_team,
    intent_memory,
    lab_flow,
    lab_lessons,
    library_transfer,
    mission_flow,
    profiles,
    project_purpose,
    provider,
    public_tool,
    section_planning,
    selection_data,
    selection_direct,
    selection_flow,
    selection_owner,
    selection_pairing,
    selection_panel,
    selection_plan,
    selection_recall,
    source_revisions,
    study_cards,
    table_direct,
    table_flow,
    table_methods,
    table_plan,
    task_models,
    team,
    terminal_delivery,
    writer_fit,
    writing_memory,
)
from .mission_flow import MAX_CALLS, MAX_SECONDS, Halt
from .roles import role_for
from .store import clean, database, digest, fields, integer, require

OPS = (
    *blind_session.OPS,
    *check_trial.OPS,
    *check_application.OPS,
    *group_grants.OPS,
    *library_transfer.OPS,
    calculation_changes.PREVIEW,
    *calculation_changes.WRITE,
    *selection_owner.OPS,
    *study_cards.OPS,
    source_revisions.DEFER,
    *source_revisions.READ,
    *source_revisions.WRITE,
    *intent_memory.OPS,
    "mission_route",
    "mission_start",
    "mission_stop",
    "mission_status",
    "mission_preview",
    "mission_resume",
    "mission_retract",
    "mission_forget_lesson",
    "mission_writer_memory",
    "mission_selection_memory",
)
REASONS = {
    **group_flow.REASONS,
    **group_team.REASONS,
    "writing_paused": "旧写作经验已暂停，不能再按这份分工继续。请重新核对目标。",
    "brief_stale": "交接所用项目或原件已变，旧版已停止使用。",
    "brief_mismatch": brief_flow.BAD,
    "brief_unverified": "引用或独立复核未通过。保留未决项，本次未交付。",
    "selection_mismatch": selection_flow.BAD,
    "selection_stale": selection_plan.STALE,
    "selection_memory": selection_recall.STALE,
    "calculation_stale": "原表有了更新或已经撤回，旧核算不能用作当前结果。",
    "calculation_mismatch": table_direct.ERROR,
    "superseded": "来源已更正。旧结论暂停使用，修订需重新复核。",
    "withdrawn": "证据已撤回，原结论已停止使用。",
    "incompatible": "新证据与原问题不兼容，已暂停旧结论。",
    "document_mismatch": document_trace.MISMATCH,
    "owner_hold": "本项目的意图判断要求暂缓，请先核对目标和相关例子。",
    "table_review": "复核人没有独立核对数据，已停止交付。",
    "table_mismatch": "表格、方法、计算结果或批准与当前版本不符，不能交付。",
    "lab_review": "复核者未能独立核对首末误码数或零点判决。已停止交付。",
    "lab_offline": "本机隔离执行器或指定镜像不可用。未在宿主机运行代码。",
    "lab_timeout": "隔离执行超时，未取得可核验的结果。请先检查本机容器状态。",
    "lab_client": "本机 Docker 客户端不可用。未运行候选代码。",
    "lab_outlier": "观测偏离预设的统计范围，保留原记录，不更换种子重试。",
    "unresolved": "有请求未取得回执。为防止重发，暂停接续。",
    "lab_mismatch": "项目记录、输入或交付版本不相符，不能交付。",
    "cancelled": "已停止接收，不再安排新步骤。",
    "interrupted": "运行已中断。保留已收回件，不自动重发。",
    "stale": "项目、成员或本机模型绑定已变化，本次未交付。",
    "deadline": "达到本次时限，已停止。",
    "budget": "剩余次数不足以完成本轮并复核，已停止。",
    "bad_plan": "模型未能生成可执行的分工或依赖关系。",
    "bad_review": "复核没有提供可核对的判断和行号。",
    "section_failed": "栏目正文未通过本机检查。已保留回件和退回原因，没有交付残稿。",
    "section_review": "复核人未逐栏提供可核对的独立意见，已停止交付。",
    "uncertain": "复核人无法判断，保留原稿供查看。",
    "rejected": "返工后仍有未解决的问题，已保留各版原稿。",
    "stalled": "返工重复了旧稿，已停止。",
    "truncated": "本机模型输出被截断，未据此交付。",
    "internal": "本机运行中断，请核对已记录的步骤。",
}


def roster(s, p, config, *, subscribed=False):
    seats = []
    for number, m in team.members(s).items():
        route = profiles.route(s, m)
        if (
            route["mode"] != "model"
            or route.get("project") != p["key"]
            or route.get("project_id") != p["id"]
        ):
            continue
        app = route["target"].get("provider")
        if "host" in route["target"] or (app and not (subscribed and app == "codex")):
            continue
        try:
            model, stamp = engine.resolve_member(s, m, p, config, {}, interactive=bool(app))
        except ValueError:
            continue
        if not isinstance(model, provider.LocalModel) and not (
            isinstance(model, connections.AppModel) and model.provider == "codex"
        ):
            continue
        seats.append(
            dict(
                role=number,
                member=m["id"],
                name=m["name"],
                binding=stamp["binding_id"],
                revision=stamp["model_revision"],
                specialty=role_for(m["lens"]).title,
                lens=m["lens"],
                **(dict(tokens=0, timeout=model.timeout) if app else {}),
                **model.info(),
            )
        )
    return seats


def _account(seat):
    return connections.AppModel(**{k: seat[k] for k in ("provider", "account", "model")})


def choose(p, seats):
    if p["mode"] == "core":
        return None
    excluded = {p["owner"], *p["contributors"]}
    options = []
    for reviewer in seats:
        if reviewer["role"] in excluded:
            continue
        crew = [
            a
            for a in seats
            if (a.get("provider") or reviewer.get("provider") or a["port"] != reviewer["port"])
            and a["model"].casefold() != reviewer["model"].casefold()
        ]
        if crew:
            lead = max(crew, key=lambda a: (a["role"] == p["owner"], a["tokens"], -a["role"]))
            options.append((lead, reviewer, crew))
    return max(
        options,
        key=lambda x: (x[0]["role"] == p["owner"], len(x[2]), x[1]["lens"] == 4, x[1]["role"]),
        default=None,
    )


def _guard_goals(s, p, run):
    """A compiled task never supersedes an owner hold on the original instruction."""
    if "challenge" in run:
        intent_memory.guard(s, p, group_challenge.request(run))
    intent_memory.guard(s, p, run["goal"].strip())


def _view(s, run, active, p):
    key = str(run["id"])
    events = [dict(e, kind=e["action"]) for e in s.get("mission_event", key)]
    end = s.last("mission_end", key)
    status = end["status"] if end else ("running" if active == run["id"] else "interrupted")
    code = end.get("reason") if end else (None if status == "running" else "interrupted")
    resume_text = False
    artifact = None
    citation = None
    group_result = None
    reuse_state = {}
    table = run.get("delivery") == "table"
    selection = run.get("delivery") == "selection"
    brief = run.get("delivery") == "brief"
    developing = run.get("flow") in group_team.VERSIONS
    lab = run.get("delivery") in ("bpsk", "table", "selection", "brief") or developing
    selection_live = not selection or selection_plan.live(s, run)
    decisions = []
    if selection:
        events = selection_panel.visible(events)
    if brief or developing:
        events = brief_flow.visible(events)
    if status == "interrupted":
        if document_trace.unresolved(events):
            code = "unresolved"
        elif not writing_memory.live(s, run):
            code = "writing_paused"
        elif not selection_recall.live(s, run):
            code = "selection_memory"
        elif lab:
            try:
                _guard_goals(s, p, run)
            except ValueError:
                code = "owner_hold"
        elif not lab and run.get("flow") == document_trace.VERSION and not run.get("subscription"):
            try:
                document_trace.resumable(s, run, choose)
            except document_trace.ERRORS:
                code = "document_mismatch"
            else:
                try:
                    intent_memory.guard(s, p, run["goal"])
                    resume_text = True
                except ValueError:
                    code = "owner_hold"
    if run.get("delivery") == group_flow.KIND:
        try:
            visible = p["id"] == run["project_id"] or (
                end and end["status"] == "delivered" and group_reuse.in_scope(s, p, run)
            )
            if (
                not visible
                or not group_reuse.live(s, run)
                or (not end and not group_challenge.available(s, run, starting=True))
            ):
                status, code = "superseded", "group_changed"
            elif end:
                artifact, group_result = group_flow.verify_result(s, run, end)
                if artifact and not group_runtime.supported(artifact["source"]):
                    status, code, artifact, group_result = "superseded", "group_runtime", None, None
                elif artifact and group_reuse.reusable_origin(run):
                    reuse_state = dict(reusable=group_reuse.enabled(s, run))
                elif artifact and "reuse" in run:
                    reuse_state = dict(reuse=run["reuse"])
            elif developing and status == "interrupted":
                group_challenge.historical(s, run)
                group_team.historical(s, run)
        except source_revisions.ERRORS:
            status, code, artifact = "blocked", "group_invalid", None
    elif brief:
        try:
            if status == "delivered":
                artifact = brief_flow.verified(s, run, end)
            if status in ("delivered", "interrupted") and not brief_material.live(s, run):
                status, code, artifact = "superseded", "brief_stale", None
            elif status == "interrupted":
                brief_flow.historical(s, run)
        except source_revisions.ERRORS:
            status, code, artifact = "blocked", "brief_mismatch", None
    elif run.get("delivery") == "calculation":
        if p["id"] != run["project_id"] or not source_revisions.live(s, run):
            status, code = "superseded", "calculation_stale"
        elif status == "delivered":
            try:
                artifact = table_direct.verified(s, run, end)
            except (ValueError, KeyError, TypeError, IndexError, ArithmeticError):
                status, code, artifact = "blocked", "calculation_mismatch", None
    elif selection and not selection_live:
        status, code = "superseded", "selection_stale"
    elif selection and status == "delivered":
        try:
            artifact = selection_flow.verified(s, run, end)
            decisions = selection_owner.log(s, run, artifact["seal"])
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, Halt):
            status, code, artifact = "blocked", "selection_mismatch", None
    elif lab and status == "delivered":
        try:
            artifact = (table_flow if table else lab_flow).verified(s, run, end)
            if table and run.get("citation"):
                citation = source_revisions.resolution(s, run)
                if citation["state"] != "current":
                    artifact = None
                    status, code = "superseded", citation["state"]
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, Halt):
            artifact = None
            status, code = "blocked", "table_mismatch" if table else "lab_mismatch"
    elif status == "delivered":
        try:
            artifact = document_trace.verified(s, run, end, choose)
        except document_trace.ERRORS:
            status, code = "blocked", "document_mismatch"
    if (
        calculation_lineage.reference(run)
        and p["id"] == run["project_id"]
        and p["mode"] != "core"
        and status in ("delivered", "superseded")
    ):
        try:
            if status == "superseded":
                calculation_changes.verified(s, run)
            citation = calculation_changes.resolution(s, run)
        except source_revisions.ERRORS:
            status, artifact, decisions = "blocked", None, []
            code = "selection_mismatch" if selection else "calculation_mismatch"
    return dict(
        id=run["id"],
        goal=run["goal"],
        closed=end is not None,
        status=status,
        reason=REASONS.get(code, engine.ERRORS.get(code, "")),
        code=code,
        diagnosis=failure_review.describe(s, run, end, code, choose)
        if status in ("blocked", "interrupted")
        else None,
        at=run["at"],
        events=events,
        artifact=artifact,
        citation=citation,
        decisions=decisions,
        selection=selection_flow.explain(run, artifact, s) if selection and artifact else None,
        **({"group_result": group_result} if group_result else {}),
        **reuse_state,
        pairing=selection_pairing.report(run, events, artifact, status) if selection else None,
        limit=run["limit"],
        old=run["project_id"] != p["id"],
        lead=run["lead"],
        reviewer=run["reviewer"],
        calls=sum(e["kind"] == "request" for e in events),
        reworks=sum(
            e["kind"] in ("return", "selection_return", "brief_return", "group_return") for e in events
        ),
        seconds=end.get("seconds") if end else None,
        subscription=run.get("subscription", False),
        delivery=run.get("delivery", "text"),
        sharing=bool(table and artifact and artifact["recipes"] and table_methods.available(s, run)),
        teaches=bool(
            artifact
            and lab_lessons.available(s, run)
            and run.get("flow") == lab_flow.VERSION
            and lab_lessons.extract(s, run, artifact)
        ),
        learned_from=run.get("lesson", {}).get("origin"),
        resumable=bool(
            (
                resume_text
                or lab
                and run.get("flow")
                in (
                    lab_flow.VERSION,
                    table_plan.VERSION,
                    selection_data.VERSION,
                    brief_material.VERSION,
                    *group_team.VERSIONS,
                )
            )
            and selection_live
            and not run.get("subscription")
            and status == "interrupted"
            and code not in ("unresolved", "owner_hold", "writing_paused", "selection_memory")
            and not active
            and (not table or not table_methods.stopped(s, run["id"]) and source_revisions.live(s, run))
            and (not run.get("lesson") or not s.last("lab_stop", str(run["lesson"]["origin"])))
            and run["project_id"] == p["id"]
            and (not events or events[-1]["kind"] != "request")
        ),
    )


class Run:
    def __init__(self, board, path, p, seats, team_choice, goal, limit):
        self.board = board
        self.path = path
        self.p = p
        self.seats = seats
        self.lead, self.reviewer, self.crew = team_choice
        self.subscribed = any(x.get("provider") for x in seats)
        self.model_pair = None
        self.writer_fit = None
        self.goal = goal
        self.limit = limit
        self.started = time.monotonic()
        self.lock = threading.RLock()
        self.controls = set()
        self.cancel = threading.Event()
        self.calls = 0
        self.number = 0
        self.lab = None
        self.prefix = None
        self.cursor = 0
        self.displaced = False
        self.committed = False

    def stop(self):
        self.cancel.set()
        with self.lock:
            for control in self.controls:
                control.stop()

    def reserve(self, n):
        if self.cancel.is_set():
            raise Halt("cancelled")
        if time.monotonic() - self.started >= MAX_SECONDS:
            raise Halt("deadline")
        if self.calls + n > self.limit:
            raise Halt("budget")

    def current_roster(self, s, p):
        local = roster(
            s, p, self.board.runtime.config, subscribed=self.subscribed and self.model_pair is None
        )
        if self.model_pair is None:
            return local
        try:
            return task_models.apply(s, local, choose(p, local), self.model_pair)
        except ValueError:
            raise Halt("stale") from None

    def check(self, s):
        self.reserve(0)
        self.check_position(s)
        p = s.last("project", self.p["key"])
        latest = s.last("mission", self.p["key"])
        if latest and latest.get("delivery") == "selection" and not selection_plan.live(s, latest):
            raise Halt("selection_stale")
        if latest and not selection_recall.live(s, latest):
            raise Halt("selection_memory")
        if (
            self.lab
            and self.lab["delivery"] == group_flow.KIND
            and (
                latest != self.lab
                or not source_revisions.live(s, self.lab)
                or not group_challenge.available(s, self.lab, starting=True)
            )
        ):
            raise Halt("group_changed")
        if (
            self.lab
            and self.lab["delivery"] == "brief"
            and (latest != self.lab or not brief_material.live(s, self.lab))
        ):
            raise Halt("brief_stale")
        if (
            not p
            or p["id"] != self.p["id"]
            or not latest
            or latest["id"] != self.number
            or not writing_memory.live(s, latest)
            or (
                self.lab
                and self.lab.get("methods")
                and (
                    self.lab["methods"] != latest.get("methods")
                    or not table_methods.still_current(s, latest, table_flow.verified)
                )
            )
            or (
                self.lab
                and self.lab.get("citation")
                and (
                    not source_revisions.live(s, self.lab)
                    or latest.get("citation") != self.lab["citation"]
                )
            )
            or (
                latest.get("lesson")
                and (stop := s.last("lab_stop", str(latest["lesson"]["origin"])))
                and stop.get("trial") != self.number
            )
            or s.last("mission_end", str(self.number))
            or self.current_roster(s, p) != self.seats
            or latest.get("model_pair") != self.model_pair
            or latest.get("writer_fit") != self.writer_fit
            or (self.writer_fit and writer_fit.prepare(s, self.crew)[1] != self.writer_fit)
        ):
            raise Halt("stale")
        try:
            _guard_goals(s, p, latest)
            if self.subscribed:
                action_intent.external_guard(self.goal)
        except ValueError:
            raise Halt("owner_hold") from None
        if self.subscribed:
            try:
                engine.check_external_budget(s, p["key"])
            except ValueError:
                raise Halt("stale") from None

    def before_send(self):
        with self.lock, database(self.path) as s:
            self.check(s)

    def check_position(self, s):
        prior = s.last("mission_event", str(self.number))
        if (prior["id"] if prior else 0) != self.cursor:
            self.displaced = True
            raise Halt("stale")

    def checked_elapsed(self):
        self.reserve(0)
        return round(time.monotonic() - self.started, 2)

    def event(self, kind, **payload):
        closed = False
        with self.lock, database(self.path) as s:
            self.check(s)
            prior = s.last("mission_event", str(self.number))
            if not self.lab or self.lab["delivery"] in ("brief", group_flow.KIND):
                payload["link"] = document_trace.link(self.number, prior, kind, payload)
            if kind == "lesson_rejected":
                require(self.lab and self.lab["lesson"]["origin"] == payload["origin"], "反例来源不符")
                s.put("lab_stop", str(payload["origin"]), reason="failed", trial=self.number)
            number = s.put("mission_event", str(self.number), action=kind, **payload)["id"]
            self.cursor = number
            if kind == "response" and payload.get("stage") in terminal_delivery.STAGES.values():
                closed = terminal_delivery.attempt(
                    s, s.by_id("mission", self.number), self.cursor, choose, self.checked_elapsed
                )
        # Publish the flag only after the outer transaction completed.
        if closed:
            self.committed = True
        return number

    def call(
        self,
        who,
        stage,
        instruction,
        materials,
        *,
        tokens,
        parents=None,
        part=0,
        schema=None,
        assignment=None,
    ):
        remote = who.get("provider") == "codex"
        if remote:
            if not self.subscribed:
                raise Halt("stale")
            target = _account(who)
            control = connections.subscription(target, self.before_send)
        else:
            target = provider.LocalModel(**{k: who[k] for k in ("model", "port", "tokens", "timeout")})
            control = provider.Control(target)
        body = mission_flow.prompt(
            target.model,
            None if remote else target.tokens,
            remote,
            stage,
            instruction,
            self.goal,
            materials,
            tokens,
            schema,
            assignment,
        )
        with self.lock:
            self.reserve(1)
            request = self.event(
                "request",
                stage=stage,
                role=who["role"],
                name=who["name"],
                model=target.model,
                max_tokens=body["max_tokens"],
                part=part,
                parents=parents or [],
                request_hash=digest(body),
                provider=who.get("provider", "local"),
            )
            self.calls += 1
            self.controls.add(control)
        start = time.monotonic()
        timer = None
        try:
            if self.cancel.is_set():
                raise Halt("cancelled")
            if remote:
                timer = threading.Timer(target.timeout, control.stop)
                timer.daemon = True
                timer.start()
                reply = connections.infer(body, control)
                if control.stopped.is_set():
                    raise Halt("app_timeout")
            else:
                reply = self.board.runtime.infer(body, control)
            if reply.get("reported_model") != target.model:
                raise Halt("wrong_model")
            limited = (
                not remote
                and (
                    (
                        getattr(self, "planning", None) in section_planning.LIMITED
                        and stage in ("执行", "局部返工", "复核")
                    )
                    or (self.lab and self.lab["delivery"] in ("brief", group_flow.KIND))
                )
                and reply.get("finish") == "length"
            )
            if reply.get("finish") != "stop" and not limited:
                raise Halt("truncated")
            value = reply.get("text")
            if not isinstance(value, str) or not value.strip() or len(value) > 8000:
                raise Halt("invalid_reply")
            clean(value)
            receipt = dict(
                text=value.strip(),
                request=request,
                stage=stage,
                role=who["role"],
                name=who["name"],
                part=part,
                model=target.model,
                seconds=round(time.monotonic() - start, 3),
                **{k: reply[k] for k in ("prompt_tokens", "completion_tokens") if k in reply},
            )
            if limited:
                # An acknowledged local request is spent. Never persist a prefix as a draft.
                receipt.update(text="", finish="length")
            number = self.event("response", **receipt)
            if self.committed:
                raise terminal_delivery.Committed
            return dict(receipt, id=number)
        except provider.ProviderError as exc:
            raise Halt(str(exc) if str(exc) in engine.ERRORS else "unavailable") from None
        finally:
            if timer:
                timer.cancel()
            with self.lock:
                self.controls.discard(control)

    def execute(self):
        artifact = None
        code = None
        timer = threading.Timer(MAX_SECONDS, self.stop)
        timer.daemon = True
        timer.start()
        try:
            if self.lab:
                with database(self.path) as s:
                    self.check(s)
                    events = list(s.get("mission_event", str(self.number)))
                self.calls = sum(e["action"] == "request" for e in events)
                flow = {
                    "table": table_flow,
                    "selection": selection_flow,
                    "bpsk": lab_flow,
                    "brief": brief_flow,
                    group_flow.KIND: group_team,
                }[self.lab["delivery"]]
                artifact, _ = flow.execute(lab_flow.Session(self.lab, events, self))
            elif self.prefix is not None:
                with database(self.path) as s:
                    self.check(s)
                    current = s.by_id("mission", self.number)
                    events, assigned = document_trace.resumable(s, current, choose)
                    require(digest([current, events]) == self.prefix, "中断记录已变化")
                self.calls = sum(e["action"] == "request" for e in events)
                artifact = document_trace.play(current, events, assigned, self)
            else:
                artifact = mission_flow.run(self)
        except terminal_delivery.Committed:
            self.board.finish(self)
            return
        except Halt as exc:
            code = str(exc)
        except (ValueError, KeyError, TypeError, IndexError, ArithmeticError):
            code = (
                (
                    {
                        "table": "table_mismatch",
                        "selection": "selection_mismatch",
                        "brief": "brief_mismatch",
                        group_flow.KIND: "group_invalid",
                    }.get(self.lab.get("delivery"), "lab_mismatch")
                )
                if self.lab
                else "internal"
            )
        except Exception:
            code = "internal"
        finally:
            timer.cancel()
        try:
            with self.lock, database(self.path) as s:
                try:
                    self.check(s)
                except Halt as exc:
                    code = str(exc)
                seconds = time.monotonic() - self.started
                if seconds >= MAX_SECONDS:
                    code = "deadline"
                if not code and not self.lab:
                    try:
                        artifact = document_trace.certify(
                            s, s.by_id("mission", self.number), choose, artifact
                        )
                    except document_trace.ERRORS:
                        code = "document_mismatch"
                if not code and self.lab and self.lab["delivery"] == "brief":
                    try:
                        artifact = brief_flow.certify(s, self.lab, artifact)
                    except source_revisions.ERRORS:
                        code = "brief_mismatch"
                if not code and self.lab and self.lab["delivery"] == group_flow.KIND:
                    try:
                        artifact = group_team.certify(s, self.lab, artifact)
                        code = artifact["reason"]
                    except source_revisions.ERRORS:
                        code = "group_invalid"
                if not self.displaced and not s.last("mission_end", str(self.number)):
                    s.put(
                        "mission_end",
                        str(self.number),
                        status="blocked" if code else "delivered",
                        reason=code,
                        artifact=None if code else artifact,
                        seconds=round(seconds, 2),
                    )
        finally:
            self.board.finish(self)


class Missions:
    """The web owner controls one bounded autonomous run, not a remote agent account."""

    def __init__(self, runtime, *, directory=None, registered=()):
        self.runtime = runtime
        self.directory = directory
        self.registered = tuple(registered)
        self.library_preview = None
        self.lock = threading.Lock()
        self.active = None
        self.thread = None
        self.grant = None
        self.preview_number = 0
        self.intents = intent_memory.Guide()

    def finish(self, run):
        with self.lock, self.runtime.slot:
            if self.active is run:
                self.active = None
                self.runtime.mission_busy = False

    def close(self):
        with self.lock:
            if self.active:
                self.active.stop()
            thread = self.thread
        if thread and thread.is_alive():
            thread.join(timeout=5)

    def command(self, path, cmd):
        clean(cmd)
        fields(cmd, "key")
        base = {"op", "key", "expected"}
        op = cmd["op"]
        if op in {"mission_start", "mission_preview"} and "delivery" not in cmd:
            intent = action_intent.inspect(cmd.get("goal"))
            require(intent.kind == "specified", intent.reason)
        with self.lock:
            if op == "mission_preview":
                self.grant = None
                self.preview_number += 1
                preview_number = self.preview_number
            if op == "mission_stop":
                require(
                    set(cmd) == base | {"run"}
                    and self.active
                    and self.active.p["key"] == cmd["key"]
                    and self.active.p["id"] == integer(cmd["expected"], 1)
                    and self.active.number == integer(cmd["run"], 1),
                    "本次任务已结束或不属于所选项目",
                )
                self.active.stop()
                return dict(stopping=True)
            with self.runtime.slot:
                if op in check_trial.OPS:
                    return check_trial.command(path, self, cmd, base)
                out = self._command(path, cmd, op, base)
                catalog = self.directory
        if op == "mission_preview":
            models, fingerprint, scope = out
            result = connections.check_subscription(models)
            with self.lock:
                require(preview_number == self.preview_number, "已重新检查，请使用最新范围。")
                if "model_pair" in cmd:
                    require(self.directory is catalog, "模型目录已更换，请重新选择。")
                    task_models.select(catalog, cmd["model_pair"])
                permit = secrets.token_hex(24)
                self.grant = (fingerprint, permit, time.monotonic())
            return dict(**result, permit=permit, **({"public_scope": scope} if scope else {}))
        return out

    def _command(self, path, cmd, op, base):
        with database(path) as s:
            p = s.last("project", cmd["key"])
            require(p and p["id"] == integer(cmd["expected"], 1), "项目已更新，请刷新")
            if op in source_revisions.READ:
                return source_revisions.read(s, p, cmd, base)
            if op in group_grants.OPS:
                return group_grants.action(s, p, self, cmd, base)
            if op in library_transfer.OPS:
                return library_transfer.action(s, path, p, self, cmd, base)
            if op == calculation_changes.PREVIEW:
                return calculation_changes.preview(s, p, cmd, base)
            if op in study_cards.OPS:
                return study_cards.action(s, p, cmd, base)
            if op in blind_session.OPS:
                return blind_session.action(s, path, p, cmd, base, self)
            if op in check_application.OPS:
                return check_application.action(s, p, self, cmd, base)
            if op in selection_owner.OPS:
                return selection_owner.action(s, p, self, cmd, base)
            if op == source_revisions.DEFER:
                return source_revisions.defer(s, p, cmd, base)
            if op in intent_memory.OPS:
                result = self.intents.action(s, path, p, cmd, base)
                if op in ("mission_label", "mission_disable"):
                    self.grant = None
                    self.preview_number += 1
                return result
            if op in ("mission_start", "mission_preview") and "delivery" not in cmd:
                intent_memory.guard(s, p, cmd["goal"])
                require(
                    not goal_routing.directional(cmd["goal"]),
                    "先在本机自动分工中核对项目对象，未调用模型。",
                )
                require(not brief_material.required(cmd["goal"]), brief_material.UNBOUND)
            subscribed = "with_chatgpt" in cmd
            public = "public_samples" in cmd
            if public:
                require(
                    subscribed and op in ("mission_start", "mission_preview") and "delivery" not in cmd,
                    public_tool.BAD,
                )
                base = base | {"public_samples"}
            if subscribed:
                require(cmd["with_chatgpt"] is True, "请选择来源")
                if op in ("mission_start", "mission_preview"):
                    action_intent.external_guard(cmd.get("goal"))
                base = base | {"with_chatgpt"}
            pair = None
            if "model_pair" in cmd:
                require(
                    subscribed
                    and op in ("mission_status", "mission_preview", "mission_start")
                    and "delivery" not in cmd,
                    "本次模型选择只适用于订阅文稿和公开样例。",
                )
                pair = task_models.select(self.directory, cmd["model_pair"])
                base = base | {"model_pair"}
            seats = roster(s, p, self.runtime.config, subscribed=subscribed and pair is None)
            if pair is not None:
                seats = task_models.apply(s, seats, choose(p, seats), pair)
            chosen = choose(p, seats)
            apps = [a for a in seats if a.get("provider") == "codex"]
            if subscribed and (not apps or len({a["account"] for a in apps}) != 1):
                chosen = None
            prior = s.last("mission", p["key"])
            stamp = digest([p["id"], seats, prior and prior["id"], subscribed])
            if op in ("mission_writer_memory", "mission_selection_memory"):
                option = writing_memory if op == "mission_writer_memory" else selection_recall
                require(
                    not subscribed
                    and chosen
                    and not self.active
                    and not self.runtime.active
                    and not self.runtime.mission_busy,
                    option.STALE,
                )
                return option.preference(s, p, stamp, cmd, base, chosen, MAX_CALLS)
            automatic = op == "mission_start" and cmd.get("delivery") == "auto"
            assignment = None
            crosscheck = None
            if op in calculation_changes.WRITE:
                require(
                    not subscribed
                    and not self.active
                    and not self.runtime.active
                    and not self.runtime.mission_busy
                    and cmd.get("stamp") == stamp
                    and "limit" in cmd,
                    "请在本机空闲时核对项目状态，仅可做零调用的本机重算。",
                )
                return calculation_changes.apply(s, p, cmd, base)
            if op == "mission_route" or automatic:
                require(not subscribed, "自动分工只使用本机，不能沿用订阅。")
                cmd = goal_routing.authorize(s, p, stamp, cmd, base, chosen, MAX_CALLS)
                if op == "mission_route":
                    return cmd
                assignment = cmd.pop("writer_policy", None)
                crosscheck = cmd.pop("crosscheck", None)
                if cmd.get("delivery") == project_purpose.BATCH:
                    require(
                        not self.active and not self.runtime.active and not self.runtime.mission_busy,
                        "已有本机任务运行中",
                    )
                    return project_purpose.apply(s, p, cmd, base)
                if cmd.get("delivery") == group_flow.KIND and cmd["limit"] == 0:
                    require(
                        not self.active and not self.runtime.active and not self.runtime.mission_busy,
                        "已有本机任务运行中",
                    )
                    return group_flow.start(s, p, cmd)
                if cmd.get("delivery") == "calculation" or (
                    cmd.get("delivery") == "brief" and cmd["limit"] == 0
                ):
                    require(
                        not self.active and not self.runtime.active and not self.runtime.mission_busy,
                        "已有本机任务运行中",
                    )
                    return (brief_flow if cmd["delivery"] == "brief" else table_direct).start(s, p, cmd)
            transition = {}
            if op in source_revisions.WRITE:
                require(
                    not subscribed
                    and not self.active
                    and not self.runtime.mission_busy
                    and chosen
                    and cmd.get("stamp") == stamp,
                    "请在本机空闲时核对成员绑定和项目版本。",
                )
                cmd, transition = source_revisions.relaunch(s, p, cmd, base)
                op = cmd["op"]
            if op == "mission_status":
                require(set(cmd) in (base, base | {"run"}), "请核对记录")
                history = list(s.get("mission", p["key"]))
                selected = prior
                if "run" in cmd:
                    selected = s.by_id("mission", integer(cmd["run"], 1))
                    require(selected and selected["key"] == p["key"], "找不到本项目任务")
                active = self.active and self.active.number
                return dict(
                    stamp=stamp,
                    examining=bool(
                        isinstance(self.active, blind_session.Trial) and self.active.p["id"] == p["id"]
                    ),
                    corrections=source_revisions.alerts(s, p, history)
                    + calculation_changes.alerts(s, p, history),
                    project_updates=project_purpose.receipt(s, p, selected),
                    study_due=[
                        dict(run=item["run"], stage=item["stage"], kind=item["kind"])
                        for item in study_cards.summaries(s, p)
                        if item["phase"] == "due"
                    ],
                    enabled=bool(chosen),
                    can_compute=not subscribed and p["mode"] != "core",
                    busy=bool(active),
                    current=_view(s, selected, active, p) if selected else None,
                    seats=[{k: v for k, v in a.items() if k != "account"} for a in seats],
                    with_chatgpt=subscribed,
                    can_select_pair=self.directory is not None
                    and bool(
                        pair
                        or (chosen if not subscribed else choose(p, roster(s, p, self.runtime.config)))
                    ),
                    has_chatgpt=bool(apps)
                    if subscribed and not pair
                    else any(
                        a.get("provider") for a in roster(s, p, self.runtime.config, subscribed=True)
                    ),
                    lead=chosen[0]["role"] if chosen else None,
                    reviewer=chosen[1]["role"] if chosen else None,
                    limit=MAX_CALLS,
                    seconds=MAX_SECONDS,
                    history=[dict(id=r["id"], title=r["goal"][:50]) for r in reversed(history)],
                )
            if op == "mission_forget_lesson":
                require(
                    not subscribed
                    and not self.active
                    and not self.runtime.mission_busy
                    and set(cmd) == base | {"stamp", "run"}
                    and stamp == cmd["stamp"],
                    "请在本机空闲时刷新再停用。",
                )
                old = s.by_id("mission", integer(cmd["run"], 1))
                require(
                    old
                    and old["key"] == p["key"]
                    and old["project_id"] == p["id"]
                    and old.get("flow") == lab_flow.VERSION
                    and lab_lessons.available(s, old)
                    and lab_lessons.recover(s, old, lab_flow.verified),
                    "没有可停用的实验反例。",
                )
                s.put("lab_stop", str(old["id"]), reason="owner")
                return dict(stopped=True)
            if op == "mission_retract":
                require(
                    not subscribed
                    and not self.active
                    and not self.runtime.mission_busy
                    and set(cmd) == base | {"stamp", "run"}
                    and stamp == cmd["stamp"],
                    "请刷新后再停止分享。",
                )
                old = s.by_id("mission", integer(cmd["run"], 1))
                require(
                    old
                    and old["key"] == p["key"]
                    and (
                        (old["project_id"] == p["id"] and table_methods.available(s, old))
                        or (group_reuse.in_scope(s, p, old) and group_reuse.enabled(s, old))
                    ),
                    "本项目没有这份已分享的方法。",
                )
                end = s.last("mission_end", str(old["id"]))
                require(end and end["status"] == "delivered", "没有可停止分享的交付。")
                if group_reuse.origin(old):
                    group_reuse.recover(s, old, end)
                s.put("method_stop", str(old["id"]), project_id=p["id"])
                return dict(stopped=True)
            table = cmd.get("delivery") == "table"
            selection = cmd.get("delivery") == "selection"
            linked = (
                op == "mission_start"
                and selection
                and cmd.get("strategy") in ("linked", "screened", "witnessed")
            )
            if op == "mission_start" and selection and "strategy" in cmd and not linked:
                require(
                    not subscribed
                    and p["mode"] != "core"
                    and set(cmd)
                    == base | {"stamp", "goal", "delivery", "table", "option_ref", "strategy", "limit"}
                    and cmd["strategy"] == "calculation"
                    and stamp == cmd["stamp"],
                    "只能按当前项目和原始资料进行本机核算，请刷新。",
                )
                require(
                    not self.active and not self.runtime.active and not self.runtime.mission_busy,
                    "已有本机任务运行中",
                )
                return selection_direct.start(s, p, cmd, selection_flow.report)
            brief = cmd.get("delivery") == "brief"
            developing = public or cmd.get("delivery") == group_flow.KIND
            lab = cmd.get("delivery") == "bpsk" or table or selection or brief or developing
            if op == "mission_resume":
                require(
                    not subscribed
                    and set(cmd) == base | {"stamp", "run"}
                    and prior
                    and (
                        prior.get("delivery") in ("bpsk", "table", "selection", "brief")
                        or prior.get("flow") in group_team.VERSIONS
                        or prior.get("flow") == document_trace.VERSION
                    )
                    and prior.get("subscription") is False
                    and prior["id"] == integer(cmd["run"], 1)
                    and prior["project_id"] == p["id"]
                    and not s.last("mission_end", str(prior["id"])),
                    "只能接续本项目最近中断的本机任务",
                )
                developing = prior.get("flow") in group_team.VERSIONS
                lab = prior.get("delivery") in ("bpsk", "table", "selection", "brief") or developing
                brief = prior.get("delivery") == "brief"
                table = prior.get("delivery") == "table"
                selection = prior.get("delivery") == "selection"
            elif lab and not public:
                require(
                    not subscribed and op == "mission_start", "实验仅支持本机模型，不能沿用订阅授权"
                )
                base = base | {"delivery"}
                if developing:
                    require(automatic, "团队研发须使用当前目标和原始样例预览。")
                    base |= {"table", "citation", "previous_tool", "compiler"}
                    if "challenge" in cmd:
                        base |= {"challenge"}
                elif brief:
                    require(automatic, brief_material.UNBOUND)
                    base |= {"material"}
                elif selection:
                    base |= {"table", "option_ref"}
                    if linked:
                        base |= {"strategy"}
                elif table:
                    base |= {"table", "share"}
                    if "citation" in cmd:
                        base |= {"citation"}
                elif "without_lesson" in cmd:
                    require(cmd["without_lesson"] is True, "请确认是否跳过实验记忆。")
                    base |= {"without_lesson"}
            if subscribed and op == "mission_start":
                base = base | {"subscription_permit"}
            require(
                op == "mission_resume"
                or (
                    (op == "mission_start" or (op == "mission_preview" and subscribed))
                    and set(cmd) == base | {"stamp", "goal", "limit"}
                ),
                "只需给出目标和本次调用上限",
            )
            require(
                not self.active
                and not self.runtime.active
                and not getattr(self.runtime, "mission_busy", False),
                "已有本机任务运行中",
            )
            require(
                chosen and stamp == cmd["stamp"],
                "核对项目绑定。实施与复核需要不同成员和模型，请刷新。",
            )
            if op == "mission_resume":
                cmd = dict(cmd, goal=prior["goal"], limit=prior["limit"])
            fields(cmd, "goal")
            # Validate the experiment's scope without executing anything. A concrete
            # protocol still needs the same owner decision as every other workflow.
            experiment = (
                bpsk.protocol(cmd["goal"].strip())
                if lab and not (table or selection or brief or developing)
                else None
            )
            if lab or op == "mission_resume":
                _guard_goals(s, p, prior if op == "mission_resume" else cmd)
            limit = integer(cmd["limit"], 4 if developing else 5, MAX_CALLS)
            public_meta, scope = None, None
            if subscribed:
                engine.check_external_budget(s, p["key"])
                fingerprint = digest([str(path), stamp, cmd["goal"].strip(), limit])
                if public:
                    public_meta, scope = public_tool.prepare(
                        s, p, cmd["goal"].strip(), cmd["public_samples"], limit, chosen
                    )
                    apps = chosen[:2]
                    fingerprint = digest([fingerprint, public_meta])
                if op == "mission_preview":
                    return list(dict.fromkeys(_account(a) for a in apps)), fingerprint, scope
                grant = self.grant
                require(
                    grant
                    and grant[0] == fingerprint
                    and grant[1] == cmd["subscription_permit"]
                    and 0 <= time.monotonic() - grant[2] < 300,
                    "请重新核对发送范围和本次订阅上限",
                )
                self.grant = None
            run = Run(self, path, p, seats, chosen, cmd["goal"].strip(), limit)
            run.model_pair = pair
            metadata = {}
            if not lab and op == "mission_resume":
                require(not brief_material.required(run.goal), brief_material.UNBOUND)
                require(seats == document_trace.archived_seats(s, prior)[1], "成员或模型绑定已变化。")
                events, _ = document_trace.resumable(s, prior, choose)
                run.planning = prior.get("planning")
                run.writer_fit = prior.get("writer_fit")
                run.writer_hint = prior.get("writer_hint")
                run.number = prior["id"]
                run.prefix = digest([prior, events])
                run.cursor = events[-1]["id"] if events else 0
                # Count service time conservatively even when two earlier requests overlapped.
                run.started -= sum(e["seconds"] for e in events if e["action"] == "response")
                run.reserve(0)
            elif not lab:
                metadata = dict(delivery="text", flow=document_trace.VERSION)
                if not subscribed:
                    run.crew, run.writer_fit = writer_fit.prepare(s, run.crew)
                    if run.writer_fit:
                        metadata["writer_fit"] = run.writer_fit
                        stamp = digest([stamp, run.writer_fit])
                if pair:
                    metadata["model_pair"] = pair
                if automatic:
                    protocol = (
                        section_planning.BOUNDED
                        if section_planning.sections(run.goal)
                        else section_planning.VERSION
                    )
                    if assignment and assignment["enabled"]:
                        protocol = section_planning.TRANSFER
                        if assignment["hint"]:
                            metadata["writer_hint"] = run.writer_hint = assignment["hint"]
                    metadata["planning"] = run.planning = protocol
            if public:
                metadata = public_meta
                if pair:
                    metadata["model_pair"] = pair
            elif lab:
                local = lab_flow.roster(run.crew, run.reviewer)
                if developing:
                    if op == "mission_resume":
                        require(
                            source_revisions.live(s, prior)
                            and group_challenge.available(s, prior, starting=True),
                            group_flow.CHANGED,
                        )
                        group_challenge.historical(s, prior)
                        group_team.historical(s, prior)
                    src = prior if op == "mission_resume" else cmd
                    metadata = dict(
                        flow=group_team.protocol(
                            src["goal"], limit, prior["flow"] if op == "mission_resume" else None
                        ),
                        delivery=group_flow.KIND,
                        local_seats=local,
                        table=src["table"],
                        citation=src["citation"],
                        previous_tool=src["previous_tool"],
                        **({"challenge": src["challenge"]} if "challenge" in src else {}),
                        **({"compiler": src["compiler"]} if "compiler" in src else {}),
                    )
                elif brief:
                    if op == "mission_resume":
                        brief_material.check(s, prior)
                        brief_flow.historical(s, prior)
                    data = prior["material"] if op == "mission_resume" else cmd["material"]
                    require(
                        limit == brief_material.BUDGET and data["collaborative"] is True,
                        brief_material.STALE,
                    )
                    metadata = dict(
                        flow=brief_material.VERSION, delivery="brief", material=data, local_seats=local
                    )
                elif selection and op == "mission_resume":
                    require(selection_plan.live(s, prior), selection_plan.STALE)
                    selection_plan.verify(prior)
                    require(selection_recall.live(s, prior), selection_recall.STALE)
                    selection_recall.validate(s, prior)
                    metadata = dict(
                        flow=selection_data.VERSION, delivery="selection", local_seats=local
                    )
                elif selection:
                    metadata = selection_plan.initial(
                        s,
                        p,
                        local,
                        run.lead["role"],
                        run.reviewer["role"],
                        run.goal,
                        limit,
                        cmd["table"],
                        cmd["option_ref"],
                        linked=linked,
                        screened=cmd.get("strategy") in ("screened", "witnessed"),
                        witness=cmd.get("strategy") == "witnessed",
                        crosscheck=crosscheck,
                    )
                elif table and op == "mission_resume":
                    require(source_revisions.live(s, prior), "引用的证据已更正或撤回。")
                    require(
                        prior.get("flow") == table_plan.VERSION
                        and table_methods.still_current(s, prior, table_flow.verified),
                        "借用依据已撤回或变更。请重新核对目标。",
                    )
                    metadata = dict(flow=table_plan.VERSION, delivery="table", local_seats=local)
                elif table:
                    if "citation" in cmd:
                        fields(cmd, "table")
                        cmd = dict(cmd, table=cmd["table"].strip())
                    metadata = table_flow.start(
                        s, p, local, run.goal, cmd["table"], cmd["share"], limit
                    )
                    if "citation" in cmd:
                        metadata.update(
                            citation=source_revisions.attach(s, p, cmd["citation"], cmd["table"]),
                            **transition,
                        )
                else:
                    metadata = dict(
                        delivery="bpsk",
                        protocol=experiment,
                        local_seats=local,
                        flow=lab_flow.VERSION,
                    )
                if op == "mission_resume":
                    if not table and not selection and not brief and not developing:
                        lab_lessons.validate(s, prior, lab_flow.verified, history=False)
                    require(
                        all(prior.get(k) == v for k, v in metadata.items())
                        and prior["lead"] == run.lead["role"]
                        and prior["reviewer"] == run.reviewer["role"],
                        "成员绑定或实验条件已变化",
                    )
                    events = list(s.get("mission_event", str(prior["id"])))
                    require(not document_trace.unresolved(events), "存在未核对请求，禁止重发")
                    run.number = prior["id"]
                    run.lab = prior
                    run.cursor = events[-1]["id"] if events else 0
                    if selection or brief or developing:
                        run.started -= sum(e["seconds"] for e in events if e["action"] == "response")
                        run.reserve(0)
                elif not table and not selection and not brief and not developing:
                    skip = cmd.get("without_lesson", False)
                    metadata["experience"] = {} if skip else lab_flow.prior(s, p, local)
                    if skip:
                        metadata["without_lesson"] = True
                    else:
                        lesson = lab_lessons.select(
                            s, p, local, metadata["protocol"], lab_flow.VERSION, lab_flow.verified
                        )
                        if lesson:
                            metadata["lesson"] = lesson
            if not run.number:
                result = s.put(
                    "mission",
                    p["key"],
                    project_id=p["id"],
                    goal=run.goal,
                    limit=limit,
                    lead=run.lead["role"],
                    reviewer=run.reviewer["role"],
                    stamp=stamp,
                    subscription=subscribed,
                    **metadata,
                    roster=[
                        {k: r[k] for k in ("role", "member", "binding", "revision")} for r in seats
                    ],
                )
                run.number = result["id"]
                if lab:
                    run.lab = s.by_id("mission", run.number)
        self.active = run
        self.runtime.mission_busy = True
        self.thread = threading.Thread(target=run.execute, daemon=True)
        self.thread.start()
        return dict(run=run.number)
