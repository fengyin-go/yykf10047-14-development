"""分项批准单专用接口：多选建单、分项查询与退件补办受理。

通用资源路由仍负责列表、详情、登记和「提交批准」动作；
这里的接口只承载通用路由表达不了的分项级操作，业务判断全部在 ApprovalService。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult, ApprovalBatchPayload, ItemAcceptPayload
from app.services import service_for

router = APIRouter(prefix="/api/approval", tags=["分项批准单"])


def _service():
    service = service_for("approval")
    if service is None:
        raise HTTPException(status_code=404, detail="分项批准单模块未登记")
    return service


@router.post("/batch", response_model=ActionResult)
def create_batch(payload: ApprovalBatchPayload) -> ActionResult:
    """多选方案建单：items 为选中的方案 id，批准单位为（项目、方案、版本）。"""
    service = _service()
    values = dict(payload.values)
    values["items"] = list(payload.items)
    entry, problems = service.create_entry(values)
    if entry is None:
        return ActionResult(ok=False, message="；".join(problems) or "分项批准单登记失败")
    return ActionResult(
        ok=True,
        message=f"分项批准单已登记，共 {len(entry['items'])} 个分项",
        entry=entry,
    )


@router.get("/{form_id}/items")
def list_items(
    form_id: int,
    status: str | None = Query(default=None, alias="状态"),
) -> dict[str, Any]:
    """分项查询：已办项与未办项分别可查。"""
    result = _service().list_items(form_id, status)
    if result is None:
        raise HTTPException(status_code=404, detail=f"分项批准单 {form_id} 不存在或已归档")
    return result


@router.post("/{form_id}/items/{item_no}/accept", response_model=ActionResult)
def accept_item(form_id: int, item_no: int, payload: ItemAcceptPayload) -> ActionResult:
    """退件补办：凭实际签收凭证单独受理原来未办的分项。"""
    form, message = _service().accept_item(form_id, item_no, payload.voucher)
    return ActionResult(ok=form is not None, message=message, entry=form)
