<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import ThresholdControl from '../ui/ThresholdControl.vue';
import { computed, ref, shallowRef, watch, onActivated, onBeforeUnmount } from 'vue';
import {
  ArrowLeft,
  Columns2,
  Images,
  Search,
  ScanSearch,
  Play,
  LoaderCircle,
  Square,
  RotateCcw,
  SlidersHorizontal,
  ChevronsRight,
  FolderPlus,
  Check,
  TriangleAlert,
  Focus,
} from '@lucide/vue';
import { api, asset, searchJob, date } from '../lib/api';
import { ui, modal, importFiles, warn, notify, refresh } from '../lib/workspace';
import type { Profile } from '../lib/types';
import {
  LIMIT,
  sourceOf,
  reference,
  version,
  compareRows,
  type Item,
  type Source,
  type Trial,
} from '../lib/bench';
import { copyProfile, describe } from '../lib/profiles';
import ProfilePicker from '../ui/ProfilePicker.vue';
import Pager from '../ui/Pager.vue';
import BenchResults from '../ui/BenchResults.vue';

const photos = computed(() => ui.jobs.filter((t) => t.state === 'done' && t.kind !== 'video'));
const byId = computed(() => new Map(photos.value.map((t) => [t.id, t])));
const demos = computed(() => ui.system?.examples.filter((s) => s.kind === 'image') || []);
const picked = ref<string[]>([]),
  query = ref(''),
  kind = ref(''),
  page = ref(1),
  size = 8;
const candidates = computed(() =>
  photos.value.filter(
    (t) =>
      searchJob(t, query.value) &&
      (!kind.value ||
        (kind.value === 'reviewed' && reference(t)) ||
        (kind.value === 'empty' && !t.plates.length) ||
        kind.value === t.kind),
  ),
);
const filtered = computed(() => candidates.value.slice((page.value - 1) * size, page.value * size));
const selected = computed(() =>
  picked.value.flatMap((id) => (byId.value.has(id) ? [byId.value.get(id)!] : [])),
);
const all = computed(
  () => !!candidates.value.length && candidates.value.every((t) => picked.value.includes(t.id)),
);
const pool = computed(() => selected.value.filter((t) => reference(t)).length);
watch([query, kind], () => (page.value = 1));
watch(photos, () => {
  picked.value = picked.value.filter((id) => byId.value.has(id));
});
function toggle() {
  const ids = candidates.value.map((t) => t.id);
  if (all.value) {
    const remove = new Set(ids);
    picked.value = picked.value.filter((id) => !remove.has(id));
    return;
  }
  const next = [...new Set([...picked.value, ...ids])];
  if (next.length > LIMIT) notify(tr('最多试算 {0} 份，已选前 {1} 份', LIMIT, LIMIT));
  picked.value = next.slice(0, LIMIT);
}
const syncing = ref(false),
  running = ref(false),
  building = ref(false),
  example = ref(false),
  stopping = ref(false);
const config = ref<Profile>(),
  samples = ref<Source[]>([]),
  items = shallowRef<Item[]>([]);
