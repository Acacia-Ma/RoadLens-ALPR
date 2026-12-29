export type Page =
  | 'desk'
  | 'camera'
  | 'queue'
  | 'library'
  | 'review'
  | 'stats'
  | 'flow'
  | 'bench'
  | 'registry'
  | 'visits'
  | 'lookup'
  | 'storage'
  | 'inbox';
export type TaskState = 'queued' | 'running' | 'cancelling' | 'cancelled' | 'done' | 'failed';
export type Decision = 'pending' | 'confirmed' | 'corrected' | 'ignored';
export type Mode = 'original' | 'annotated' | 'redacted';
export type Box = [number, number, number, number];
export type Plan = { focus?: Box; light?: boolean };
export type Profile = { threshold: number; enhanced: boolean; plan: Plan };
export type Segment = { start: number; end: number };
export type SourceSpan = Segment & { total: number; fps: number; offsetMs: number };
export type Schedule = { active: Progress[]; paused: boolean; held: string | null };
export type Frame = [number, ...Box][];
export interface Plate {
  idx: number;
  job: string;
  original: string;
  number: string;
  score: number | null;
  origin?: 'manual' | 'refined';
  method?: 'full' | 'tile' | 'light' | 'focus' | 'focus-light';
  regionVersion?: number;
  ocr: number;
  color: string;
  colorScore: number;
  layout: string;
  decision: Decision;
  reasons: string[];
  version: number;
  note: string;
  box?: Box;
  maskBox?: Box;
  window?: Box;
  handled?: number | null;
  points?: number[][];
  chars?: number[];
  variants?: {
    number: string;
    hits: number;
    frame?: number;
    at?: number;
    ocr?: number;
    score?: number;
  }[];
  frame?: number;
  at?: number;
  gaps?: [number, number][];
  first?: number;
  last?: number;
  hits?: number;
  crop?: string;
}
export interface Review {
  idx: number;
  version: number;
  number: string;
  decision: Decision;
  reviewed: number;
  note: string;
}
export interface Progress {
  id: string;
  sample: string | null;
  state: TaskState;
  processed: number;
  total: number;
}
export interface CountLine {
  axis: 'x' | 'y';
  position: number;
  version?: number;
}
export type Vertex = [number, number];
export interface Zone {
  name: string;
  points: Vertex[];
  limit: number;
}
export interface ClipSpan {
  start: number;
  end: number;
  tracks?: [number, number][];
}
export interface ClipPreview extends ClipSpan {
  at: number;
  caption?: string;
  zone?: Zone;
  line?: CountLine;
}
export interface Task extends Progress {
  inbox?: { folder: string };
  zones?: { version: number; items: Zone[] };
  counter?: CountLine;
  frameSource?: { job: string; sample: string | null; frame: number; at: number };
  name: string;
  kind: 'image' | 'video' | 'camera';
  size: number;
  threshold: number;
  created: number;
  starred: number;
  batch: string;
  error: string;
  width?: number;
  height?: number;
  elapsed?: number;
  device?: string;
  models?: Record<string, string>;
  plan?: Plan;
  segment?: SourceSpan;
  enhanced?: boolean;
  passes?: number;
  context?: Capture;
  fps?: number;
  frames?: number;
  duration?: number;
  plates: Plate[];
  reviews?: Review[];
  regionHistory?: { idx: number; version: number; changed: number; prior: Plate }[];
}
export type LiveFrame = Pick<Task, 'plates' | 'width' | 'height' | 'device' | 'elapsed'>;
export interface Example {
  id: string;
  kind: 'image' | 'video';
  name: string;
  synthetic: boolean;
}
export interface Engine {
  state: 'idle' | 'loading' | 'ready' | 'error';
  device: string;
  hardware: string;
  error: string;
  requested: string;
  weights: Record<string, { valid: boolean; digest: string }>;
}
export type Group = '常驻' | '访客' | '关注' | '其他';
export interface Member {
  number: string;
  group: Group;
  note: string;
  expires: string;
  version: number;
  changed?: number;
}
export type Direction = 'in' | 'out' | 'unknown';
export interface Capture {
  timeSource?: 'exif' | 'filename' | 'camera' | 'manual' | 'video';
  captured: number | null;
  station: string;
  direction: Direction;
  version?: number;
}
export interface Bundle {
  id: string;
  mode:
    'report' | 'redacted' | 'annotated' | 'dataset' | 'backup' | 'clips-redacted' | 'clips-annotated';
  dataset?: { train: number; val: number; plates: number; duplicates: number };
  count: number;
  state: 'running' | 'cancelling' | 'done' | 'failed';
  progress: number;
  size?: number;
  expires?: number;
  error?: string;
}
export interface System {
  version?: string;
  engine: Engine;
  ffmpeg: boolean;
  available: number;
  examples: Example[];
}
export interface Change {
  idx: number;
  version: number;
  decision: 'pending' | 'confirmed' | 'ignored';
  number?: string;
  note?: string;
}
export interface Entry {
  job: Task;
  plate: Plate;
}
export type Dialog =
  | 'import'
  | 'settings'
  | 'appearance'
  | 'peek'
  | 'help'
  | 'search'
  | 'export'
  | 'rerun'
  | 'calibrate'
  | 'edit'
  | 'info'
  | 'member'
  | 'roster'
  | 'capture'
  | 'frame'
  | 'clip'
  | 'region'
  | 'session'
  | 'zones'
  | 'count'
  | 'batch'
  | 'uploads'
  | 'inspect'
  | '';
