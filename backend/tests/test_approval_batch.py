#分项批准单-批量批准、撤回拦截、幂等重投与退件补办
import time

import pytest

from app.services import service_for
from app.store import store


class Bench:
    """造数工具：项目、方案、批准单都走各自领域服务。"""

    def __init__(self):
        self.projects = service_for("project")
        self.protocols = service_for("protocol")
        self.approvals = service_for("approval")
        self.seq = 0

    def project(self, code):
        entry, missing = self.projects.create_entry({
            "项目编号": code, "项目名称": f"项目{code}", "立项日期": "2026-11-01",
            "研究目标": "目标", "所属科室": "科室", "负责人": "负责人", "附注": "",
        })
        assert entry is not None, missing
        return entry

    def protocol(self, number, version, project_code):
        entry, missing = self.protocols.create_entry({
            "方案编号": number, "方案版本": version, "所属项目": project_code,
            "适用范围": "范围", "批准日期": "", "负责人": "负责人", "附注": "",
        })
        assert entry is not None, missing
        return entry

    def form(self, protocol_ids):
        self.seq += 1
        entry, missing = self.approvals.create_entry({
            "单据编号": f"APPR-T{self.seq:04d}", "提交人": "负责人", "附注": "",
            "items": list(protocol_ids),
        })
        assert entry is not None, missing
        return entry

    def submit(self, form_id):
        form, message = self.approvals.run_action(form_id, "提交批准")
        assert form is not None, message
        return form, message


@pytest.fixture()
def bench():
    return Bench()


def protocol_row(protocol_id):
    return store.find("protocol", protocol_id)


def item_of(form, protocol_id):
    return next(item for item in form["items"] if item["protocol_id"] == protocol_id)


def make_withdrawn_batch(bench, code_prefix):
    """三个项目各一版方案，撤回第一个项目后建单提交，返回（单据, 撤回项方案, 已办方案列表）。"""
    withdrawn = bench.project(f"{code_prefix}-W")
    keep_a = bench.project(f"{code_prefix}-A")
    keep_b = bench.project(f"{code_prefix}-B")
    proto_w = bench.protocol(f"SOP-{code_prefix}-W", "V1", withdrawn["项目编号"])
    proto_a = bench.protocol(f"SOP-{code_prefix}-A", "V1", keep_a["项目编号"])
    proto_b = bench.protocol(f"SOP-{code_prefix}-B", "V1", keep_b["项目编号"])
    form = bench.form([proto_w["id"], proto_a["id"], proto_b["id"]])
    bench.projects.run_action(withdrawn["id"], "撤回记录")  # 撤回通知与批次受理交叠
    form, _ = bench.submit(form["id"])
    return form, proto_w, [proto_a, proto_b], withdrawn


