<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { ask } from '../lib/confirmation';
import EmptyArt from '../ui/EmptyArt.vue';
import { ref, computed, watch, onMounted, onUnmounted } from 'vue';
import {
  Inbox,
  Copy,
  FolderOpen,
  Plus,
  Trash2,
  RefreshCw,
  Pause,
  Play,
  Settings2,
  ArrowUpRight,
  LoaderCircle,
  FileCheck2,
  Clock3,
  CopyCheck,
  AlertCircle,
  ChevronDown,
} from '@lucide/vue';
import { api, date, label } from '../lib/api';
import type { Direction, TaskState, Profile } from '../lib/types';
import ProfilePicker from '../ui/ProfilePicker.vue';
import { describe } from '../lib/profiles';
import { gates } from '../lib/traffic';
import { copy, notify, openJob, stations, warn } from '../lib/workspace';
import Pager from '../ui/Pager.vue';
interface Rule {
  profile?: Profile;
  folder: string;
  station: string;
  direction: Direction;
}
interface Options {
  version: number;
  enabled: boolean;
  threshold: number;
  readTime: boolean;
  dedupe: boolean;
  enhanced: boolean;
  channels: Rule[];
}
interface Receipt {
  ref: string;
  job: string | null;
  name: string;
  folder: string;
  state: 'added' | 'duplicate' | 'error';
  reason: string;
  recognition: TaskState | null;
  updated: number;
  trashed: boolean;
}
interface Status {
  root: string;
  config: Options;
  interval: number;
  scanned: number | null;
  checking: boolean;
  error: string;
  waiting: number;
  counts: Partial<Record<Receipt['state'], number>>;
  events: Receipt[];
}
const status = ref<Status>(),
  draft = ref<Options>(),
  origin = ref(''),
  show = ref(true),
  error = ref(''),
  busy = ref(false),
  checking = ref(false);
const page = ref(1),
  filter = ref(''),
  q = ref('');
const size = 8;
const dirty = computed(() => JSON.stringify(draft.value) !== origin.value);
const stale = computed(() => draft.value?.version !== status.value?.config.version);
const enabled = computed(() => !!status.value?.config.enabled);
const summary = computed(() => [
  { name: tr('等待稳定'), total: status.value?.waiting || 0, icon: Clock3, shade: 'amber' },
  { name: tr('已收取'), total: status.value?.counts.added || 0, icon: FileCheck2, shade: 'green' },
  { name: tr('重复跳过'), total: status.value?.counts.duplicate || 0, icon: CopyCheck, shade: 'blue' },
  { name: tr('收件异常'), total: status.value?.counts.error || 0, icon: AlertCircle, shade: 'red' },
]);
const events = computed(
  () =>
    status.value?.events.filter(
      (e) =>
        (!filter.value || e.state === filter.value) &&
        (e.folder + '/' + e.name).toLocaleLowerCase().includes(q.value.trim().toLocaleLowerCase()),
    ) || [],
);
const visible = computed(() => events.value.slice((page.value - 1) * size, page.value * size));
function reset() {
  if (!status.value) return;
  origin.value = JSON.stringify(status.value.config);
  draft.value = JSON.parse(origin.value);
}
let ticket = 0,
  timer = 0;
