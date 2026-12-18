from pathlib import Path
from zipfile import ZipFile
from docx import Document
from road_description.document import create_template,paragraph


def test_template_has_editable_text_and_reference_font_contract(tmp_path):
    path=tmp_path/'template.docx'
    create_template(path,{'project_title':'测试','page_start':17})
    doc=Document(path);paragraph(doc,'3.3.1 北方案路径',heading=True)
    paragraph(doc,'向西行进约2.5km。');doc.save(path)
    loaded=Document(path)
    assert any('2.5km' in p.text for p in loaded.paragraphs)
    with ZipFile(path) as archive:
        xml=archive.read('word/document.xml').decode()
        assert '宋体' in xml and 'Times New Roman' in xml
        assert 'w:start="17"' in xml
        assert 'w:line="480"' in xml


def test_renderer_does_not_claim_stale_pdf_as_new_success(tmp_path):
    from road_description.document import render_pdf
    docx=tmp_path/'report.docx';Document().save(docx)
    stale=tmp_path/'report.pdf';stale.write_bytes(b'old pdf')
    binary=tmp_path/'empty-renderer.sh'
    binary.write_text('#!/bin/sh\nexit 0\n');binary.chmod(0o755)
    result=render_pdf(docx,str(binary))
    assert result['status']=='failed'
    assert stale.read_bytes()==b'old pdf'


def test_forbidden_relation_detected_in_table_and_header():
    import pytest
    from road_description.terminology import check_document, report_text

    for placement in ('table', 'header'):
        doc = Document()
        paragraph = (doc.add_table(1, 1).cell(0, 0).paragraphs[0] if placement == 'table'
                     else doc.sections[0].header.paragraphs[0])
        paragraph.add_run('线路交')
        paragraph.add_run('叉位置')
        with pytest.raises(ValueError, match='空间关系术语'):
            check_document(doc)
    assert report_text('交叉跨越配合停电，设计交叉角待核') == '跨越配合停电，设计跨越角待核'


def test_publication_wording_in_every_chapter_and_footer():
    import pytest
    from road_description.terminology import check_document

    for section, phrase in [
        ('3.3.2 综合技术经济比较', '终端塔位置待核实'),
        ('3.4.8.1 主要跨越', '请设计人员人工核验'),
        ('3.4.8.2 停电方案', '停电方案待补'),
        ('3.4.9 沿线拆迁情况', '仍需进一步核实'),
        ('3.4.10 林木砍伐情况', '有待现场确认'),
        ('3.4.11 对生态敏感点的影响', '需逐项核对'),
        ('3.5 协议情况', '内 部 审 校 意 见'),
        ('合册', '人工复\u200b核'),
    ]:
        doc = Document()
        doc.add_heading(section)
        p = doc.sections[0].footer.paragraphs[0] if section == '合册' else doc.add_paragraph()
        p.add_run(phrase[:3])
        p.add_run(phrase[3:])
        with pytest.raises(ValueError, match='内部核查用语'):
            check_document(doc)


def test_publication_keeps_real_limitations_and_approval_status():
    from road_description.terminology import check_document, feature_label
    from report_agents.route_compliance.agent import design_text, ecological_measure, crossing_conflict_note

    doc = Document()
    for text in [
        '主管部门不同意该方案。施工时段以调度部门批复为准。',
        '涉及人工林和人工湿地。林地占用须经主管部门审批。',
        '沿线涉及待补偿的地块，工程量以实地调查结果为准。',
        design_text(None),
        design_text({'status':'confirmed_input','input':{'span_m':500}}),
        feature_label('道路（补充，等级待核）'),
        ecological_measure({'inside_length_m':10,'rule':{'cross_forbidden':True}}),
        crossing_conflict_note(dict(angle_status='conflict',label='甲线',event_id='A',
                                   start_m=2000,angle_deg=40,minimum_angle_deg=45)),
    ]:
        doc.add_paragraph(text)
    check_document(doc)
    assert doc.paragraphs[-3].text == '道路'
    assert '冲突' in doc.paragraphs[-2].text
    assert '40.00°' in doc.paragraphs[-1].text and '45°' in doc.paragraphs[-1].text
