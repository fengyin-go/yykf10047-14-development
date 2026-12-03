"""实验方案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, now_stamp
from app.store import store


class ProtocolService(BaseModuleService):
    MODULE = "protocol"
    ENTITY = "实验方案"
    OPERATION_TERM = "批准方案"
    ACTION_HOLD = None
    LIST_FIELDS = ["方案编号", "方案版本", "所属项目", "适用范围", "批准日期", "负责人", "附注"]
    REQUIRED_FIELDS = ["方案编号", "方案版本", "所属项目"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已启用", "已撤回"]
    ACTION_RULES = {"批准方案": "已确认", "提交确认": "待确认", "撤回记录": "已撤回", "启用版本": "已启用"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "启用版本":
            return self._enable(entry_id)
        return super()._run_action(entry_id, action)

    def _enable(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """启用版本：只承接分项批准单实际受理的方案，核对受理凭证与先后时点。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if entry.get("status") != "已确认":
            return None, f"方案当前状态为「{entry.get('status')}」，须先经分项批准单批准"
        voucher = entry.get("受理凭证")
        if not voucher:
            return None, "缺少分项批准单的受理凭证，不能启用"
        receipt = self._find_receipt(entry["id"], voucher)
        if receipt is None:
            return None, f"受理凭证 {voucher} 在批准单已办分项中查不到，不能启用"
        item = receipt
        project = next(
            (row for row in store.rows("project") if row.get("项目编号") == entry.get("所属项目")),
            None,
        )
        if project is not None and project.get("status") == "已撤回":
            # 项目已撤回：未受理项绝不能启用；只有撤回之后凭实际签收凭证补办受理的分项才可启用。
            withdrawn_at = str(project.get("撤回时间") or "")
            accepted_at = str(item.get("受理时间") or "")
            if not item.get("签收凭证") or accepted_at < withdrawn_at:
                return None, (
                    f"项目 {project.get('项目编号')} 已撤回（{withdrawn_at or '时点未留痕'}），"
                    "该分项非撤回补办受理，不能启用"
                )
        entry["status"] = "已启用"
        entry["pending"] = False
        entry["启用时间"] = now_stamp()
        return entry, f"{self.ENTITY}已启用版本"

    @staticmethod
    def _find_receipt(protocol_id: int, voucher: str) -> dict[str, Any] | None:
        """在全部批准单的已办分项里核对实际受理凭证。"""
        for form in store.rows("approval"):
            for item in form.get("items", []):
                if (
                    item.get("状态") == "已办"
                    and item.get("protocol_id") == protocol_id
                    and item.get("受理凭证") == voucher
                ):
                    return item
        return None
