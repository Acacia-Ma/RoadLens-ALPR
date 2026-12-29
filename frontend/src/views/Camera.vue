<script setup lang="ts">
import { tr } from '../lib/i18n';

import ToggleField from '../ui/ToggleField.vue';
import PlateReadout from '../ui/PlateReadout.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import ThresholdControl from '../ui/ThresholdControl.vue';
import { computed, ref, onUnmounted, onMounted } from 'vue';
import {
  Camera,
  Video,
  Square,
  Pause,
  Play,
  Info,
  Copy,
  ShieldCheck,
  History,
  Image as Picture,
  LoaderCircle,
} from '@lucide/vue';
import { api, ApiError, asset, date, displayNumber } from '../lib/api';
import {
  ui,
  copy,
  warn,
  notify,
  refresh,
  openJob,
  running,
  memberIndex,
  editMember,
} from '../lib/workspace';
import type { Task, LiveFrame, Profile } from '../lib/types';
import ProfilePicker from '../ui/ProfilePicker.vue';
import { focusStyle, copyProfile } from '../lib/profiles';
import Marks from '../ui/Marks.vue';
import { blankCapture, expired } from '../lib/traffic';
import CaptureFields from '../ui/CaptureFields.vue';
const source = ref(blankCapture());
function match(number: string) {
  const m = memberIndex.value.get(number);
  return m ? (expired(m) ? tr('已过期') : m.group) : '';
}

const media = ref<HTMLVideoElement>();
const active = ref(false),
  opening = ref(false),
  saving = ref(false);
