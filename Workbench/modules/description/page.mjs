import {renderSample} from './sample.mjs';
import {chapterQuestions} from './questions.mjs';
import {loadTemplate} from '../../shared/template.mjs';

export const page = {
  renderSample,
  id: 'description',
  chapterQuestions,
  title: '路径描述',
  chapters: '3.3.1 推荐方案路径描述',
  summaryColumns: ['方案', '出线段描述'],
  render: await loadTemplate(new URL('./index.html', import.meta.url)),
};
