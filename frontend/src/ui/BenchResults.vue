<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { computed, ref, watch, onBeforeUnmount } from 'vue';
import {
  ArrowDownToLine,
  ChevronDown,
  ChevronRight,
  ArrowUpRight,
  AlertTriangle,
  FolderPlus,
  Check,
  LoaderCircle,
  Square,
  Info,
  ArrowRight,
} from '@lucide/vue';
import { api, asset, displayNumber, downloadCsv, percent, bytes } from '../lib/api';
import { ui, openJob, openDemo, notify, warn, refresh, navigate } from '../lib/workspace';
import { totals, trialCsv, version, type RecordRow } from '../lib/bench';
import type { Profile, Task } from '../lib/types';
import { describe, methods } from '../lib/profiles';
import Pager from './Pager.vue';
const props = defineProps<{
  rows: RecordRow[];
  config: Profile;
  demo: boolean;
  busy: boolean;
  stale: boolean;
}>();
const emit = defineEmits<{ building: [value: boolean] }>();
const stats = computed(() => totals(props.rows));
const hasRef = computed(() => stats.value.labeled > 0);
const tasks = computed(() => new Map(ui.jobs.map((j) => [j.id, j])));
const tab = ref('all'),
  search = ref(''),
  expanded = ref(''),
  page = ref(1),
  size = 8;
const sides = ['before', 'after'] as const;
const filters = computed(() =>
  [
    ['all', tr('全部')],
    ['changed', tr('读数变化')],
    ['miss', tr('与参照不符')],
    ['empty', tr('当前未检出')],
    ['repeat', tr('重复或冲突')],
    ['error', tr('试算失败')],
  ].map(([id, label]) => ({ id, label, count: props.rows.filter((row) => accept(row, id)).length })),
);
function accept(r: RecordRow, id: string) {
  if (id === 'all') return true;
  if (id === 'changed') return !!r.changed;
  if (id === 'miss') return r.after && !r.after.equal;
  if (id === 'empty') return r.result && !r.result.after.plates.length;
  if (id === 'repeat') return r.repeat || r.conflict;
  return !!r.error;
}
const filtered = computed(() =>
  props.rows.filter((r) => {
    if (!accept(r, tab.value)) return false;
    const q = search.value.trim().toUpperCase();
    return (
      !q ||
      [
        r.name,
        ...(r.reference || []),
        ...sides.flatMap((k) => r.result?.[k].plates.map((p) => p.number) || []),
      ].some((v) => v.toUpperCase().includes(q))
    );
  }),
);
const visible = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const checked = ref<string[]>([]),
  confirming = ref(false),
  building = ref(false),
  stop = ref(false);
const created = ref(new Map<string, string>()),
  errors = ref(new Map<string, string>());