const automatic = ref(false);
const rate = ref(0);
let frames: number[] = [];
const devices = ref<MediaDeviceInfo[]>([]);
const selected = ref('');
const settings = ref<Profile>({ threshold: ui.threshold, enhanced: false, plan: {} });
let lastProfile: Profile;
function applySettings(data: FormData, s: Profile) {
  data.set('threshold', String(s.threshold / 100));
  if (s.enhanced) data.set('enhanced', '1');
  data.set('plan', JSON.stringify(s.plan));
}
const result = ref<LiveFrame>();
const frameSize = computed(() => {
  const ratio = (result.value?.width || 16) / (result.value?.height || 9);
  const relative = ratio / (16 / 9);
  return { width: Math.min(relative, 1) * 100 + '%', height: Math.min(1 / relative, 1) * 100 + '%' };
});
const last = ref<File>();
const message = ref('');
const cameraTasks = computed(() => ui.jobs.filter((t) => t.kind === 'camera').slice(0, 6));
let stream: MediaStream | null = null;
let session = 0;
let prev = new Set<string>();
const saved = new Map<string, number>();
const canvas = document.createElement('canvas');
const frozen = ref('');
const hovered = ref(-1);
const selectedPlate = ref(-1);
const cards = ref<HTMLElement>();
// Each freeze invalidates any frame still being encoded or analysed, even across a quick resume.
let revision = 0;
function resetLoop() {
  revision++;
  frames = [];
  rate.value = 0;
  prev.clear();
  hovered.value = selectedPlate.value = -1;
}
function releaseFrame() {
  if (frozen.value) URL.revokeObjectURL(frozen.value);
  frozen.value = '';
  result.value = last.value = undefined;
  resetLoop();
}
function freeze() {
  if (!active.value || frozen.value || !last.value || !result.value) return;
  frozen.value = URL.createObjectURL(last.value);
  resetLoop();
}
function focusPlate(idx: number, reveal = false) {
  if (!frozen.value) freeze();
  selectedPlate.value = selectedPlate.value === idx ? -1 : idx;
  if (reveal && selectedPlate.value !== -1) {
    cards.value
      ?.querySelector<HTMLElement>('[data-idx="' + idx + '"]')
      ?.scrollIntoView({ block: 'nearest' });
  }
}
const focus = computed(() => (frozen.value ? lastProfile : settings.value).plan.focus);
const currentTime = computed(() =>
  last.value ? new Date(last.value.lastModified).toLocaleTimeString('zh-CN', { hour12: false }) : '',
);
async function enumerate() {
  if (!navigator.mediaDevices?.enumerateDevices) return;
  const list = await navigator.mediaDevices.enumerateDevices();
  devices.value = list.filter((x) => x.kind === 'videoinput' && x.deviceId);
  if (!devices.value.some((d) => d.deviceId === selected.value)) selected.value = '';
}
function stop() {
  session++;
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
  if (media.value) media.value.srcObject = null;
  opening.value = active.value = automatic.value = false;
  releaseFrame();
}
async function saveFrame(file: File) {
  if (saving.value) return false;
  saving.value = true;
  try {
    const data = new FormData();
    data.append('camera', '1');
    data.append(
      'context',
      JSON.stringify({ ...source.value, captured: file.lastModified, timeSource: 'camera' }),
    );
    data.append('file', file);
    applySettings(data, lastProfile);
    await api<Task>('jobs', data);
    void refresh().catch(warn);
    notify(tr('快照已加入任务中心'));
    return true;
  } catch (e) {
    automatic.value = false;
    warn(e);
    return false;
  } finally {
    saving.value = false;
  }
}
async function read(token: number) {
  const frameRevision = revision;
  const stale = () => token !== session || revision !== frameRevision || document.hidden;
  const video = media.value!;
  const w = Math.min(1600, video.videoWidth);
  if (!w || !video.videoHeight) return;
  canvas.width = w;
  canvas.height = Math.round((w * video.videoHeight) / video.videoWidth);
  canvas.getContext('2d')!.drawImage(video, 0, 0, w, canvas.height);
  const captured = Date.now();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.93));
  if (!blob || stale()) return;
  const frame = new File([blob], tr('相机-{0}', captured) + '.jpg', {
    type: 'image/jpeg',
    lastModified: captured,
  });
  const data = new FormData();
  data.set('file', frame);
  const profile = copyProfile(settings.value);
  applySettings(data, profile);
  let current: LiveFrame;
  try {
    current = await api<LiveFrame>('live', data);
  } catch (e) {
    // A second local preview may still be finishing a frame.
    if (stale() || (e instanceof ApiError && e.status === 409)) return;
    throw e;
  }
  if (stale()) return;
  if (JSON.stringify(copyProfile(settings.value)) !== JSON.stringify(profile)) {
    prev.clear();
    return;
  }
  lastProfile = profile;
  frames.push(performance.now());
  if (frames.length > 12) frames.shift();
  rate.value =
    frames.length < 2 ? 0 : (1000 * (frames.length - 1)) / Math.max(1, frames.at(-1)! - frames[0]);
  result.value = current;
  last.value = frame;
  const numbers = current.plates.map((p) => p.number).filter(Boolean);
  const now = Date.now();
  if (
    automatic.value &&
    !document.hidden &&
    numbers.some((n) => prev.has(n) && now - (saved.get(n) || 0) > 45000)
  ) {
    if ((await saveFrame(frame)) && token === session) numbers.forEach((n) => saved.set(n, now));
    if (stale()) return;
  }
  prev = new Set(numbers);
}
async function start() {
  if (active.value || opening.value) return;
  opening.value = true;
  const token = ++session;
  message.value = '';
  try {
    if (!navigator.mediaDevices?.getUserMedia)
      throw Error(tr('当前浏览器无法访问相机，请使用本机地址并允许相机权限'));
    const input = await navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 1280 },
        height: { ideal: 720 },
        ...(selected.value ? { deviceId: { exact: selected.value } } : { facingMode: 'environment' }),
      },
      audio: false,
    });
    if (session !== token) {
      input.getTracks().forEach((t) => t.stop());
      return;
    }
    stream = input;
    active.value = true;
    const video = media.value!;
    video.srcObject = stream;
    await video.play();
    await enumerate().catch(() => {});
    if (session !== token) return;
    const deviceId = stream.getVideoTracks()[0]?.getSettings()?.deviceId;
    selected.value = devices.value.find((d) => d.deviceId === deviceId)?.deviceId || '';
    opening.value = false;
    while (token === session) {
      if (!stream?.active) throw Error(tr('摄像头连接已断开'));
      const begin = performance.now();
      if (!document.hidden && !frozen.value) await read(token);
      else {
        frames = [];
        prev.clear();
      }
      // Serial requests bound memory. Allow file analysis extra GPU time while the queue is busy.
      const interval = document.hidden ? 500 : frozen.value ? 120 : running.value.length ? 250 : 100;
      const delay = Math.max(15, interval - (performance.now() - begin));
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  } catch (e) {
    if (session !== token) return;
    message.value =
      e instanceof DOMException ? tr('无法打开相机，请检查设备与浏览器授权。') : (e as Error).message;
    stop();
  }
}
function refreshDevices() {
  void enumerate().catch(() => {});
}
onMounted(() => {
  refreshDevices();
  navigator.mediaDevices?.addEventListener?.('devicechange', refreshDevices);
  window.addEventListener('pagehide', stop);
});
onUnmounted(() => {
  stop();
  navigator.mediaDevices?.removeEventListener?.('devicechange', refreshDevices);
  window.removeEventListener('pagehide', stop);
});
</script>

