import { api } from './api';
import type { Frame, Task } from './types';
import { measure, type ProgressMessage, type AnalysisRequest } from './flow';

const send = (data: ProgressMessage) => self.postMessage(data);
async function examine(id: string, rule: AnalysisRequest['rule']) {
  const t = await api<Task>('jobs/' + id);
  const timeline = await api<Frame[]>('jobs/' + id + '/assets/timeline.json');
  return measure(t, timeline, rule);
}
self.onmessage = async ({ data }: MessageEvent<AnalysisRequest>) => {
  // Read one recording at a time. Only the results leave this worker.
  for (const { id, name } of data.jobs) {
    try {
      send({ result: await examine(id, data.rule) });
    } catch (e) {
      send({ issue: { id, name, error: e instanceof Error ? e.message : '无法分析这段视频' } });
    }
  }
};