const index = ref(0);
const rows = computed(() => compareRows(items.value));
const outdated = computed(() =>
  samples.value.some(
    (s) => s.job && (!byId.value.has(s.job) || version(byId.value.get(s.job)!) !== s.version),
  ),
);
const remaining = computed(() => samples.value.length - items.value.length);
const failures = computed(() => items.value.filter((r) => r.error));
let ticket = 0;
function clear() {
  ticket++;
  syncing.value = false;
  running.value = false;
  stopping.value = false;
  config.value = undefined;
  samples.value = [];
  items.value = [];
}
async function begin(demo = false) {
  if (running.value || building.value || syncing.value) return;
  const profile = copyProfile(ui.benchProfile);
  let list: Source[];
  if (demo) {
    list = demos.value.map((s) => ({ key: s.id, sample: s.id, name: s.name, reference: null }));
  } else {
    // A review in another tab may have just completed between two polls.
    const ids = [...picked.value];
    const request = ++ticket;
    syncing.value = true;
    try {
      await refresh();
      if (ticket !== request) return;
      if (ids.some((id) => !byId.value.has(id)) || ids.join() !== picked.value.join()) {
        warn(tr('选中的素材已变化，请核对后再开始试算'));
        return;
      }
      list = ids.map((id) => sourceOf(byId.value.get(id)!));
    } catch (e) {
      warn(e);
      return;
    } finally {
      if (ticket === request) syncing.value = false;
    }
  }
  if (!list.length || list.length > LIMIT) return;
  clear();
  example.value = demo;
  config.value = profile;
  samples.value = list;
  window.scrollTo(0, 0);
  void run();
}
async function run(retry = false) {
  if (running.value || building.value || !config.value || outdated.value) return;
  const id = ++ticket;
  const profile = config.value;
  const done = new Map(items.value.filter((i) => !retry || !i.error).map((i) => [i.key, i]));
  running.value = true;
  stopping.value = false;
  try {
    for (const [n, source] of samples.value.entries()) {
      if (stopping.value || outdated.value || id !== ticket) break;
      if (done.has(source.key)) continue;
      index.value = n;
      let item: Item;
      try {
        const result = await api<Trial>('trials', {
          sample: source.sample,
          job: source.job,
          threshold: profile.threshold / 100,
          enhanced: profile.enhanced,
          plan: profile.plan,
        });
        item = { ...source, result };
      } catch (e) {
        item = { ...source, error: (e as Error).message };
      }
      if (id !== ticket) return;
      done.set(source.key, item);
      items.value = samples.value.flatMap((s) => (done.has(s.key) ? [done.get(s.key)!] : []));
    }
  } catch (e) {
    warn(e);
  } finally {
    if (id === ticket) {
      running.value = false;
      stopping.value = false;
    }
  }
}
onActivated(() => {
  if (ui.benchSelection) {
    if (building.value) {
      warn(tr('当前批次正在建立任务，请稍后再切换素材'));
      ui.benchSelection = null;
      return;
    }
    clear();
    picked.value = ui.benchSelection.filter((id) => byId.value.has(id)).slice(0, LIMIT);
    if (ui.benchSelection.length > LIMIT) notify(tr('本次已选取前 {0} 份图片', LIMIT));
    ui.benchSelection = null;
    kind.value = '';
    query.value = '';
    page.value = 1;
  }
});
onBeforeUnmount(() => {
  ticket++;
});
</script>