<template>
  <div class="live">
    <div class="page-controls row camera-actions">
      <div class="row source-select">
        <Video aria-hidden="true" />
        <select :aria-label="tr('视频设备')" v-model="selected" :disabled="active || opening">
          <option value="">{{ active ? tr('当前摄像头') : tr('默认摄像头') }}</option>
          <option v-for="(d, i) in devices" :key="d.deviceId" :value="d.deviceId">
            {{ d.label || tr('摄像头 {0}', i + 1) }}
          </option>
        </select>
      </div>
      <span class="grow"></span>
      <span class="row camera-privacy" v-if="!active && !opening"
        ><ShieldCheck />{{ tr('本机处理，不自动保存') }}</span
      >
      <button class="button button--outline" v-if="opening" @click="stop">{{ tr('取消开启') }}</button>
      <div v-else-if="active" class="row capture-actions">
        <button
          class="button button--outline"
          :disabled="!last"
          @click="frozen ? releaseFrame() : freeze()"
        >
          <Play v-if="frozen" /><Pause v-else />{{ frozen ? tr('继续分析') : tr('定格画面') }}
        </button>
        <button
          class="button button--primary"
          :disabled="!last || saving"
          @click="last && saveFrame(last)"
        >
          <LoaderCircle v-if="saving" class="spin" /><Camera v-else />{{ tr('保存快照') }}
        </button>
        <button class="button button--danger" @click="stop"><Square />{{ tr('停止采集') }}</button>
      </div>
    </div>
    <div class="workspace-layout">
      <div class="visual-column">
        <div class="camera-view" :class="{ standby: !active }">
          <div v-show="active" class="camera-canvas" :style="frameSize">
            <video ref="media" v-show="!frozen" playsinline muted disablepictureinpicture></video>
            <img v-if="frozen" :src="frozen" :alt="tr('已定格的识别画面')" class="frozen-image" />
            <div v-if="focus" class="camera-focus" :style="focusStyle(focus)"></div>
            <Marks
              v-if="result"
              :height="result.height!"
              :width="result.width!"
              :plates="result.plates"
              mode="annotated"
              :selected="selectedPlate"
              :hovered="hovered"
              @highlight="hovered = $event"
              @pick="focusPlate($event, true)"
            />
          </div>
          <div v-if="!active" class="camera-welcome">
            <div class="focus-corners" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
            <div class="camera-symbol" aria-hidden="true">
              <LoaderCircle v-if="opening" class="spin" /><Video v-else />
            </div>
            <strong>{{ opening ? tr('等待相机授权') : tr('实时车牌识别') }}</strong>
            <p role="status">
              {{
                message ||
                (opening
                  ? tr('请在浏览器中允许访问所选设备。')
                  : tr('将车辆对准镜头，自动识别车牌并匹配车辆名单。'))
              }}
            </p>
            <button class="button button--primary" v-if="!opening" @click="start">
              <Video />{{ tr('开启相机') }}
            </button>
          </div>
          <div v-else class="live-label" :class="{ paused: frozen }">
            <template v-if="frozen"
              ><Pause />{{ tr('已定格 · {0} · 相机仍开启', currentTime) }}</template
            >
            <template v-else>
              <i class="led ok"></i
              >{{
                result
                  ? result.width +
                    ' × ' +
                    result.height +
                    ' · ' +
                    result.elapsed +
                    ' ms' +
                    (rate ? ' · ' + rate.toFixed(1) + tr(' 帧/秒') : '')
                  : tr('等待识别')
              }}
            </template>
          </div>
        </div>
        <section class="card capture-options">
          <div class="wide profile-strip">
            <label>{{ tr('相机方案') }}</label>
            <ProfilePicker :profile="settings" @pick="settings = $event" :label="tr('相机识别方案')" />
            <small v-if="settings.enhanced || settings.plan.focus || settings.plan.light">{{
              tr('增强会增加每帧耗时。保存快照沿用本帧实际参数。')
            }}</small>
          </div>
          <ThresholdControl id="liveThreshold" v-model="settings.threshold" />
          <div>
            <ToggleField v-model="automatic" :disabled="!active">{{ tr('自动保存新号码') }}</ToggleField>
            <small>{{ tr('连续两次读到相同号码时保存整帧。同号间隔 45 秒。') }}</small>
          </div>
          <details class="capture-more wide">
            <summary>
              {{ tr('快照通行信息') }} <small>{{ source.station || tr('选填 · 使用采集时间') }}</small>
            </summary>
            <CaptureFields v-model="source" hide-time />
          </details>
        </section>
      </div>
      <section class="card results">
        <header class="results-heading row">
          <h2>{{ frozen ? tr('定格画面') : tr('当前画面') }}</h2>
          <b class="counter">{{ result?.plates.length || 0 }}</b>
          <span class="grow"></span>
          <span class="row live-status" :class="{ online: active && !frozen, paused: frozen }">
            <i></i
            >{{ opening ? tr('连接中') : frozen ? tr('已定格') : active ? tr('分析中') : tr('未开启') }}
          </span>
        </header>
        <div v-if="result?.plates.length" class="results-scroll" ref="cards">
          <article
            class="result"
            v-for="p in result.plates"
            :key="p.idx"
            :data-idx="p.idx"
            :data-plate-color="p.color"
            :class="{ highlighted: hovered === p.idx, 'is-selected': selectedPlate === p.idx }"
            @pointerenter="hovered = p.idx"
            @pointerleave="hovered = -1"
            @click="focusPlate(p.idx)"
          >
            <div class="row result-title">
              <span class="ordinal mono">{{ String(p.idx + 1).padStart(2, '0') }}</span>
              <button
                class="plate-number"
                :title="frozen ? tr('定位车牌') : tr('定格并定位车牌')"
                :aria-pressed="selectedPlate === p.idx"
              >
                {{ displayNumber(p.number) }}
              </button>
              <button class="icon" :title="tr('复制号码')" v-if="p.number" @click.stop="copy(p.number)">
                <Copy />
              </button>
            </div>
            <PlateReadout :plate="p">
              <button
                v-if="match(p.number)"
                class="match-info"
                :data-kind="match(p.number)"
                @click.stop="editMember(p.number)"
              >
                <span>{{ tr('{0} · 名单匹配', tr(match(p.number))) }}</span><small class="ellipsis">{{
                  memberIndex.get(p.number)?.note
                }}</small>
              </button>
            </PlateReadout>
          </article>
        </div>
        <div class="empty grow live-empty" v-else>
          <EmptyArt kind="search" />
          <strong>{{
            frozen ? tr('本帧未检测到车牌') : active ? tr('正在等待车辆') : tr('等待相机画面')
          }}</strong>
          <span>{{
            active
              ? tr('请确保车牌完整、清晰，且位于识别范围内。')
              : tr('检测到车牌后，这里会显示号码、局部图和名单匹配结果。')
          }}</span>
        </div>
        <footer class="result-options">
          <Info /><small>{{
            frozen
              ? tr('已暂停分析和自动保存。快照使用定格时的画面与参数。')
              : active
                ? tr('点击车牌可定格画面。离开此页会关闭相机。')
                : tr('离开此页会关闭相机，切换标签页时暂停分析。')
          }}</small>
        </footer>
      </section>
    </div>
    <div class="card recent">
      <header class="bar row">
        <History />
        <h2>{{ tr('最近快照') }}</h2>
      </header>
      <div class="snapshots" v-if="cameraTasks.length">
        <button v-for="t in cameraTasks" :key="t.id" @click="openJob(t)">
          <img v-if="t.state === 'done'" :src="asset(t, 'thumb.jpg')" alt="" /><Picture v-else />
          <span>{{ t.plates.map((x) => x.number).join(' / ') || tr('相机快照') }}</span>
          <small>{{ date(t.created) }}</small>
        </button>
      </div>
      <p v-else>{{ tr('还没有保存快照。') }}</p>
    </div>
  </div>
</template>