class TestBatchApproval:
    def test_confirm_lands_only_on_selected_version(self, bench):
        """场景一：项目甲有同编号的另一版本，确认动作仍只落到原选定项。"""
        bench.project("P-JIA")
        bench.project("P-YI")
        bench.project("P-BING")
        jia_v1 = bench.protocol("SOP-100", "V1", "P-JIA")
        jia_v2 = bench.protocol("SOP-100", "V2", "P-JIA")  # 同编号另一版本，未被选中
        yi_v1 = bench.protocol("SOP-200", "V1", "P-YI")
        bing_v1 = bench.protocol("SOP-300", "V1", "P-BING")

        form = bench.form([jia_v1["id"], yi_v1["id"], bing_v1["id"]])
        assert [item["状态"] for item in form["items"]] == ["未办"] * 3

        form, _ = bench.submit(form["id"])
        assert form["status"] == "已办结"
        assert [item["状态"] for item in form["items"]] == ["已办"] * 3
        vouchers = {item["受理凭证"] for item in form["items"]}
        assert len(vouchers) == 3  # 每个分项各自形成受理凭证

        # 批准结果回写到项目方案清单：只落到原选定的版本行
        row_v1 = protocol_row(jia_v1["id"])
        assert row_v1["status"] == "已确认"
        assert row_v1["受理凭证"] == item_of(form, jia_v1["id"])["受理凭证"]
        assert row_v1["批准单号"] == form["单据编号"]
        row_v2 = protocol_row(jia_v2["id"])
        assert row_v2["status"] == "草稿"
        assert "受理凭证" not in row_v2
        assert protocol_row(yi_v1["id"])["status"] == "已确认"
        assert protocol_row(bing_v1["id"])["status"] == "已确认"

    def test_withdrawn_project_item_not_enableable(self, bench):
        """场景二：P-31 撤回与批次受理交叠，未受理项不能批准为可启用。"""
        p31 = bench.project("P-31")
        bench.project("P-32")
        bench.project("P-33")
        proto31 = bench.protocol("SOP-031", "V3", "P-31")
        proto32 = bench.protocol("SOP-032", "V1", "P-32")
        proto33 = bench.protocol("SOP-033", "V1", "P-33")
        form = bench.form([proto31["id"], proto32["id"], proto33["id"]])

        # 撤回通知迟到，与批次受理交叠：提交时项目已撤回
        project, message = bench.projects.run_action(p31["id"], "撤回记录")
        assert project is not None, message
        assert project["撤回时间"]

        form, message = bench.submit(form["id"])
        assert form["status"] == "部分办结"
        item31 = item_of(form, proto31["id"])
        assert item31["状态"] == "未办"
        assert "已撤回" in item31["退办原因"]
        assert item31["受理凭证"] is None
        assert item31["受理时间"] is None  # 先后时点可核对：只有撤回时点，没有受理时点
        assert item_of(form, proto32["id"])["状态"] == "已办"
        assert item_of(form, proto33["id"])["状态"] == "已办"

        # 未受理项没有被批准，方案清单里仍是草稿、无受理凭证
        row31 = protocol_row(proto31["id"])
        assert row31["status"] == "草稿"
        assert "受理凭证" not in row31

        # 启用列表只承接实际批准项
        enabled_candidates, total = bench.protocols.list_entries(status="已确认")
        enabled_ids = {row["id"] for row in enabled_candidates}
        assert proto32["id"] in enabled_ids and proto33["id"] in enabled_ids
        assert proto31["id"] not in enabled_ids

        # 到项目操作启用：未受理项不能启用，实际批准项可以启用
        entry, message = bench.protocols.run_action(proto31["id"], "启用版本")
        assert entry is None
        assert "批准" in message
        for proto in (proto32, proto33):
            entry, message = bench.protocols.run_action(proto["id"], "启用版本")
            assert entry is not None, message
            assert entry["status"] == "已启用"
            assert entry["启用时间"]

    def test_enable_requires_genuine_voucher(self, bench):
        """启用必须核对实际受理凭证：单条批准没有凭证不能启用，撤回后非补办受理也不能启用。"""
        bench.project("P-50")
        solo = bench.protocol("SOP-050", "V1", "P-50")
        entry, message = bench.protocols.run_action(solo["id"], "批准方案")
        assert entry["status"] == "已确认"
        entry, message = bench.protocols.run_action(solo["id"], "启用版本")
        assert entry is None
        assert "受理凭证" in message

        # 先受理、后撤回：受理时点早于撤回时点且非补办，不能启用
        project = bench.project("P-51")
        proto = bench.protocol("SOP-051", "V1", "P-51")
        form = bench.form([proto["id"]])
        bench.submit(form["id"])
        assert protocol_row(proto["id"])["status"] == "已确认"
        time.sleep(0.01)  # 拉开受理与撤回的先后时点
        bench.projects.run_action(project["id"], "撤回记录")
        entry, message = bench.protocols.run_action(proto["id"], "启用版本")
        assert entry is None
        assert "已撤回" in message

    def test_resubmit_returns_formed_decisions(self, bench):
        """场景三：丢掉批准回包后重投原单，仍得到原来办成的分项结果。"""
        form, proto_w, kept, _ = make_withdrawn_batch(bench, "T3")
        assert form["status"] == "部分办结"
        first_items = {
            item["protocol_id"]: (item["状态"], item["受理凭证"], item["受理时间"])
            for item in form["items"]
        }
        first_rows = {
            proto["id"]: dict(protocol_row(proto["id"])) for proto in [proto_w, *kept]
        }

        # 重投原单：只认已经形成的分项决定
        again, message = bench.submit(form["id"])
        assert "已提交过" in message
        assert again["status"] == "部分办结"
        for item in again["items"]:
            assert (
                item["状态"],
                item["受理凭证"],
                item["受理时间"],
            ) == first_items[item["protocol_id"]]
        # 方案清单的回执不被刷新重写
        for proto in [proto_w, *kept]:
            assert protocol_row(proto["id"]) == first_rows[proto["id"]]

        # 再投一次结果仍然一致
        third, _ = bench.submit(form["id"])
        assert {
            item["protocol_id"]: (item["状态"], item["受理凭证"], item["受理时间"])
            for item in third["items"]
        } == first_items

    def test_supplementary_accept_keeps_other_receipts(self, bench):
        """场景四：退件补证单独受理原未办项，其他项目的回执不被刷新重写。"""
        form, proto_w, kept, _ = make_withdrawn_batch(bench, "T4")
        item_w = item_of(form, proto_w["id"])
        assert item_w["状态"] == "未办"
        original_reason = item_w["退办原因"]
        kept_receipts = {
            item["protocol_id"]: (item["受理凭证"], item["受理时间"])
            for item in form["items"]
            if item["状态"] == "已办"
        }
        kept_rows = {proto["id"]: dict(protocol_row(proto["id"])) for proto in kept}

        # 缺实际签收凭证不能补办
        result, message = bench.approvals.accept_item(form["id"], item_w["分项号"], " ")
        assert result is None
        assert "签收凭证" in message

        # 凭 P-31 项目的实际签收凭证补办受理原来未办的那一项
        time.sleep(0.01)  # 补办受理时点晚于撤回时点
        result, message = bench.approvals.accept_item(
            form["id"], item_w["分项号"], "P31-SIGN-2026-0001",
        )
        assert result is not None, message
        assert result["status"] == "已办结"
        done_item = item_of(result, proto_w["id"])
        assert done_item["状态"] == "已办"
        assert done_item["签收凭证"] == "P31-SIGN-2026-0001"
        assert done_item["受理凭证"] and done_item["受理时间"]
        # 补办记录保留原来处理状态
        assert done_item["补办记录"][0]["原状态"] == "未办"
        assert done_item["补办记录"][0]["退办原因"] == original_reason
        assert done_item["补办记录"][0]["签收凭证"] == "P31-SIGN-2026-0001"

        # 其他项目的回执不被刷新重写
        for item in result["items"]:
            if item["protocol_id"] in kept_receipts:
                assert (item["受理凭证"], item["受理时间"]) == kept_receipts[item["protocol_id"]]
        for proto in kept:
            assert protocol_row(proto["id"]) == kept_rows[proto["id"]]

        # 补办受理后方案回写为已确认，且可凭补办凭证启用
        row_w = protocol_row(proto_w["id"])
        assert row_w["status"] == "已确认"
        assert row_w["受理凭证"] == done_item["受理凭证"]
        entry, message = bench.protocols.run_action(proto_w["id"], "启用版本")
        assert entry is not None, message
        assert entry["status"] == "已启用"

        # 已办分项不能重复受理；不存在的分项不能由别的项目替代
        result, message = bench.approvals.accept_item(
            form["id"], item_w["分项号"], "P31-SIGN-2026-0002",
        )
        assert result is None
        assert "已办" in message
        result, message = bench.approvals.accept_item(form["id"], 999, "P31-SIGN-2026-0003")
        assert result is None
        assert "替代" in message

    def test_items_queryable_by_status(self, bench):
        """已办项与未办项分别可查。"""
        form, proto_w, kept, _ = make_withdrawn_batch(bench, "T5")
        done = bench.approvals.list_items(form["id"], "已办")
        todo = bench.approvals.list_items(form["id"], "未办")
        everything = bench.approvals.list_items(form["id"])
        assert done["total"] == 2 and done["已办"] == 2
        assert todo["total"] == 1 and todo["未办"] == 1
        assert {item["protocol_id"] for item in todo["items"]} == {proto_w["id"]}
        assert everything["total"] == 3
        assert bench.approvals.list_items(99999) is None

    def test_create_validation(self, bench):
        """建单校验：至少一项、方案存在且关联有效项目；重复选择只算一个批准单位。"""
        entry, missing = bench.approvals.create_entry({"单据编号": "APPR-X1", "提交人": "负责人"})
        assert entry is None and missing

        entry, missing = bench.approvals.create_entry({
            "单据编号": "APPR-X2", "提交人": "负责人", "items": [987654],
        })
        assert entry is None
        assert any("不存在" in problem for problem in missing)

        orphan = bench.protocol("SOP-X3", "V1", "P-XX")  # 项目不存在
        entry, missing = bench.approvals.create_entry({
            "单据编号": "APPR-X3", "提交人": "负责人", "items": [orphan["id"]],
        })
        assert entry is None
        assert any("项目" in problem for problem in missing)

        bench.project("P-60")
        proto = bench.protocol("SOP-060", "V1", "P-60")
        form = bench.form([proto["id"], proto["id"], proto["id"]])
        assert len(form["items"]) == 1
