/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 分项批准单的分项：批准单位为（项目、方案、版本）。 */
export type ApprovalItem = {
  分项号: number
  protocol_id: number
  方案编号: string
  方案版本: string
  项目编号: string
  project_id: number
  项目名称: string
  状态: string
  受理凭证: string | null
  受理时间: string | null
  签收凭证: string | null
  退办原因: string | null
  补办记录: { 原状态: string; 退办原因: string | null; 签收凭证: string; 补办时间: string }[]
}

export type ApprovalForm = {
  id: number
  status: string
  单据编号: string
  提交人: string
  提交时间: string
  附注: string
  items: ApprovalItem[]
}

export type ApprovalItemsResult = {
  单据编号: string
  form_status: string
  total: number
  已办: number
  未办: number
  items: ApprovalItem[]
}
