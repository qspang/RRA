import {spawn} from 'node:child_process';
import path from 'node:path';
import {resolveExportPython} from './python-runtime.mjs';
import {LETTER_TEMPLATES, validateLettersInput} from '../dist/letters-core.mjs';
import {TABLE_FIELDS} from '../dist/letter-table.mjs';

const agreementFields = [...TABLE_FIELDS, ['replySummary', '回函关键内容']];
const agreementWidths = [20, 32, 30, 22, 52, 20, 18, 38, 38, 20, 42];
const typeLabels = new Map(LETTER_TEMPLATES.map(({id,name}) => [id,name]));
const roundLabels = {first:'首次',repeat:'再次征询',revised:'路径调整后重新征询'};


export async function readLetterWorkbook(root, body) {
  if (!String(body.name || '').toLowerCase().endsWith('.xlsx')) throw new Error('请选择 .xlsx 文件；旧版 .xls 请先另存为 .xlsx');
  if (typeof body.base64 !== 'string' || body.base64.length > 8 * 1024 * 1024 || !/^[A-Za-z0-9+/]*={0,2}$/.test(body.base64)) throw new Error('Excel文件编码无效或超过6MB');
  const bytes = Buffer.from(body.base64, 'base64');
  if (!bytes.length || bytes.length > 6 * 1024 * 1024) throw new Error('Excel文件须为1字节至6MB');
  const python = await resolveExportPython(root);
  return await new Promise((resolve, reject) => {
    const child = spawn(python, [path.join(root, 'backend/read_letter_xlsx.py')], {stdio: ['pipe', 'pipe', 'pipe'], timeout: 20000});
    let output = '';
    child.stdout.setEncoding('utf8').on('data', chunk => { output += chunk; if (output.length > 5 * 1024 * 1024) child.kill(); });
    child.on('error', () => reject(new Error('无法读取Excel，请检查后端Python环境')));
    child.on('close', code => {
      try { const data = JSON.parse(output); if (code !== 0 || data.error) throw new Error(data.error || 'Excel解析失败'); resolve(data); }
      catch (error) { reject(new Error(error.message.startsWith('Unexpected') ? 'Excel文件损坏或格式不支持' : error.message)); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(bytes);
  });
}

export async function writeLetterWorkbook(root, {input}) {
  validateLettersInput(input, {allowEmpty:true});
  const rows = input.agreements.map(agreement => {
    const labels = {
      type: typeLabels.get(agreement.type),
      round: roundLabels[agreement.round],
      allowAlternatives: agreement.allowAlternatives ? '是' : '否',
    };
    return agreementFields.map(([key]) => {
      const value = String(labels[key] ?? agreement[key] ?? '');
      if (value.length > 12000) throw new Error('单元格文字不能超过12000字，请改用 JSON 导出');
      return value;
    });
  });
  const data = JSON.stringify({headers:agreementFields.map(([,label]) => label),rows,widths:agreementWidths});
  const python = await resolveExportPython(root);
  const bytes = await new Promise((resolve, reject) => {
    const child = spawn(python, [path.join(root, 'backend/write_letter_xlsx.py')], {stdio:['pipe','pipe','pipe'],timeout:20000});
    const chunks = [];
    let size = 0;
    child.stdout.on('data', chunk => {
      size += chunk.length;
      if (size > 6 * 1024 * 1024) child.kill();
      else chunks.push(chunk);
    });
    child.stderr.resume();
    child.on('error', () => reject(new Error('无法导出 Excel，请检查后端 Python 环境')));
    child.on('close', code => {
      if (code !== 0 || !size || size > 6 * 1024 * 1024) reject(new Error('协议清单 Excel 导出失败，请检查数据或改用 JSON 导出'));
      else resolve(Buffer.concat(chunks, size));
    });
    child.stdin.on('error', () => {});
    child.stdin.end(data, 'utf8');
  });
  return {name:'协议清单.xlsx',base64:bytes.toString('base64')};
}