function merge(data: Status, force = false) {
  const first = !status.value;
  const update = first || force || (!dirty.value && data.config.version !== draft.value?.version);
  status.value = data;
  error.value = '';
  if (first) show.value = !data.config.enabled;
  if (update) reset();
}
async function reload() {
  if (busy.value) return;
  const id = ++ticket;
  try {
    const data = await api<Status>('inbox');
    if (ticket === id) merge(data);
  } catch (e) {
    if (ticket === id) error.value = (e as Error).message;
  }
}
function add() {
  if (!draft.value || draft.value.channels.length >= 12) return;
  draft.value.channels.push({ folder: '', station: '', direction: 'unknown' });
}
async function save(on: boolean) {
  if (busy.value || !draft.value || !status.value) return;
  const pausing = enabled.value && !on;
  const config = pausing ? status.value.config : draft.value;
  if (on && !enabled.value) {
    if (
      !(await ask({
        title: tr('启用自动收件？'),
        message: tr(
          '系统会创建已配置的目录，识别其中已有和新增的图片、视频，并保留原文件。服务重启后会继续收取。',
        ),
        detail: status.value.root + ' · ' + config.channels.length + tr(' 条规则'),
        action: tr('启用收件'),
      }))
    )
      return;
    if (draft.value !== config || config.version !== status.value.config.version) {
      warn(tr('收件规则已更新，请核对后重新启用'));
      return;
    }
  }
  const edits = pausing && dirty.value;
  busy.value = true;
  ticket++;
  try {
    const result = await api<Status>('inbox', { ...config, enabled: on });
    if (edits) {
      draft.value.version = result.config.version;
      draft.value.enabled = false;
      origin.value = JSON.stringify(result.config);
      status.value = result;
    } else {
      merge(result, true);
      show.value = !on;
    }
    notify(
      pausing
        ? tr('已暂停收件，已入队任务会继续处理')
        : on
          ? tr('收件规则已生效')
          : tr('已保存收件规则'),
    );
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
    void reload();
  }
}
async function scan(retry?: string) {
  if (!enabled.value || checking.value) return;
  checking.value = true;
  try {
    await api('inbox/scan', retry ? { retry } : {});
    notify(retry ? tr('已安排重查该文件') : tr('已请求检查目录，等待文件稳定后收取'));
    await reload();
  } catch (e) {
    warn(e);
  } finally {
    checking.value = false;
  }
}
watch([filter, q], () => {
  page.value = 1;
});
onMounted(() => {
  void reload();
  timer = window.setInterval(() => {
    if (!document.hidden) void reload();
  }, 3000);
});
onUnmounted(() => {
  clearInterval(timer);
  ticket++;
});
</script>
<template>
  <section class="inbox-page">
    <p v-if="error" class="caution">
      {{ error }} <button class="link" @click="reload">{{ tr('重试') }}</button>
    </p>
    <template v-if="status && draft">
      <div class="card inbox-config">
        <div class="inbox-title row">
          <div class="inbox-ico"><Inbox /></div>
          <div class="inbox-name">
            <h2 class="row">
              {{ tr('文件夹收件') }}
              <b class="tag" :class="{ done: enabled }">{{
                enabled ? (status.checking ? tr('扫描中') : tr('运行中')) : tr('已关闭')
              }}</b>
            </h2>
            <small v-if="enabled">{{
              tr(
                '每 {0} 秒扫描 · {1}',
                status.interval,
                status.scanned ? tr('上次检查 {0}', date(status.scanned, true)) : tr('等待首次扫描'),
              )
            }}</small>
            <small v-else>{{ tr('启用后由本机服务收取，关闭浏览器后仍会运行。') }}</small>
          </div>
          <div class="grow"></div>
          <button
            class="button button--outline"
            v-if="enabled"
            :disabled="busy || checking || status.checking"
            @click="scan()"
          >
            <RefreshCw :class="{ spin: checking || status.checking }" />{{ tr('立即检查') }}
          </button>
          <button v-if="enabled" class="button button--primary" :disabled="busy" @click="save(false)">
            <Pause />{{ tr('暂停收件') }}
          </button>
          <button v-else class="button button--primary" :disabled="busy || stale" @click="save(true)">
            <Play />{{ dirty ? tr('保存并启用') : tr('启用收件') }}
          </button>
        </div>
        <div class="inbox-root row">
          <FolderOpen /><span class="mono">{{ status.root }}</span>
          <button class="link" @click="copy(status.root)" :title="tr('复制收件目录')">
            <Copy />{{ tr('复制路径') }}
          </button>
        </div>
        <div v-if="status.error && enabled" class="caution">{{ systemText(status.error) }}</div>
        <div class="row inbox-sub">
          <button class="link" :aria-expanded="show" @click="show = !show">
            <Settings2 />{{ tr('收件规则') }} <b>{{ draft.channels.length }}</b><ChevronDown
              :class="{ expanded: show }"
            />
          </button>
          <span v-if="dirty" class="tag pending">{{ tr('修改未保存') }}</span>
          <small v-else>{{ tr('只读取指定目录下的图片和视频，保留源文件。') }}</small>
        </div>
        <div v-if="!show" class="row inbox-badges">
          <span v-for="r in status.config.channels" :key="r.folder"
            >{{ r.folder || tr('根目录') }} · {{ r.station || tr('无点位') }} · {{ gates[r.direction]
            }}{{ r.profile ? ' · ' + describe(r.profile) : '' }}</span
          >
        </div>
        <div class="inbox-form" v-if="show">
          <small>{{
            tr(
              '每条规则对应一个目录。子目录留空会读取根目录直属文件。启用时自动创建目录，已存在的文件也会入队。不同方向使用不同子目录即可自动配对。',
            )
          }}</small>
          <datalist id="known-stations">
            <option v-for="s in stations" :key="s" :value="s"></option>
          </datalist>
          <div v-for="(r, i) in draft.channels" :key="i" class="inbox-rule">
            <label
              >{{ tr('子目录')
              }}<input
                class="input"
                v-model="r.folder"
                maxlength="32"
                :placeholder="tr('留空为根目录')"
                :aria-label="tr('子目录 {0}', i + 1)"
            /></label>
            <label
              >{{ tr('点位名称')
              }}<input
                class="input"
                v-model="r.station"
                list="known-stations"
                maxlength="40"
                :placeholder="tr('如南区停车场')"
                :aria-label="tr('收件点位 {0}', i + 1)"
            /></label>
            <label
              >{{ tr('通行方向')
              }}<select v-model="r.direction" :aria-label="tr('收件方向 {0}', i + 1)">
                <option value="unknown">{{ tr('未指定') }}</option>
                <option value="in">{{ tr('入口') }}</option>
                <option value="out">{{ tr('出口') }}</option>
              </select></label
            >
            <div class="inbox-profile">
              <label>{{ tr('识别方案') }}</label>
              <ProfilePicker
                global
                :label="tr('收件方案 {0}', i + 1)"
                :profile="r.profile"
                @pick="r.profile = $event"
                @reset="delete r.profile"
              />
            </div>
            <button
              class="icon remove"
              :title="tr('移除规则')"
              :disabled="draft.channels.length <= 1"
              @click="draft.channels.splice(i, 1)"
            >
              <Trash2 />
            </button>
          </div>
          <button class="link" @click="add" :disabled="draft.channels.length >= 12">
            <Plus />{{ tr('添加收件目录') }}
          </button>
          <div class="inbox-options">
            <label class="row"
              ><input type="checkbox" v-model="draft.readTime" />{{ tr('读取拍摄时间') }}</label
            >
            <label class="row"
              ><input type="checkbox" v-model="draft.dedupe" />{{ tr('同目录内容去重') }}</label
            >
            <label class="row"
              ><input type="checkbox" v-model="draft.enhanced" />{{ tr('小车牌增强') }}</label
            >
            <label class="row"
              >{{ tr('检测阈值')
              }}<input type="range" min="5" max="95" v-model.number="draft.threshold" /><b
                >{{ draft.threshold }}%</b
              ></label
            >
          </div>
          <small>{{
            tr(
              '指定方案的目录独立使用该方案的阈值和增强选项，其他目录沿用上方设置。小车牌增强仅对照片生效。优先读取照片 EXIF，再按文件名时间（如 20261226_143005）识别。无法确定时留空。去重按同目录的完整文件内容判断，重复文件名更新后会重新检查。',
            )
          }}</small>
          <div v-if="stale" class="caution">{{ tr('另一个窗口已更新规则，请重新加载后再编辑。') }}</div>
          <div class="row inbox-save">
            <small>{{
              tr('更改规则只影响之后的收件。建议先写入临时文件，完成后改成正式扩展名。')
            }}</small>
            <button v-if="dirty || stale" class="link" @click="reset">
              {{ stale ? tr('重新加载') : tr('撤销修改') }}
            </button>
            <button
              class="button button--outline"
              :disabled="!dirty || stale || busy"
              @click="save(enabled)"
            >
              <LoaderCircle v-if="busy" class="spin" />{{ tr('保存规则') }}
            </button>
          </div>
        </div>
      </div>
      <div class="inbox-metrics metric-band">
        <div v-for="s in summary" :key="s.name" class="card row">
          <i :class="s.shade"><component :is="s.icon" /></i>
          <div>
            <span>{{ s.name }}</span><strong>{{ s.total }}</strong>
          </div>
        </div>
      </div>
      <section class="card inbox-recent">
        <div class="bar row">
          <h2>{{ tr('最近收件') }}</h2>
          <div class="grow"></div>
          <SearchField v-model="q" :placeholder="tr('搜索文件名、目录')" />
          <select :aria-label="tr('收件状态')" v-model="filter">
            <option value="">{{ tr('全部状态') }}</option>
            <option value="added">{{ tr('已收取') }}</option>
            <option value="duplicate">{{ tr('重复跳过') }}</option>
            <option value="error">{{ tr('收件异常') }}</option>
          </select>
        </div>
        <template v-if="visible.length">
          <article v-for="e in visible" :key="e.ref" class="inbox-entry">
            <div>
              <b class="ellipsis" :title="e.name">{{ e.name }}</b><small class="ellipsis"
                >{{ e.folder || tr('根目录') }} · {{ date(e.updated, true) }}</small
              >
            </div>
            <span v-if="e.state === 'added'" class="tag" :class="e.trashed ? '' : e.recognition">{{
              e.trashed ? tr('回收站') : e.recognition ? label[e.recognition] : tr('已移除')
            }}</span>
            <span v-else class="tag" :class="e.state === 'error' ? 'failed' : 'pending'">{{
              e.state === 'error' ? tr('收件异常') : tr('重复跳过')
            }}</span>
            <small>{{
              systemText(e.reason) ||
              (e.trashed
                ? tr('可在回收站恢复')
                : e.recognition === 'failed'
                  ? tr('请查看任务错误')
                  : e.job
                    ? tr('已加入任务中心')
                    : tr('已永久删除'))
            }}</small>
            <button v-if="e.job" class="link" @click="openJob(e.job)">
              {{ tr('查看任务') }}<ArrowUpRight />
            </button>
            <button
              v-else-if="e.state === 'error' && enabled"
              class="link"
              @click="scan(e.ref)"
              :disabled="checking"
            >
              <RefreshCw />{{ tr('重试') }}
            </button>
          </article>
          <Pager v-model="page" :size="size" :total="events.length" />
        </template>
        <div class="empty inbox-none" v-else>
          <EmptyArt :kind="status.events.length ? 'search' : 'queue'" /><strong>{{
            status.events.length
              ? tr('没有匹配记录')
              : enabled
                ? tr('等待文件写入')
                : tr('还没有收件记录')
          }}</strong
          ><span>{{
            status.events.length
              ? tr('尝试调整筛选条件。')
              : tr('启用后，把图片或视频放入对应目录。连续两次检查文件稳定后会自动入队。')
          }}</span>
        </div>
      </section>
      <small>{{
        tr(
          '按文件路径统计最近一次收件状态，列表显示最近 60 条。收取成功后由识别队列处理。暂停收件不会取消已排队的任务。',
        )
      }}</small>
    </template>
    <div v-else-if="!error" class="empty"><LoaderCircle class="spin" />{{ tr('读取收件设置…') }}</div>
  </section>
</template>
