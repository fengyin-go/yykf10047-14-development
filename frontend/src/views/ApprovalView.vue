<template>
  <section class="page" data-module="approval">
    <header class="page-head">
      <div>
        <h2>分项批准单</h2>
        <p class="page-desc">
          负责人按项目清单多选方案一次提交批准，分项形成受理决定并回写项目方案清单；
          项目撤回的未受理项不能批准为可启用，凭该项目实际签收凭证单独补办。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记分项批准单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">批准单总数</span>
        <strong class="stat-value">{{ forms.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">部分办结</span>
        <strong class="stat-value">{{ forms.filter((f) => f.status === '部分办结').length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已办结</span>
        <strong class="stat-value">{{ forms.filter((f) => f.status === '已办结').length }}</strong>
      </article>
    </div>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th>单据编号</th>
          <th>提交人</th>
          <th>提交时间</th>
          <th>分项概况</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="form in forms" :key="form.id" :data-testid="`row-${form.id}`" :data-status="form.status">
          <td>{{ form.单据编号 }}</td>
          <td>{{ form.提交人 }}</td>
          <td>{{ form.提交时间 || '—' }}</td>
          <td>已办 {{ countDone(form) }} / 共 {{ form.items.length }} 项</td>
          <td>{{ form.status }}</td>
          <td class="row-actions">
            <button
              class="link"
              type="button"
              :data-testid="`action-${form.id}-提交批准`"
              @click="submitForm(form)"
            >
              {{ form.status === '草稿' ? '提交批准' : '重投原单' }}
            </button>
            <button
              class="link"
              type="button"
              :data-testid="`detail-${form.id}`"
              @click="openDetail(form)"
            >
              分项明细
            </button>
          </td>
        </tr>
        <tr v-if="!forms.length">
          <td colspan="6" class="empty-state">暂无分项批准单，可先登记分项批准单</td>
        </tr>
      </tbody>
    </table></div>

    <section v-if="detail" class="detail-panel" data-testid="item-panel">
      <header class="page-head">
        <div>
          <h3>批准单 {{ detail.单据编号 }} 的分项明细</h3>
          <p class="page-desc">
            已办 {{ detail.已办 }} 项，未办 {{ detail.未办 }} 项；批准以实际选中的项目、方案和版本为单位。
          </p>
        </div>
        <div class="page-actions">
          <button
            v-for="tab in itemTabs"
            :key="tab.label"
            class="btn"
            :class="{ primary: itemFilter === tab.value }"
            type="button"
            :data-testid="`tab-${tab.label}`"
            @click="switchTab(tab.value)"
          >
            {{ tab.label }}
          </button>
        </div>
      </header>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>分项号</th>
            <th>项目编号</th>
            <th>项目名称</th>
            <th>方案编号</th>
            <th>方案版本</th>
            <th>状态</th>
            <th>受理凭证</th>
            <th>受理时间</th>
            <th>退办原因 / 补办记录</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in detail.items" :key="item.分项号" :data-testid="`item-${item.分项号}`" :data-status="item.状态">
            <td>{{ item.分项号 }}</td>
            <td>{{ item.项目编号 }}</td>
            <td>{{ item.项目名称 }}</td>
            <td>{{ item.方案编号 }}</td>
            <td>{{ item.方案版本 }}</td>
            <td>{{ item.状态 }}</td>
            <td>{{ item.受理凭证 || '—' }}</td>
            <td>{{ item.受理时间 || '—' }}</td>
            <td>
              <div v-if="item.退办原因">{{ item.退办原因 }}</div>
              <div v-for="(log, index) in item.补办记录" :key="index" class="supplement-log">
                补办：原状态「{{ log.原状态 }}」，签收凭证 {{ log.签收凭证 }}（{{ log.补办时间 }}）
              </div>
              <span v-if="!item.退办原因 && !item.补办记录.length">—</span>
            </td>
            <td class="row-actions">
              <button
                v-if="item.状态 === '未办'"
                class="link"
                type="button"
                :data-testid="`accept-${item.分项号}`"
                @click="openAccept(item)"
              >
                补办受理
              </button>
              <span v-else>已办</span>
            </td>
          </tr>
          <tr v-if="!detail.items.length">
            <td colspan="10" class="empty-state">当前筛选下没有分项</td>
          </tr>
        </tbody>
      </table></div>
    </section>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记分项批准单</h3>
        <label class="create-field">
          <span>单据编号</span>
          <input v-model="createValues.单据编号" data-testid="create-单据编号" required />
        </label>
        <label class="create-field">
          <span>提交人</span>
          <input v-model="createValues.提交人" data-testid="create-提交人" required />
        </label>
        <label class="create-field">
          <span>附注</span>
          <input v-model="createValues.附注" data-testid="create-附注" />
        </label>
        <fieldset class="protocol-picker">
          <legend>多选方案（按项目清单分组，已选 {{ selectedIds.size }} 项）</legend>
          <div v-for="group in protocolGroups" :key="group.project" class="protocol-group">
            <strong>{{ group.project }}</strong>
            <label v-for="row in group.rows" :key="row.id" class="protocol-option">
              <input
                type="checkbox"
                :checked="selectedIds.has(Number(row.id))"
                :data-testid="`pick-${row.id}`"
                @change="togglePick(Number(row.id))"
              />
              {{ row.方案编号 }} · {{ row.方案版本 }}（{{ row.status }}）
            </label>
          </div>
          <p v-if="!protocolGroups.length" class="empty-state">暂无可选方案，请先在实验方案中登记</p>
        </fieldset>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="acceptTarget" class="modal-backdrop" data-testid="accept-modal">
      <form class="modal" @submit.prevent="submitAccept">
        <h3>补办受理分项 {{ acceptTarget.分项号 }}</h3>
        <p class="page-desc">
          {{ acceptTarget.项目编号 }} · {{ acceptTarget.方案编号 }} · {{ acceptTarget.方案版本 }}；
          补办只受理原选定项，不能由别的项目替代。
        </p>
        <label class="create-field">
          <span>实际签收凭证</span>
          <input v-model="acceptVoucher" data-testid="accept-voucher" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="acceptTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-accept" type="submit" :disabled="accepting">
            {{ accepting ? '提交中…' : '确认补办受理' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ forms.length }} 张分项批准单</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  acceptApprovalItem,
  createApprovalBatch,
  listApprovalItems,
  listEntries,
  runAction as applyAction,
} from '@/api/backend-service'
import type { ApprovalForm, ApprovalItem, ApprovalItemsResult, EntryRow } from '@/data/types'

const forms = ref<ApprovalForm[]>([])
const errorMessage = ref('')

const showCreate = ref(false)
const creating = ref(false)
const createValues = ref({ 单据编号: '', 提交人: '', 附注: '' })
const protocolRows = ref<EntryRow[]>([])
const selectedIds = ref<Set<number>>(new Set())

const detailFormId = ref<number | null>(null)
const detail = ref<ApprovalItemsResult | null>(null)
const itemFilter = ref<string>('')
const itemTabs = [
  { label: '全部', value: '' },
  { label: '已办', value: '已办' },
  { label: '未办', value: '未办' },
]

const acceptTarget = ref<ApprovalItem | null>(null)
const acceptVoucher = ref('')
const accepting = ref(false)

const protocolGroups = computed(() => {
  const groups = new Map<string, EntryRow[]>()
  for (const row of protocolRows.value) {
    const project = String(row.所属项目 || '未关联项目')
    if (!groups.has(project)) groups.set(project, [])
    groups.get(project)!.push(row)
  }
  return [...groups.entries()].map(([project, rows]) => ({ project, rows }))
})

function countDone(form: ApprovalForm): number {
  return form.items.filter((item) => item.状态 === '已办').length
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries('approval')
    forms.value = payload.items as unknown as ApprovalForm[]
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '批准单列表读取失败'
  }
}

async function reloadDetail() {
  if (detailFormId.value === null) return
  try {
    detail.value = await listApprovalItems(detailFormId.value, itemFilter.value || undefined)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '分项读取失败'
  }
}

async function openCreate() {
  createValues.value = { 单据编号: '', 提交人: '', 附注: '' }
  selectedIds.value = new Set()
  errorMessage.value = ''
  try {
    const payload = await listEntries('protocol')
    protocolRows.value = payload.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '方案清单读取失败'
  }
  showCreate.value = true
}

function togglePick(id: number) {
  const next = new Set(selectedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedIds.value = next
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createApprovalBatch(createValues.value, [...selectedIds.value])
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function submitForm(form: ApprovalForm) {
  errorMessage.value = ''
  try {
    // 重复提交同一张批准单只认已经形成的分项决定，可安全重投。
    const result = await applyAction('approval', form.id, '提交批准')
    if (!result.ok) throw new Error(result.message)
    await reload()
    await reloadDetail()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '提交失败'
  }
}

async function openDetail(form: ApprovalForm) {
  detailFormId.value = form.id
  itemFilter.value = ''
  await reloadDetail()
}

async function switchTab(value: string) {
  itemFilter.value = value
  await reloadDetail()
}

function openAccept(item: ApprovalItem) {
  acceptTarget.value = item
  acceptVoucher.value = ''
}

async function submitAccept() {
  if (!acceptTarget.value || detailFormId.value === null) return
  accepting.value = true
  errorMessage.value = ''
  try {
    const result = await acceptApprovalItem(
      detailFormId.value,
      acceptTarget.value.分项号,
      acceptVoucher.value,
    )
    if (!result.ok) throw new Error(result.message)
    acceptTarget.value = null
    await reload()
    await reloadDetail()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补办受理失败'
  } finally {
    accepting.value = false
  }
}

onMounted(reload)
</script>

<style scoped>
.detail-panel {
  margin-top: 18px;
  border-top: 2px solid var(--border);
  padding-top: 8px;
}
.protocol-picker {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 12px;
  max-height: 260px;
  overflow-y: auto;
}
.protocol-picker legend {
  font-size: 12px;
  color: var(--muted);
  padding: 0 4px;
}
.protocol-group {
  margin-bottom: 8px;
}
.protocol-group strong {
  display: block;
  font-size: 12px;
  color: var(--muted);
  margin: 4px 0;
}
.protocol-option {
  display: block;
  font-size: 13px;
  padding: 2px 0 2px 12px;
}
.supplement-log {
  font-size: 12px;
  color: var(--muted);
}
</style>
