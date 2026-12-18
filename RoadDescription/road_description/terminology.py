"""Engineering language for presenting measured route/feature relationships."""
import re
from docx.oxml.ns import qn
from docx.parts.hdrftr import FooterPart, HeaderPart


RELATION_RULE = (
    '描述线路与地物的空间关系时，优先使用“跨越、穿越、临近、占用”。'
    '线路越过道路、铁路、河流或电力线用“跨越”；中心线进入保护区、保护范围等面域用“穿越”。'
    '隧道段不列入架空跨越。外侧经过按方位描述，实际进入或触及的对象不得写成避让。转角前后直连穿过而实线绕开，才可描述绕行。仅临近或延长线相交只能写经过方位，不推测选线意图。不得添加走不通、禁行规则、复核提示及投影术语。'
    '只有资料确认塔基或施工用地实际用地时才写“占用”。'
    '标题、图表、正文及审校建议均禁用“交叉”，角度称“跨越角”。'
)


ROUTE_RELATION_RULE = (
    '路径走向正文统一用“跨越”，包括面状地物。避让只采用事实清单明确给出的对象和方位。'
    '仅临近时写从哪一侧经过。不得把实际相交改成避让，不写规划管控类别、审批推断、交叉或复核用语。'
)


REVIEW_RELATION_RULE = (
    '区分章节口径。3.3.1路径走向对面状和线状地物均用“跨越”，比选、合规表中的面域长度仍用“穿越”。'
    '走向选取主要地标，规划管控类别保存在证据中，不作为走向地名。实际相交不得改写成避让或合规。'
    '只有shortcut可写避让。线路转前、转后在地物哪一侧，分别核对approach_side和departure_side，'
    '方向另看转后线路走向。若有真实地物或方向错误，仍应指出。'
)


def is_control_label(label):
    return bool(re.search(r"禁止建设区|禁止建设区域|禁建区|禁止通行区|禁行区|禁止开发区", "".join(label.split())))


def route_wording_issue(text):
    text = "".join(text.split())
    return is_control_label(text) or bool(re.search(
        r"穿越|绕开|绕过|绕行|绕至|绕经|短暂进入|返回|一片|折向[东西南北]{1,2}[，。]", text
    ))


def crossing_feature(category):
    """Physical infrastructure or watercourse, excluding its protection area."""
    if any(word in category for word in ('保护', '红线', '缓冲', '范围', '湿地', '公园')):
        return False
    return any(word in category for word in (
        '道路', '公路', '高速', '国道', '省道', '县道', '乡道', '铁路', '河流', '输电', '电力线',
    ))


def report_text(text):
    """Migrate unambiguous legacy phrases. Other ambiguous wording needs review."""
    return (text.replace('交叉跨越', '跨越')
            .replace('交叉角', '跨越角')
            .replace('邻近', '临近'))


_INTERNAL_TEXT = re.compile(
    r'交叉|复核|走不通|禁行规则|平面投影|隧道段投影|线位待核|线路待核|按沿线距离和走向核查|[（(]\d+处[）)]'
)


def internal_text(text):
    return _INTERNAL_TEXT.search(''.join(text.split())) is not None


def check_document(doc):
    """Check body, tables and existing headers/footers, including words split across runs."""
    roots = [doc.element.body]
    roots.extend(part.element for part in doc.part.related_parts.values()
                 if isinstance(part, (HeaderPart, FooterPart)))
    for root in roots:
        for paragraph in root.iter(qn('w:p')):
            text = ''.join(node.text or '' for node in paragraph.iter(qn('w:t')))
            if internal_text(text):
                raise ValueError(f'报告出现内部核查用语或禁用的空间关系术语，请核对来源或模板：{text[:120]}')
