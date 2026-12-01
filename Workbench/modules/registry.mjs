import {page as description} from './description/page.mjs';
import {page as comparison} from './comparison/page.mjs';
import {page as compliance} from './compliance/page.mjs';

export const reportPages = {description, comparison, compliance};
export const navigation = {
  comparison:'路径方案比选', compliance:'路径合规分析', description:'路径描述章节', letters:'协议征询函'
};