<template>
  <div class="bench">
    <template v-if="!config">
      <div class="bench-intro row">
        <div>
          <h2>{{ tr('用同一批照片比较识别效果') }}</h2>
          <small>{{
            tr('对照标准方案与自选方案，查看读数变化。试算不会新建任务或修改复核记录。')
          }}</small>
        </div>
        <button
          class="button button--outline"
          v-if="demos.length && photos.length"
          :disabled="syncing"
          @click="begin(true)"
        >
          <Play />{{ tr('试算 {0} 张示例', demos.length) }}
        </button>
      </div>
      <div class="bench-grid">
        <section class="card bench-choices">
          <header class="bar row">
            <Images />
            <h2>{{ tr('选择素材') }}</h2>
            <span class="counter">{{ selected.length }} / {{ LIMIT }}</span>
            <button class="link" v-if="picked.length" @click="picked = []">{{ tr('清空所选') }}</button>
          </header>
          <template v-if="photos.length">
            <div class="row bench-filter">
              <SearchField
                :placeholder="tr('搜索文件、点位或车牌')"
                v-model="query"
                :aria-label="tr('搜索试算素材')"
              />
              <select v-model="kind" :aria-label="tr('试算素材类型')">
                <option value="">{{ tr('所有图片与快照') }}</option>
                <option value="reviewed">{{ tr('有复核参照') }}</option>
                <option value="empty">{{ tr('原任务未检出') }}</option>
                <option value="image">{{ tr('图片') }}</option>
                <option value="camera">{{ tr('相机快照') }}</option>
              </select>
            </div>
            <div class="row bench-choose-all">
              <label class="row"
                ><input
                  type="checkbox"
                  :aria-label="tr('全选试算素材')"
                  :checked="all"
                  :disabled="!candidates.length"
                  @change="toggle"
                />{{ tr('全选筛选结果') }}</label
              >
              <small>{{ tr('已选 {0} 份，{1} 份有复核参照', selected.length, pool) }}</small>
            </div>
            <div v-for="t of filtered" :key="t.id" class="bench-pick">
              <label>
                <input
                  type="checkbox"
                  :aria-label="tr('试算 {0}', t.name)"
                  v-model="picked"
                  :value="t.id"
                  :disabled="picked.length >= LIMIT && !picked.includes(t.id)"
                />
                <img loading="lazy" :src="asset(t, 'thumb.jpg')" alt="" />
                <span
                  ><b class="ellipsis" :title="t.name">{{ t.name }}</b
                  ><small
                    >{{ date(t.created) }} · {{ t.context?.station || tr('未设点位') }}</small
                  ></span
                >
              </label>
              <span class="bench-truth" :class="{ verified: reference(t) }">{{
                reference(t)
                  ? tr('参照 {0} 个', reference(t)!.length)
                  : t.plates.length
                    ? tr('无参照')
                    : tr('未检出')
              }}</span>
              <button class="icon" :title="tr('在这张图上设置方案')" @click="modal('calibrate', t)">
                <Focus />
              </button>
            </div>
            <div v-if="!candidates.length" class="empty page-empty">
              <Search />{{ tr('没有符合条件的素材') }}
            </div>
            <Pager v-model="page" :total="candidates.length" :size="size" />
          </template>
          <div v-else class="bench-samples">
            <div class="bench-sample-grid">
              <figure v-for="s in demos" :key="s.id">
                <img :src="'/api/examples/' + s.id + '?thumb=1'" alt="" />
                <figcaption>{{ tr(s.name) }}</figcaption>
              </figure>
            </div>
            <strong>{{ tr('先用内置照片试一次') }}</strong>
            <small>{{
              tr('示例用于比较读数和耗时。导入自己的照片并逐项复核后，还可以检查漏读和多读。')
            }}</small>
            <div class="row">
              <button class="button button--outline" @click="importFiles([])">
                <FolderPlus />{{ tr('导入照片') }}
              </button>
              <button class="button button--primary" v-if="demos.length" @click="begin(true)">
                <Play />{{ tr('开始示例试算') }}
              </button>
            </div>
          </div>
        </section>
        <div class="bench-settings">
          <section class="card">
            <header class="bar row">
              <SlidersHorizontal />
              <h2>{{ tr('对比方案') }}</h2>
            </header>
            <div class="bench-options">
              <div class="bench-fixed row">
                <b>A</b>
                <div>
                  {{ tr('标准方案') }}<small>{{ tr('检测阈值 30% · 全画面检测') }}</small>
                </div>
              </div>
              <div class="bench-fixed chosen row">
                <b>B</b>
                <div>
                  {{ tr('当前方案') }}<small>{{ describe(ui.benchProfile) }}</small>
                </div>
              </div>
              <ProfilePicker
                :profile="ui.benchProfile"
                @pick="ui.benchProfile = $event"
                manage
                :label="tr('批量试算方案')"
              />
              <ThresholdControl id="bench-limit" v-model="ui.benchProfile.threshold" />
              <div class="row bench-checks">
                <label class="row"
                  ><input type="checkbox" v-model="ui.benchProfile.enhanced" />{{
                    tr('小车牌增强')
                  }}</label
                >
                <label class="row"
                  ><input type="checkbox" v-model="ui.benchProfile.plan.light" />{{
                    tr('暗光增强')
                  }}</label
                >
              </div>
              <small v-if="ui.benchProfile.plan.focus" class="bench-focus"
                >{{ tr('已套用重点区域，建议选择相同机位的素材。') }}
                <button class="link" @click="delete ui.benchProfile.plan.focus">
                  {{ tr('清除区域') }}
                </button>
              </small>
              <button
                v-if="selected.length"
                class="button button--outline"
                @click="modal('calibrate', selected[0])"
              >
                <ScanSearch />{{ tr('在首张素材上试算') }}
              </button>
              <button
                v-if="photos.length"
                class="button button--primary"
                :disabled="!selected.length || syncing"
                @click="begin(false)"
              >
                <LoaderCircle v-if="syncing" class="spin" /><Columns2 v-else />{{
                  syncing ? tr('正在核对复核结果') : tr('开始批量试算')
                }}{{ selected.length ? ' (' + selected.length + ')' : '' }}<ChevronsRight />
              </button>
            </div>
          </section>
          <small class="bench-help">{{
            tr(
              '已完成的图片和快照均可参与。所有有效车牌均已确认或修正的图片才有复核参照。比较结果保留到刷新或下一次试算。',
            )
          }}</small>
        </div>
      </div>
    </template>
    <template v-else>
      <header class="row bench-run">
        <button class="button button--outline" @click="clear" :disabled="running || building">
          <ArrowLeft />{{ tr('调整方案') }}
        </button>
        <div>
          <h2>
            {{ example ? tr('内置示例') : tr('所选素材') }} · {{ items.length }} / {{ samples.length }}
          </h2>
          <small>{{ tr('A 标准 30%') }} <span>→</span> B {{ describe(config) }}</small>
        </div>
        <span class="grow"></span>
        <button
          v-if="running"
          class="button button--outline"
          @click="stopping = true"
          :disabled="stopping"
        >
          <Square />{{ stopping ? tr('等待当前图片完成') : tr('停止试算') }}
        </button>
        <template v-else>
          <button v-if="!outdated && remaining" class="button button--primary" @click="run()">
            <Play />{{ tr('继续试算') }}
          </button>
          <button
            v-else-if="!outdated && failures.length"
            class="button button--outline"
            @click="run(true)"
          >
            <RotateCcw />{{ tr('重试失败项') }}
          </button>
          <button
            v-else-if="!outdated"
            class="button button--outline"
            @click="begin(example)"
            :disabled="building || syncing"
          >
            <RotateCcw />{{ tr('重新试算') }}
          </button>
          <button
            class="button button--primary"
            @click="importFiles([], copyProfile(config))"
            :disabled="building"
          >
            <FolderPlus />{{ tr('用此方案导入') }}
          </button>
        </template>
      </header>
      <div role="status" v-if="outdated" class="bench-alert row">
        <TriangleAlert />{{
          tr('来源任务或复核结果已变化。当前显示试算时的快照，请返回调整方案后重新试算。')
        }}
      </div>
      <div class="card bench-running" v-if="running">
        <div class="row">
          <LoaderCircle class="spin" /><span class="ellipsis">{{
            example ? tr(samples[index]?.name ?? '') : samples[index]?.name
          }}</span
          ><small>{{ tr('{0} 份已完成', items.length) }}</small>
        </div>
        <progress :max="samples.length" :value="items.length"></progress>
      </div>
      <small v-else-if="remaining && !outdated" class="row"
        ><Check />{{ tr('已停止，以下仅展示已处理的素材。') }}</small
      >
      <BenchResults
        v-if="rows.length"
        :rows="rows"
        :config="config"
        :demo="example"
        :busy="running || syncing"
        :stale="outdated"
        @building="building = $event"
      />
    </template>
  </div>
</template>
