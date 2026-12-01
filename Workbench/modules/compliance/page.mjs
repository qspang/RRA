import {renderSample} from './sample.mjs';
import {loadTemplate} from '../../shared/template.mjs';

export const page = {
  renderSample,
  id: 'compliance',
  title: '合规分析',
  chapters: '3.4.8–3.4.11 · 3.5',
  summaryColumns: ['方案', '核查结果', '冲突事项', '正文组织'],
  render: await loadTemplate(new URL('./index.html', import.meta.url)),
  documents: {upper:'北方案', lower:'南方案'},
  firstChapter: '3.4.8.1',
};
