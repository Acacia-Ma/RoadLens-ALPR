import type { Page } from './types';

// These names also supply the small bilingual index for Ctrl+K.
export const pageNames: Record<Page, string> = {
  desk: '识别工作台',
  camera: '实时相机',
  queue: '任务中心',
  library: '车牌档案',
  lookup: '以牌查车',
  review: '复核中心',
  stats: '数据统计',
  flow: '车流分析',
  bench: '批量试算',
  registry: '车辆名单',
  visits: '通行记录',
  storage: '存储与备份',
  inbox: '自动收件',
};

export const sections: { name: string; items: Page[] }[] = [
  { name: '工作空间', items: ['desk', 'camera', 'queue', 'inbox', 'bench'] },
  { name: '车辆管理', items: ['library', 'lookup', 'review', 'registry'] },
  { name: '分析与存储', items: ['visits', 'flow', 'stats', 'storage'] },
];

export const actionNames = {
  create: '新建识别',
  settings: '识别设置',
  appearance: '外观设置',
  light: '切换到浅色主题',
  dark: '切换到深色主题',
  help: '快捷键与帮助',
};
