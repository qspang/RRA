"""Formal initial-design reports distinguish scope and decisions from workflow notes."""
import pytest
from docx import Document

from road_description.terminology import check_document, internal_text
from report_agents.route_compliance.agent import agreement_blocks, demolition_blocks
from report_agents.route_comparison.agent import comparison_row, weather_summary


@pytest.mark.parametrize("phrase", [
    "尚无分项拆迁调查记录。", "本方案尚无已归档的部门复函。", "待办理", "已发函，复函待取得",
    "未 完 成", "待做", "待办事项", "待处理", "暂缺", "文件待甲方提供", "需要人工复核",
    "本段需要进一步核实", "初稿", "联调样章", "待定", "TODO", "TBD", "${未填写}", "{{name}}",
    "部分资料不完整", "数据尚未提供", "尚待完善", "下阶段需补充资料",
])
def test_draft_notes_blocked_in_cells_even_with_separate_runs(phrase):
    doc = Document()
    cell = doc.add_table(1, 1).cell(0, 0).paragraphs[0]
    cell.add_run(phrase[:1])
    cell.add_run(phrase[1:])
    with pytest.raises(ValueError):
        check_document(doc)


def test_missing_survey_does_not_become_zero_demolition():
    screen = dict(screen_width_m=60, feature_count=1, polygon_overlap_m2=25)
    paragraphs = demolition_blocks(screen, dict(status="pending", records=[]))
    text = "".join(p["text"] for p in paragraphs)
    assert "图斑面积合计约25.0m²" in text and "实地调查" in text
    assert "拆迁面积" not in text and not internal_text(text)
    for existing in [[], [dict(kind="房屋", quantity=0, unit="m2")]]:
        blocks = demolition_blocks(screen, dict(status="confirmed_input", records=existing))
        tables = [b for b in blocks if b["type"]=="table"]
        assert bool(tables)==bool(existing)
        if tables:
            assert tables[0]["rows"]==[["1","房屋","0","m²"]]


def test_agreement_scope_and_actual_opinions_are_distinct():
    letters = dict(records=[dict(status="pending", department="甲局")])
    events = [dict(category="高速公路", presentation_included=True),
              dict(category="铁路", presentation_included=False)]
    blocks = agreement_blocks(letters, events, [dict(label="湿地")])
    text = blocks[0]["text"]
    assert "公路跨越" in text and "生态敏感区保护" in text and "铁路" not in text
    assert len(blocks)==1 and "同意" not in text and not internal_text(text)
    for code, label in [("sent","已发函"), ("rejected","不同意"), ("conditional","附条件意见")]:
        letters["records"].append(dict(status=code, status_label=label, region="乙县", department=code,
                                        conditions="保护水源" if code=="conditional" else "", reference="函123号"))
    rows = agreement_blocks(letters, events, [])[-1]["rows"]
    assert [r[2] for r in rows]==["已发函","不同意","附条件意见"]
    assert rows[2][-1]=="保护水源；函123号"


def test_comparison_keeps_measured_zero_and_partial_weather_fields():
    assert comparison_row("数量",[None,""],"依据") is None
    assert comparison_row("数量",[0,None],"依据")==["数量",0,"—","依据"]
    assert weather_summary([dict(wind_ms=None,ice_mm=0,length_m=1500)])=="覆冰0mm：1.500km"
    assert weather_summary([dict(wind_ms=None,ice_mm=None,length_m=500)])==""
    for text in ["沿线采用人工林树种。", "该方案未获批准。", "桥下净空不足。", "主管部门不同意该方案。"]:
        assert not internal_text(text)


def test_document_properties_do_not_inherit_draft_markers():
    from road_description.document import publication_properties
    doc = Document()
    doc.core_properties.subject = '路径描述联调样章'
    with pytest.raises(ValueError, match='文件属性'):
        check_document(doc)
    publication_properties(doc,'线路工程','路径方案描述')
    check_document(doc)
    assert doc.core_properties.subject == '路径方案描述'


def test_question_can_explain_missing_evidence_without_giving_review_instructions():
    from road_description.workbench_assistant import answer_payload
    assert answer_payload(dict(answer='本节未提供部门复函。', sources=[]), {})['sources'] == []
    with pytest.raises(ValueError):
        answer_payload(dict(answer='请人工复核。',sources=[]),{})


def test_county_crossings_keep_both_edges_of_a_short_return():
    from road_description.quality_review import county_crossings

    def level(names, edges, ids):
        return dict(areas={k:dict(name=k) for k in names},
                    runs=[dict(start_m=a,end_m=b,labels=[key])
                          for a,b,key in zip(edges,edges[1:],ids)])
    profile=dict(county=level("甲乙",[0,500,1400,1620,3000],"甲乙甲乙"),
                 village=level("东西南",[0,900,1900,3000],"东西南"))
    events=county_crossings(profile)
    assert [e["station_m"] for e in events]==[500,1400,1620]
    assert [e["villages"] for e in events]==[["东"],["西"],["西"]]
    assert county_crossings({})==[]
