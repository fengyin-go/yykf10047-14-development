"""分项批准单领域服务：按项目清单多选方案一次提交，分项形成受理决定并回写方案清单。

业务约定：
- 批准以实际选中的项目、方案和版本为单位，分项独立决定，已办项与未办项分别可查。
- 项目已撤回的未受理项不能批准为可启用，保留待补办，不能由别的项目替代。
- 重复提交同一张批准单只认已经形成的分项决定，不刷新已办回执。
- 退件补办按分项单独受理，补办记录保留原来处理状态，其他项目的回执不被重写。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, now_stamp
from app.store import store

ITEM_TODO = "未办"
ITEM_DONE = "已办"


class ApprovalService(BaseModuleService):
    MODULE = "approval"
    ENTITY = "分项批准单"
    OPERATION_TERM = "提交批准"
    ACTION_HOLD = None
    LIST_FIELDS = ["单据编号", "提交人", "提交时间", "附注"]
    REQUIRED_FIELDS = ["单据编号", "提交人"]
    STATUS_ORDER = ["草稿", "部分办结", "已办结"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    # ---------- 登记 ----------

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        protocol_ids = values.get("items") or values.get("分项") or []
        if not protocol_ids:
            return None, ["分项（至少选择一项方案）"]
        protocols = {int(row["id"]): row for row in store.rows("protocol")}
        projects = {row.get("项目编号"): row for row in store.rows("project")}
        items: list[dict[str, Any]] = []
        seen: set[int] = set()
        for raw_id in protocol_ids:
            protocol_id = int(raw_id)
            if protocol_id in seen:
                continue  # 同一项目、方案、版本只构成一个批准单位
            seen.add(protocol_id)
            protocol = protocols.get(protocol_id)
            if protocol is None:
                return None, [f"分项：方案 {protocol_id} 不存在或已归档"]
            project_code = str(protocol.get("所属项目") or "").strip()
            project = projects.get(project_code)
            if not project_code or project is None:
                return None, [f"分项：方案 {protocol.get('方案编号')} 未关联有效项目"]
            items.append(self._new_item(len(items) + 1, protocol, project))
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["提交时间"] = ""
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["items"] = items
        rows.append(entry)
        return entry, []

    @staticmethod
    def _new_item(seq: int, protocol: dict[str, Any], project: dict[str, Any]) -> dict[str, Any]:
        return {
            "分项号": seq,
            "protocol_id": protocol["id"],
            "方案编号": protocol.get("方案编号"),
            "方案版本": protocol.get("方案版本"),
            "项目编号": project.get("项目编号"),
            "project_id": project["id"],
            "项目名称": project.get("项目名称"),
            "状态": ITEM_TODO,
            "受理凭证": None,
            "受理时间": None,
            "签收凭证": None,
            "退办原因": None,
            "补办记录": [],
        }

    # ---------- 动作入口 ----------

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "提交批准":
            return self.submit_form(entry_id)
        return super().run_action(entry_id, action)

    # ---------- 批量提交（幂等） ----------

    def submit_form(self, form_id: int) -> tuple[dict[str, Any] | None, str]:
        form = store.find(self.MODULE, form_id)
        if form is None:
            return None, f"{self.ENTITY} {form_id} 不存在或已归档"
        if form.get("status") != self.STATUS_ORDER[0]:
            # 重复提交：只认已经形成的分项决定；若方案清单漏了回写，按原决定原时点补齐。
            self._reconcile_writeback(form)
            done, todo = self._counts(form)
            return form, f"批准单已提交过，按已形成的分项决定返回：已办 {done} 项，未办 {todo} 项"
        projects = {int(row["id"]): row for row in store.rows("project")}
        protocols = {int(row["id"]): row for row in store.rows("protocol")}
        accepted: list[dict[str, Any]] = []
        with store.edit(self.MODULE):
            form = store.find(self.MODULE, form_id)
            if form.get("status") != self.STATUS_ORDER[0]:
                # 并发重复提交：另一请求已办结，直接返回既有决定。
                done, todo = self._counts(form)
                return form, f"批准单已提交过，按已形成的分项决定返回：已办 {done} 项，未办 {todo} 项"
            form["提交时间"] = now_stamp()
            for item in form.get("items", []):
                if self._decide(item, form, projects, protocols):
                    accepted.append(item)
            self._refresh_form_state(form)
        if accepted:
            self._writeback_protocols(form, accepted)
        done, todo = self._counts(form)
        return form, f"分项批准单已提交：已办 {done} 项，未办 {todo} 项"

    def _decide(
        self,
        item: dict[str, Any],
        form: dict[str, Any],
        projects: dict[int, dict[str, Any]],
        protocols: dict[int, dict[str, Any]],
    ) -> bool:
        """对单个未办分项形成决定；项目撤回等不具备批准资格的分项保留待补办。"""
        project = projects.get(int(item["project_id"]))
        if project is None:
            item["退办原因"] = "所属项目不存在，保留待补办"
            return False
        if project.get("status") == "已撤回":
            item["退办原因"] = (
                f"项目 {item['项目编号']} 已撤回（撤回时间 {project.get('撤回时间') or '—'}），"
                "未受理项不能批准为可启用，保留待补办实际签收凭证"
            )
            return False
        protocol = protocols.get(int(item["protocol_id"]))
        if protocol is None:
            item["退办原因"] = "方案记录不存在，保留待补办"
            return False
        if protocol.get("status") == "已撤回":
            item["退办原因"] = "方案已撤回，保留待补办"
            return False
        if protocol.get("受理凭证"):
            item["退办原因"] = f"方案已凭 {protocol['受理凭证']} 受理，不可重复批准"
            return False
        item["状态"] = ITEM_DONE
        item["受理凭证"] = f"RCPT-{form['单据编号']}-{int(item['分项号']):02d}"
        item["受理时间"] = form["提交时间"]
        item["退办原因"] = None
        return True

    # ---------- 退件补办 ----------

    def accept_item(
        self, form_id: int, item_no: int, voucher: str
    ) -> tuple[dict[str, Any] | None, str]:
        """补办受理：凭实际签收凭证单独受理原来未办的分项，其他分项回执不动。"""
        voucher = (voucher or "").strip()
        if not voucher:
            return None, "补办受理必须提供实际签收凭证"
        form = store.find(self.MODULE, form_id)
        if form is None:
            return None, f"{self.ENTITY} {form_id} 不存在或已归档"
        item = self._find_item(form, item_no)
        if item is None:
            return None, f"批准单 {form['单据编号']} 没有分项 {item_no}，补办不能由别的项目替代"
        if item.get("状态") == ITEM_DONE:
            return None, f"分项 {item_no} 已办，不能重复受理"
        with store.edit(self.MODULE):
            form = store.find(self.MODULE, form_id)
            item = self._find_item(form, item_no)
            if item.get("状态") == ITEM_DONE:
                return None, f"分项 {item_no} 已办，不能重复受理"
            # 补办记录保留原来处理状态与退办原因，便于事后核对。
            item["补办记录"].append({
                "原状态": item["状态"],
                "退办原因": item.get("退办原因"),
                "签收凭证": voucher,
                "补办时间": now_stamp(),
            })
            item["状态"] = ITEM_DONE
            item["受理凭证"] = f"RCPT-{form['单据编号']}-{int(item['分项号']):02d}"
            item["受理时间"] = now_stamp()
            item["签收凭证"] = voucher
            item["退办原因"] = None
            self._refresh_form_state(form)
        self._writeback_protocols(form, [item])
        return form, f"分项 {item_no} 已凭签收凭证补办受理"

    # ---------- 分项查询 ----------

    def list_items(self, form_id: int, status: str | None = None) -> dict[str, Any] | None:
        """已办项与未办项分别可查。"""
        form = store.find(self.MODULE, form_id)
        if form is None:
            return None
        items = list(form.get("items", []))
        if status:
            items = [item for item in items if item.get("状态") == status]
        done, todo = self._counts(form)
        return {
            "单据编号": form.get("单据编号"),
            "form_status": form.get("status"),
            "total": len(items),
            "已办": done,
            "未办": todo,
            "items": items,
        }

    # ---------- 内部工具 ----------

    @staticmethod
    def _find_item(form: dict[str, Any], item_no: int) -> dict[str, Any] | None:
        return next(
            (item for item in form.get("items", []) if int(item.get("分项号", 0)) == int(item_no)),
            None,
        )

    @staticmethod
    def _counts(form: dict[str, Any]) -> tuple[int, int]:
        items = form.get("items", [])
        done = sum(1 for item in items if item.get("状态") == ITEM_DONE)
        return done, len(items) - done

    def _refresh_form_state(self, form: dict[str, Any]) -> None:
        done, todo = self._counts(form)
        form["status"] = "已办结" if todo == 0 else "部分办结"
        form["pending"] = todo > 0
        form["abnormal"] = todo > 0

    def _writeback_protocols(self, form: dict[str, Any], items: list[dict[str, Any]]) -> None:
        """分项批准结果回写实验项目的方案清单；已有回执的方案不覆盖重写。"""
        with store.edit("protocol"):
            protocols = {int(row["id"]): row for row in store.rows("protocol")}
            for item in items:
                protocol = protocols.get(int(item["protocol_id"]))
                if protocol is None or protocol.get("受理凭证"):
                    continue
                protocol["status"] = "已确认"
                protocol["pending"] = False
                protocol["abnormal"] = False
                protocol["受理凭证"] = item["受理凭证"]
                protocol["受理时间"] = item["受理时间"]
                protocol["批准单号"] = form["单据编号"]
                protocol["批准日期"] = str(item["受理时间"] or "")[:10]

    def _reconcile_writeback(self, form: dict[str, Any]) -> None:
        """重投时按原分项决定核对回写：只补缺失，不刷新既有回执。"""
        done_items = [
            item for item in form.get("items", [])
            if item.get("状态") == ITEM_DONE
        ]
        if not done_items:
            return
        protocols = {int(row["id"]): row for row in store.rows("protocol")}
        missing = [
            item for item in done_items
            if int(item["protocol_id"]) in protocols
            and not protocols[int(item["protocol_id"])].get("受理凭证")
        ]
        if missing:
            self._writeback_protocols(form, missing)
