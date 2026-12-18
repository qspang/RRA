"""Engineering language for presenting measured route/feature relationships."""
import re
from docx.oxml.ns import qn
from docx.parts.hdrftr import FooterPart, HeaderPart


PUBLICATION_RULE = (
    '对外报告、图表、改写和章节问答只写工程事实、依据、适用范围和限制。'
    '采用正式初步设计报告文体。不写人工复核、待做、未完成、待确认、提纲占位或资料催办。'
    '无调查数量时只说明范围和计量依据。无复函时说明涉及事项和书面意见的适用范围，不推定任何审批结果。'
    '资料不足时说明现有资料覆盖范围或结论依据，不得把未知写成没有影响、零工程量或已获批准。'
    '保留实测冲突和实际审批状态。'
)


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


# These checks apply to reader-facing content. Evidence, review logs and job
# states retain their original wording, including unresolved engineering issues.
_PROCESS_NOTE = re.compile(
    r'复核|人工(?:复审|校验|复验)|(?:人工|手工|内部|专人)(?:再|进行|逐项)?(?:复查|核对|核实|核查|核验|校核|确认|审查|审核|审校|审阅|检查)'
    r'|待(?:进一步|补充资料后)?(?:核|复查|审校|审阅|审核|确认|查证|校核|填写|完善|调查|查明)'
    r'|待补(?!偿)|待(?:专项设计|专项|设计资料|现场调查|现场|专业人员)确认'
    r'|(?:需|须|请|建议|有待)(?:由(?:相关|设计|专业|技术)人员)?(?:进一步|再次|现场|逐一|逐项|另行|进行)*'
    r'(?:核实|核验|核查|复查|核对|查证|补充资料|确认后再)'
    r'|(?:需|须|请)(?:进一步|再次|现场|逐项)确认|待(?:复审|校验|验证|查验)|待办事项|有待考证|需由人工|内部(?:意见|备注|校对)|(?:核查|审校|审核|校对)稿|核查结论与待办'
)


# Keep real decisions (e.g. “不同意”, “未获批准”) distinct from editorial placeholders.
_DRAFT_NOTE = re.compile(
    r'未(?:完成|做完|编制|填写|填报|生成|整理|完善|落实|补齐|补全)|尚待|有待(?:补|完善|落实|明确)'
    r'|待(?:做|办|处理|定(?!位)|完善|落实|明确|整理|编制|设计|提供|填|更新|勘查|调查|统计|取得|录入|校对|修改|修订|添加|收集|跟进)'
    r'|(?:需|须|请|应)(?:要|再|尽快|进一步|后续|另行|由甲方|由业主|进行|由设计人员|经设计人员)*(?:补齐|补全|补充|完善|核实|核查|核对|核验|复查)'
    r'|(?:尚无|暂无|暂缺|缺少|未提供|未取得|未收集|未列明|未归档|未收到|无有效)(?:已归档的|分项|沿线|部门|相关|有效|拆迁|林木|专业|专项|调查|设计|基础|工程|图层|完整)*(?:资料|记录|数据|复函|意见|清单|成果|报告)'
    r'|(?:资料|信息|数据|记录|调查表)(?:尚未提供|未提供|缺失|欠缺|待完善|不齐全|不完整|不足|为空|未列明)'
    r'|尚未(?:开展|收齐|收集|查明|明确|形成|编写|统计)|尚无(?:分项|已归档|相关)|待(?:交付|编写|填报|填充|商定|商议|落实|收齐|复审|复查)'
    r'|待(?:甲方|业主|设计单位|相关部门)(?:提供|补充|确认)|(?:暂未|尚未)(?:提供|收到|取得|归档)(?:有效|部门|相关)?(?:资料|数据|复函|意见)'
    r'|(?:线位|线路|方案)(?:走不通|不可行需调整)|未完待续|半成品|暂列空白|此处留空|待续|暂缺|另行填写'
    r'|审阅中|审核中|编写中|编辑中|整理中|生成中|暂未完成|草稿|初稿|样章|联调版|内部版|占位符|此处(?:插入|填写|略去)|后续补充|另行补充|资料缺口|未命名'
    r'|(?<![A-Za-z])(?:TODO|TBD|FIXME|XXX)(?![A-Za-z])|\{\{[^{}]{1,80}\}\}|\$\{[^{}]{1,80}\}', re.I
)


def review_instruction(text):
    # Interactive answers may explain the absence of a reply when asked about it.
    return bool(_PROCESS_NOTE.search(re.sub(r'[\s\u200b\ufeff]+', '', text)))


def process_note(text):
    compact = re.sub(r'[\s\u200b\ufeff]+', '', text)
    return bool(_PROCESS_NOTE.search(compact) or _DRAFT_NOTE.search(compact))


def feature_label(text):
    # Translate this category only in published material and retain the uncertainty.
    return text.replace('道路（补充，等级待核）', '道路')


_INTERNAL_TEXT = re.compile(
    r'交叉|走不通|禁行规则|平面投影|隧道段投影|按沿线距离和走向核查|[（(]\d+处[）)]'
)


def internal_text(text):
    return process_note(text) or _INTERNAL_TEXT.search(''.join(text.split())) is not None


def check_document(doc):
    """Check body, tables and existing headers/footers, including words split across runs."""
    for field in ('title','subject','comments','keywords','category'):
        if internal_text(getattr(doc.core_properties,field) or ''):
            raise ValueError(f'报告文件属性含内部工作用语：{field}')
    roots = [doc.element.body]
    roots.extend(part.element for part in doc.part.related_parts.values()
                 if isinstance(part, (HeaderPart, FooterPart)))
    for root in roots:
        for paragraph in root.iter(qn('w:p')):
            text = ''.join(node.text or '' for node in paragraph.iter(qn('w:t')))
            if internal_text(text):
                raise ValueError(f'报告出现内部核查用语或禁用的空间关系术语，请核对来源或模板：{text[:120]}')