const selected = computed(() =>
  filtered.value.filter((r) => checked.value.includes(r.key) && canSave(r)),
);
const needed = computed(() =>
  selected.value.reduce((n, r) => n + (tasks.value.get(r.key)?.size || 0), 0),
);
function canSave(r: RecordRow) {
  return (
    !!r.job &&
    !!r.result &&
    !r.conflict &&
    !r.repeat &&
    !created.value.has(r.key) &&
    !props.busy &&
    !props.stale &&
    tasks.value.has(r.key)
  );
}
const selectable = computed(() => filtered.value.filter(canSave));
const all = computed(
  () => !!selectable.value.length && selected.value.length === selectable.value.length,
);
function toggle() {
  checked.value = all.value ? [] : selectable.value.map((r) => r.key);
  confirming.value = false;
}
watch([tab, search], () => {
  page.value = 1;
  expanded.value = '';
  checked.value = [];
  confirming.value = false;
});
watch(
  () => props.stale,
  () => {
    confirming.value = false;
    checked.value = [];
  },
);
watch(
  () => props.busy,
  (v) => {
    if (v) {
      checked.value = [];
      confirming.value = false;
    }
  },
);
onBeforeUnmount(() => {
  stop.value = true;
});
async function build() {
  if (
    props.demo ||
    !confirming.value ||
    building.value ||
    !selected.value.length ||
    props.busy ||
    props.stale
  )
    return;
  const targets = selected.value.slice();
  const batch = crypto.randomUUID();
  building.value = true;
  emit('building', true);
  stop.value = false;
  let n = 0;
  try {
    await refresh();
    for (const r of targets) {
      if (stop.value || props.stale) break;
      const t = tasks.value.get(r.key);
      if (!t || version(t) !== r.version) break;
      try {
        const job = await api<Task>('jobs/' + r.job + '/retry', {
          batch,
          threshold: props.config.threshold / 100,
          enhanced: props.config.enhanced,
          plan: props.config.plan,
          digest: r.result!.digest,
        });
        n++;
        created.value.set(r.key, job.id);
        errors.value.delete(r.key);
      } catch (e) {
        errors.value.set(r.key, (e as Error).message);
      }
    }
    await refresh();
    notify(tr('已新建 {0}', n) + ' / ' + targets.length + tr(' 个识别任务'));
  } catch (e) {
    warn(e);
  } finally {
    building.value = false;
    emit('building', false);
    confirming.value = false;
    checked.value = checked.value.filter((id) => !created.value.has(id));
  }
}
function summaryCsv() {
  const s = stats.value;
  downloadCsv(tr('试算汇总'), [
    [
      tr('方案'),
      tr('去重图片数'),
      tr('重复数'),
      tr('冲突组数'),
      tr('失败数'),
      tr('有参照图片数'),
      tr('参照号码数'),
      tr('检测数'),
      tr('整图吻合数'),
      tr('命中'),
      tr('缺少'),
      tr('多出'),
      tr('已排除冷启动的计时样本数'),
      tr('计时样本总耗时 ms'),
    ],
    ...sides.map((k) => [
      k === 'before' ? tr('标准 30%') : describe(props.config),
      s.count,
      s.duplicates,
      s.conflicts,
      s.failures,
      s.labeled,
      s.refs,
      s[k].detections,
      ...(hasRef.value ? [s[k].exact, s[k].found, s[k].missing, s[k].extra] : ['', '', '', '']),
      s.timed,
      s.timed ? s[k].ms : '',
    ]),
  ]);
}
function labels(numbers: string[]) {
  return numbers.map((n) => displayNumber(n) || tr('未读出')).join(tr('、'));
}
function outcome(r: RecordRow) {
  if (r.error) return tr('试算失败');
  if (r.conflict) return tr('参照冲突');
  if (r.repeat) return tr('重复素材');
  if (r.after) return r.after.equal ? tr('整图吻合') : tr('需核对');
  return r.changed ? tr('读数变化') : tr('读数相同');
}
</script>
<template>
  <div class="bench-report">
    <section class="bench-summary">
      <article v-for="k of sides" :key="k" class="card" :class="{ new: k === 'after' }">
        <div class="bench-fixed row">
          <b>{{ k === 'before' ? 'A' : 'B' }}</b>
          <strong>{{ k === 'before' ? tr('标准方案') : tr('当前方案') }}</strong>
          <small>{{
            tr('平均 {0} / 图', stats.timed ? Math.round(stats[k].ms / stats.timed) + ' ms' : '—')
          }}</small>
        </div>
        <div class="bench-metrics">
          <span
            ><strong>{{ stats[k].detections }}</strong
            >{{ tr('检出框') }}</span
          >
          <span
            ><strong>{{ hasRef ? stats[k].found + ' / ' + stats.refs : '—' }}</strong
            >{{ tr('号码命中') }}</span
          >
          <span
            ><strong>{{ hasRef ? stats[k].missing : '—' }}</strong
            >{{ tr('缺少') }}</span
          >
          <span
            ><strong>{{ hasRef ? stats[k].extra : '—' }}</strong
            >{{ tr('多出') }}</span
          >
          <span
            ><strong>{{ hasRef ? stats[k].exact + ' / ' + stats.labeled : '—' }}</strong
            >{{ tr('整图吻合') }}</span
          >
        </div>
      </article>
    </section>
    <details class="bench-note">
      <summary>
        <Info />{{
          tr(
            '去重后 {0} 份 · {1} 份读数变化 · {2} {3}{4} {5}',
            stats.count,
            stats.changes,
            hasRef ? tr('{0} 份可对照复核', stats.labeled) : tr('暂无复核参照'),
            stats.duplicates ? ' · ' + stats.duplicates + tr(' 份重复') : '',
            stats.conflicts ? ' · ' + stats.conflicts + tr(' 组冲突') : '',
            stats.failures ? ' · ' + stats.failures + tr(' 份失败') : '',
          )
        }}
        <ChevronDown />
      </summary>
      <p>
        {{
          tr(
            '检出框按成功试算的不同源文件汇总。相同文件优先保留带参照的一份，复核号码冲突时整组不做命中比较。相同方案复用一次推理，两组平均耗时均排除加载模型的那张图。并发识别会影响耗时。',
          )
        }}
      </p>
      <p>
        {{
          tr(
            '参照只取全部有效车牌均已复核的图片。按完整号码和出现次数配对，忽略位置和顺序。读错一位会缺少一个参照号并多出一个读数。没有参照时只显示读数变化。请确认没有漏标后再判断方案效果。',
          )
        }}
      </p>
    </details>
    <section class="card bench-list">
      <header class="bar row">
        <h2>{{ tr('图片对比') }}</h2>
        <span class="grow"></span>
        <button class="link" @click="summaryCsv" :disabled="busy">
          <ArrowDownToLine />{{ tr('汇总 CSV') }}
        </button>
        <button
          class="link"
          @click="downloadCsv(tr('试算明细'), trialCsv(filtered, config))"
          :disabled="!filtered.length || busy"
        >
          <ArrowDownToLine />{{ tr('明细 CSV') }}
        </button>
      </header>
      <div class="bench-filters">
        <div class="row">
          <SearchField
            :aria-label="tr('查找试算结果')"
            :placeholder="tr('搜索文件或车牌')"
            v-model="search"
            :disabled="building"
          />
          <small>{{ tr('汇总不含号码。明细包含当前筛选的文件名和车牌。') }}</small>
        </div>
        <div class="row bench-tabs">
          <button
            v-for="f in filters"
            :key="f.id"
            :aria-pressed="tab === f.id"
            @click="tab = f.id"
            :disabled="building || (!f.count && tab !== f.id)"
          >
            {{ f.label }} {{ f.count }}
          </button>
        </div>
      </div>
      <div v-if="!demo && !busy && !stale && rows.some((r) => r.result)" class="bench-create">
        <div class="row">
          <label class="row"
            ><input
              type="checkbox"
              :disabled="!selectable.length || building"
              :checked="all"
              :indeterminate="!!selected.length && !all"
              @change="toggle"
              :aria-label="tr('全选可重新识别的图片')"
            />{{ tr('选择可识别项') }}</label
          >
          <button v-if="created.size" class="link" @click="navigate('queue')">
            {{ tr('已提交 {0} 份', created.size) }}<ArrowRight />
          </button>
          <span class="grow"></span>
          <button
            v-if="!building"
            class="button button--outline"
            :disabled="!selected.length"
            @click="confirming = !confirming"
          >
            <FolderPlus />{{ tr('按方案 B 识别 ({0})', selected.length) }}
          </button>
          <button v-else class="button button--outline" :disabled="stop" @click="stop = true">
            <Square />{{ tr('停止后续提交') }}
          </button>
        </div>
        <div v-if="confirming && selected.length" class="bench-confirm">
          <p>
            {{
              tr(
                '将复制 {0} 个源文件（{1}），另存为新任务并计入档案。保留原任务，复核、名单提醒处理状态和通行信息不随新任务复制。重复或参照冲突的图片不参与提交。',
                selected.length,
                bytes(needed),
              )
            }}
          </p>
          <button class="button button--primary" @click="build" :disabled="building">
            <LoaderCircle v-if="building" class="spin" /><Check v-else />{{
              building ? tr('提交中') : tr('确认创建新任务')
            }}
          </button>
        </div>
      </div>
      <div v-if="!visible.length" class="empty page-empty">{{ tr('当前筛选下没有结果') }}</div>
      <article
        v-for="r of visible"
        :key="r.key"
        class="bench-record"
        :class="{ expanded: expanded === r.key }"
      >
        <div class="bench-row">
          <input
            v-if="!demo"
            type="checkbox"
            v-model="checked"
            :value="r.key"
            :disabled="building || !canSave(r)"
            :aria-label="tr('重新识别 {0}', r.sample ? tr(r.name) : r.name)"
          />
          <button
            class="bench-main"
            @click="expanded = expanded === r.key ? '' : r.key"
            :aria-expanded="expanded === r.key"
          >
            <span class="bench-file">
              <img
                v-if="r.sample || tasks.has(r.key)"
                :src="r.sample ? '/api/examples/' + r.sample + '?thumb=1' : asset(r.key, 'thumb.jpg')"
                alt=""
                loading="lazy"
              />
              <span
                ><b class="ellipsis">{{ r.sample ? tr(r.name) : r.name }}</b>
                <small class="ellipsis">{{
                  r.reference ? tr('参照 {0}', labels(r.reference)) : tr('无复核参照')
                }}</small>
              </span>
            </span>
            <template v-if="r.result">
              <span v-for="k of sides" :key="k" class="bench-candidates">
                <small
                  >{{ k === 'before' ? 'A' : 'B' }} · {{ r.result[k].elapsed }} ms{{
                    k === 'before' && r.result.cold
                      ? tr(' · 冷启动')
                      : k === 'after' && r.result.reused
                        ? tr(' · 复用')
                        : ''
                  }}</small
                >
                <b class="ellipsis">{{
                  labels(r.result[k].plates.map((p) => p.number)) || tr('未检出')
                }}</b>
              </span>
            </template>
            <span v-else class="bench-failure">{{ systemText(r.error) }}</span>
            <span
              class="bench-outcome"
              :class="{
                good: r.after?.equal,
                warn: r.conflict || r.error || (r.after && !r.after.equal),
                different: r.changed && !r.after,
              }"
              >{{ outcome(r) }}</span
            >
            <ChevronDown v-if="expanded === r.key" /><ChevronRight v-else />
          </button>
        </div>
        <div v-if="errors.has(r.key)" class="bench-failure row">
          <AlertTriangle />{{ errors.get(r.key) }}
        </div>
        <button
          v-if="created.has(r.key) && tasks.has(created.get(r.key)!)"
          class="link bench-created"
          @click="openJob(created.get(r.key)!)"
        >
          <Check />{{ tr('查看新任务') }}
        </button>
        <div v-if="expanded === r.key" class="bench-expand">
          <div class="row">
            <small v-if="r.reference">{{ tr('复核参照　{0}', labels(r.reference)) }}</small>
            <small v-else>{{ tr('无复核参照，仅比较读数') }}</small>
            <button
              class="link"
              v-if="r.sample || tasks.has(r.key)"
              @click="r.sample ? openDemo(r.sample) : openJob(r.key)"
            >
              <ArrowUpRight />{{ r.sample ? tr('查看示例') : tr('查看原任务') }}
            </button>
          </div>
          <small v-if="r.conflict">{{
            tr('同一源文件有多组不同的复核号码，本组不计入命中统计。')
          }}</small>
          <small v-else-if="r.repeat">{{
            tr('与「{0}」的文件内容相同，已从统计中去重。', r.repeat)
          }}</small>
          <div v-if="r.result" class="bench-detail">
            <div v-for="k of sides" :key="k">
              <h3>
                {{ k === 'before' ? tr('A　标准方案') : tr('B　当前方案')
                }}<small>{{ tr('{0} 次推理', r.result[k].passes) }}</small>
              </h3>
              <div class="row" v-for="p in r.result[k].plates" :key="p.idx">
                <img v-if="p.crop" :src="p.crop" :alt="tr('车牌裁图')" />
                <div>
                  <b>{{ displayNumber(p.number) || tr('未读出') }}</b>
                  <small>{{
                    tr(
                      '{0} · 检测 {1} · 文字 {2}',
                      methods[p.method || 'full'],
                      percent(p.score),
                      percent(p.ocr),
                    )
                  }}</small>
                </div>
              </div>
              <small v-if="!r.result[k].plates.length">{{ tr('未检出车牌') }}</small>
              <small v-if="r.result[k].plates.length > 4">{{ tr('仅显示前 4 幅裁图') }}</small>
              <small v-if="r[k]?.missing.length" class="bench-failure">{{
                tr('缺少　{0}', labels(r[k]!.missing))
              }}</small>
              <small v-if="r[k]?.extra.length" class="bench-failure">{{
                tr('多出　{0}', labels(r[k]!.extra))
              }}</small>
            </div>
          </div>
        </div>
      </article>
      <Pager v-model="page" :total="filtered.length" :size="size" />
    </section>
  </div>
</template>
