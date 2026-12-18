import {renderSample} from './sample.mjs';
import {loadTemplate} from '../../shared/template.mjs';

export const page = {
  renderSample,
  id: 'compliance',
  title: '合规分析',
  chapters: '3.4.8–3.4.11 · 3.5',
  summaryColumns: ['方案', '方案类别', '主要跨越', '穿越生态敏感区'],
  render: await loadTemplate(new URL('./index.html', import.meta.url)),
  documents: {upper:'北方案', lower:'南方案'},
  firstChapter: '3.4.8.1',
};
