import {renderSample} from './sample.mjs';
import {loadTemplate} from '../../shared/template.mjs';

export const page = {
  renderSample,
  id: 'comparison',
  title: '方案比选',
  chapters: '3.3 路径方案比选',
  summaryColumns: ['指标', '北方案', '南方案'],
  render: await loadTemplate(new URL('./index.html', import.meta.url)),
};
