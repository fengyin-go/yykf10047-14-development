"""实验项目领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService, now_stamp


class ProjectService(BaseModuleService):
    MODULE = "project"
    ENTITY = "实验项目"
    OPERATION_TERM = "立项确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["项目编号", "项目名称", "立项日期", "研究目标", "所属科室", "负责人", "附注"]
    REQUIRED_FIELDS = ["项目编号", "项目名称", "立项日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"立项确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def after_action(self, entry, action):
        # 撤回时点要留痕：分项批准单受理与方案启用都要核对它与受理时间的先后。
        if action == "撤回记录":
            entry["撤回时间"] = now_stamp()
