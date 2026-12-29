<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import AppearanceControls from './AppearanceControls.vue';
import HelpPane from './HelpPane.vue';
import ToggleField from './ToggleField.vue';
import ThresholdControl from './ThresholdControl.vue';
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import {
  X,
  Palette,
  Settings2,
  FolderInput,
  Keyboard,
  Download,
  Info,
  ShieldCheck,
  ChevronRight,
  Check,
  ScanSearch,
} from '@lucide/vue';
import {
  ui,
  appearancePreview,
  defaultAppearance,
  displayedAppearance,
  batchDialog,
  closeDialog,
  modal,
  system,
  retry,
  warn,
} from '../lib/workspace';
import { bytes, captureBasis, date, types } from '../lib/api';
import CommandPalette from './CommandPalette.vue';
import ImportPane from './ImportPane.vue';
import CapturePane from './CapturePane.vue';
import MemberPane from './MemberPane.vue';
import BundlePane from './BundlePane.vue';
import ReviewSession from './ReviewSession.vue';
import TaskPeek from './TaskPeek.vue';
import ZonePane from './ZonePane.vue';
import ClipPane from './ClipPane.vue';
import CountPane from './CountPane.vue';
import RegionPane from './RegionPane.vue';
import FramePane from './FramePane.vue';
import { gates } from '../lib/traffic';
import ExportPane from './ExportPane.vue';
import PlatePane from './PlatePane.vue';
import type { Profile, Segment, Plan } from '../lib/types';
import { describe, describeSpan, stamp, copyProfile } from '../lib/profiles';
import ProfilePicker from './ProfilePicker.vue';
import StudioPane from './StudioPane.vue';
const names = {
  import: tr('新建识别'),
  help: tr('快捷键与帮助'),
  settings: tr('识别设置'),
  appearance: tr('外观设置'),
  search: tr('搜索工作空间'),
  export: tr('导出结果'),
  edit: tr('复核车牌'),
  inspect: tr('识别详情'),
  info: tr('任务信息'),
  rerun: tr('重新识别'),
  calibrate: tr('配置批量试算方案'),
  uploads: tr('导入报告'),
  capture: tr('通行信息'),
  count: tr('过线计数设置'),
  zones: tr('区域分析设置'),
  clip: tr('剪辑片段'),
  session: tr('连续复核'),
  peek: tr('快速预览'),
  region: tr('框选识别'),
  frame: tr('视频截帧'),
  batch: tr('批量导出'),
  member: tr('车辆登记'),
  roster: tr('导入车辆名单'),
  '': '',
};
const appearance = ref({ ...displayedAppearance.value });
const choosingAppearance = ui.dialog === 'settings' || ui.dialog === 'appearance';
if (choosingAppearance) {
  watch(
    appearance,
    (draft) => {
      appearancePreview.value = { ...draft };
    },
    { deep: true },
  );
  onUnmounted(() => {
    appearancePreview.value = null;
  });
}
const headerIcons = {
  settings: Settings2,
  appearance: Palette,
  help: Keyboard,
  import: FolderInput,
  export: Download,
  info: Info,
  rerun: ScanSearch,
};
const headingIcon = computed(() =>
  !ui.tuning && Object.hasOwn(headerIcons, ui.dialog)
    ? headerIcons[ui.dialog as keyof typeof headerIcons]
    : null,
);
function resetDefaults() {
  preset({ threshold: 30, enhanced: false, plan: {} });
  if (choosingAppearance) appearance.value = { ...defaultAppearance };
}
const box = ref<HTMLElement>();
const confidence = ref(
  ui.dialog === 'rerun' ? Math.round((ui.target?.threshold ?? 0.3) * 100) : ui.threshold,
);
const busy = ref(false);
const enhanced = ref(!!ui.target?.enhanced);
const plan = ref<Plan>(
  copyProfile({ threshold: confidence.value, enhanced: enhanced.value, plan: ui.target?.plan || {} })
    .plan,
);
const segment = ref<Segment | null>(ui.target?.segment || null);
const profile = computed(() => ({
  threshold: confidence.value,
  enhanced: enhanced.value,
  plan: plan.value,
}));
const dialogTitle = computed(() => (ui.tuning ? tr('识别试算') : names[ui.dialog]));
function preset(p: Profile) {
  confidence.value = p.threshold;
  enhanced.value = p.enhanced;
  plan.value = p.plan;
}
function apply(p: Profile, s: Segment | null) {
  preset(p);
  segment.value = s;
}
function dismiss() {
  if (ui.tuning) ui.tuning = false;
  else closeDialog();
}
watch(
  () => ui.tuning,
  () =>
    nextTick(() => {
      if (box.value) {
        box.value.scrollTop = 0;
        box.value.focus({ preventScroll: true });
      }
    }),
);
const engine = computed(() => ui.system?.engine);
const info = computed(() => {
  const t = ui.target;
  if (!t) return [];
  return [
    [tr('文件名'), sampleTitle(t)],
    [tr('文件类型'), types[t.kind]],
    ...(t.inbox ? [[tr('收件目录'), t.inbox.folder || tr('根目录')]] : []),
    [tr('大小'), bytes(t.size)],
    [tr('时间'), date(t.created, true)],
    [tr('分辨率'), t.width ? t.width + ' × ' + t.height : '—'],
    ...(t.fps
      ? [
          [tr('帧率'), t.fps.toFixed(2) + ' fps'],
          [tr('总帧数'), t.frames],
        ]
      : []),
    [tr('检测阈值'), Math.round(t.threshold * 100) + '%'],
    [
      tr('识别方式'),
      !t.enhanced && !t.plan
        ? tr('标准')
        : describe({
            threshold: Math.round(t.threshold * 100),
            enhanced: !!t.enhanced,
            plan: t.plan || {},
          })
            .split(' · ')
            .slice(1)
            .join(' · '),
    ],
    ...(t.passes ? [[tr('单帧推理'), tr('{0} 次', t.passes)]] : []),
    ...(t.plan?.focus ? [[tr('重点区域'), t.plan.focus.map((n) => n / 100 + '%').join(' / ')]] : []),
    ...(t.segment
      ? [
          [tr('原视频'), tr('{0} 帧', t.segment.total)],
          [
            tr('识别时段'),
            tr('{0} · 从 {1} 开始', describeSpan(t.segment), stamp(t.segment.start, t.segment.fps)),
          ],
        ]
      : []),
    ...(t.context
      ? [
          [tr('点位'), t.context.station || '—'],
          [tr('通行方向'), gates[t.context.direction]],
          [tr('拍摄时间'), t.context.captured != null ? date(t.context.captured, true) : tr('未指定')],
          [tr('时间依据'), captureBasis(t)],
        ]
      : []),
    [tr('推理设备'), t.device || '—'],
    [tr('处理耗时'), t.elapsed == null ? '—' : t.elapsed + ' ms'],
    [tr('任务编号'), t.id],
    ...(t.frameSource
      ? [
          [tr('来源帧'), tr('第 {0} 帧 · {1} 秒', t.frameSource.frame + 1, t.frameSource.at.toFixed(3))],
          [tr('来源视频'), t.frameSource.job],
        ]
      : []),
    ...(t.models
      ? Object.keys(t.models)
          .sort()
          .reverse()
          .map((name) => [name.endsWith('.pt') ? tr('车牌检测') : tr('号码与颜色'), name])
      : []),
  ];
});
async function submit() {
  if (busy.value) return;
  busy.value = true;
  try {
    if (ui.dialog === 'rerun' && ui.target)
      await retry(ui.target, confidence.value / 100, enhanced.value, plan.value, segment.value);
    if (ui.dialog === 'settings') ui.threshold = confidence.value;
    if (choosingAppearance) Object.assign(ui, appearance.value);
    closeDialog();
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
function trap(e: KeyboardEvent) {
  if (e.key !== 'Tab') return;
  const els = Array.from(
    box.value!.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href],summary,[tabindex]'),
  ).filter((el) => el.tabIndex >= 0 && !el.matches(':disabled') && el.getClientRects().length);
  if (!els.length) {
    e.preventDefault();
    return;
  }
  const first = els[0],
    last = els[els.length - 1];
  if (e.shiftKey && (document.activeElement === first || document.activeElement === box.value)) {
    last.focus();
    e.preventDefault();
  } else if (!e.shiftKey && document.activeElement === last) {
    first.focus();
    e.preventDefault();
  }
}
onMounted(async () => {
  document.body.style.overflow = 'hidden';
  if (ui.dialog === 'settings') void system().catch(warn);
  // A sibling dialog cannot take focus behind the fullscreen viewer.
  if (document.fullscreenElement?.classList.contains('viewer')) {
    try {
      await document.exitFullscreen();
    } catch {
      if (document.fullscreenElement && box.value) {
        closeDialog();
        return;
      }
    }
  }
  await nextTick();
  const el = box.value?.querySelector<HTMLElement>('[data-focus]') || box.value;
  el?.focus({ preventScroll: true });
});
onUnmounted(() => {
  document.body.style.overflow = '';
});
</script>

<template>
  <div
    class="modal-layer"
    :class="{ 'appearance-layer': ui.dialog === 'appearance' }"
    @mousedown.self="dismiss"
  >
    <section
      class="dialog"
      :class="{
        'settings-dialog': ui.dialog === 'settings',
        'appearance-dialog': ui.dialog === 'appearance',
        'help-dialog': ui.dialog === 'help',
        'command-dialog': ui.dialog === 'search',
        'studio-dialog': ui.tuning || ui.dialog === 'calibrate',
        'session-dialog': ui.dialog === 'session',
        'peek-dialog': ui.dialog === 'peek',
        'zone-dialog': ui.dialog === 'zones',
        'clip-dialog': ui.dialog === 'clip',
        'count-dialog': ui.dialog === 'count',
        'region-dialog': ui.dialog === 'region',
        'intake-dialog': ui.dialog === 'import',
        'frame-dialog': ui.dialog === 'frame',
      }"
      role="dialog"
      aria-modal="true"
      :aria-label="dialogTitle"
      tabindex="-1"
      ref="box"
      @keydown="trap"
    >
      <header class="row" v-if="ui.dialog !== 'search' && ui.dialog !== 'peek'">
        <i v-if="headingIcon" class="dialog-symbol"><component :is="headingIcon" /></i>
        <h2>{{ dialogTitle }}</h2>
        <button class="icon" :title="ui.tuning ? tr('退出试算') : tr('关闭')" @click="dismiss">
          <X />
        </button>
      </header>
      <div class="dialog-content">
        <ImportPane v-if="ui.dialog === 'import' || ui.dialog === 'uploads'" />
        <StudioPane
          v-else-if="ui.dialog === 'calibrate' && ui.target"
          :profile="ui.benchProfile"
          :job="ui.target"
          @accept="
            ui.benchProfile = $event;
            closeDialog();
          "
        />
        <StudioPane
          v-else-if="ui.dialog === 'rerun' && ui.tuning && ui.target"
          :profile="profile"
          :job="ui.target"
          :segment="segment"
          @accept="apply"
        />
        <MemberPane v-else-if="ui.dialog === 'member' || ui.dialog === 'roster'" />
        <CapturePane v-else-if="ui.dialog === 'capture'" />
        <BundlePane v-else-if="ui.dialog === 'batch'" />
        <ReviewSession v-else-if="ui.dialog === 'session'" />
        <TaskPeek v-else-if="ui.dialog === 'peek' && ui.peekList" :list="ui.peekList" />
        <ClipPane
          v-else-if="ui.dialog === 'clip' && ui.target && ui.excerpt"
          :task="ui.target"
          :selection="ui.excerpt"
        />
        <ZonePane v-else-if="ui.dialog === 'zones' && ui.target" :task="ui.target" />
        <CountPane v-else-if="ui.dialog === 'count' && ui.target" :task="ui.target" />
        <FramePane v-else-if="ui.dialog === 'frame' && ui.target" :task="ui.target" />
        <RegionPane
          v-else-if="ui.dialog === 'region' && ui.target"
          :task="ui.target"
          :plate="ui.editPlate"
        />
        <ExportPane v-else-if="ui.dialog === 'export' && ui.target" :task="ui.target" />
        <PlatePane
          v-else-if="(ui.dialog === 'edit' || ui.dialog === 'inspect') && ui.target && ui.editPlate"
          :task="ui.target"
          :plate="ui.editPlate"
        />
        <CommandPalette v-else-if="ui.dialog === 'search'" />
        <template v-else-if="choosingAppearance || ui.dialog === 'rerun'">
          <div v-if="ui.dialog === 'rerun' && ui.target" class="rerun-picker">
            <button class="rerun-preview" @click="ui.tuning = true">
              <ScanSearch /><span
                >{{ ui.target.kind === 'video' ? tr('试算与选段') : tr('试算识别方案')
                }}<small>{{ tr('预览原始画面，比较阈值和增强效果') }}</small></span
              >
              <ChevronRight />
            </button>
            <ProfilePicker :profile="profile" :video="ui.target.kind === 'video'" @pick="preset" />
            <small v-if="plan.focus || plan.light">{{
              tr('{0}。保留全画面检测，额外补扫一次。', describe(profile))
            }}</small>
            <div v-if="segment" class="row">
              <small>{{ tr('仅分析原片{0} · 保留完整原片', describeSpan(segment)) }}</small>
              <button class="link" @click="segment = null">{{ tr('恢复整段') }}</button>
            </div>
          </div>
          <AppearanceControls v-if="choosingAppearance" v-model="appearance" />
          <ThresholdControl
            v-if="ui.dialog !== 'appearance'"
            id="sensitivity"
            v-model="confidence"
            :label="tr('车牌检测阈值')"
            ><small>{{
              tr(
                '调低可保留更多候选框，调高可减少误检。{0}',
                ui.dialog === 'rerun'
                  ? tr('重新识别会复制原始文件并创建独立任务，通行信息需单独设置。')
                  : tr('用于新建任务与相机，内置示例固定使用 30%。'),
              )
            }}</small></ThresholdControl
          >
          <div v-if="ui.dialog === 'rerun' && ui.target?.kind !== 'video'" class="enhance">
            <ToggleField v-model="enhanced">{{ tr('小车牌增强') }}</ToggleField>
            <small>{{
              tr('在原图上追加重叠分区识别，适合远景和高分辨率照片。新任务需要单独设置通行信息。')
            }}</small>
          </div>
          <template v-if="ui.dialog === 'settings' && engine">
            <div class="environment">
              <h3>{{ tr('本机推理环境') }}</h3>
              <dl class="details">
                <dt>{{ tr('推理设备') }}</dt>
                <dd>{{ engine.hardware || tr('首次推理后显示') }} {{ engine.device }}</dd>
                <dt>FFmpeg</dt>
                <dd>{{ ui.system?.ffmpeg ? tr('libx264 可用') : tr('需要支持 libx264 的 FFmpeg') }}</dd>
                <dt>{{ tr('磁盘可用') }}</dt>
                <dd>{{ bytes(ui.system?.available || 0) }}</dd>
              </dl>
              <details class="weight-check" :open="Object.values(engine.weights).some((m) => !m.valid)">
                <summary>
                  <ShieldCheck />{{ tr('模型文件核验') }}
                  <small
                    :class="
                      Object.values(engine.weights).every((m) => m.valid) ? 'tag done' : 'tag failed'
                    "
                    >{{
                      Object.values(engine.weights).every((m) => m.valid)
                        ? tr('全部通过')
                        : tr('存在异常')
                    }}</small
                  >
                  <ChevronRight />
                </summary>
                <div v-for="(m, name) in engine.weights" :key="name" class="weight">
                  <div class="row">
                    <b>{{ name }}</b><span v-if="m.valid" class="tag done"
                      ><Check />{{ tr('一致') }}</span
                    ><span v-else class="tag failed">{{ tr('异常') }}</span>
                  </div>
                  <small class="mono">SHA-256 {{ m.digest || tr('未找到文件') }}</small>
                </div>
              </details>
            </div>
            <small>{{
              tr(
                '识别和存储均在本机进行。同一台电脑上访问此服务的浏览器共享任务。移入回收站的任务可在「存储与备份」中恢复或永久删除。',
              )
            }}</small>
          </template>
          <footer>
            <button class="button button--outline" @click="resetDefaults">{{ tr('恢复默认值') }}</button>
            <button class="button button--primary" :disabled="busy" @click="submit">
              {{
                ui.dialog === 'rerun'
                  ? tr('开始识别')
                  : ui.dialog === 'appearance'
                    ? tr('应用外观')
                    : tr('保存设置')
              }}
            </button>
          </footer>
        </template>
        <HelpPane v-else-if="ui.dialog === 'help'" />
        <template v-else-if="ui.dialog === 'info' && ui.target">
          <dl class="details">
            <template v-for="[name, value] in info" :key="name"
              ><dt>{{ name }}</dt>
              <dd>{{ value }}</dd></template
            >
          </dl>
          <footer>
            <button
              class="button button--outline"
              v-if="!ui.target.sample"
              @click="batchDialog('capture', [ui.target])"
            >
              {{ tr('通行信息') }}
            </button>
            <a class="button button--outline" :href="'/api/jobs/' + ui.target.id + '/source'" download>{{
              ui.target.segment ? tr('下载完整原视频') : tr('下载源文件')
            }}</a><button class="button button--primary" @click="modal('settings')">
              {{ tr('模型与设备') }}
            </button>
          </footer>
        </template>
      </div>
    </section>
  </div>
</template>
