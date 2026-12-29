import {
  ScanLine,
  Video,
  Layers3,
  Inbox,
  LibraryBig,
  CarFront,
  BookUser,
  ArrowRightLeft,
  ListChecks,
  ChartNoAxesColumn,
  Activity,
  Columns2,
  HardDrive,
} from '@lucide/vue';
import type { Page } from './types';

export { sections } from './commandNames';

export const pageIcons = {
  desk: ScanLine,
  camera: Video,
  queue: Layers3,
  inbox: Inbox,
  bench: Columns2,
  library: LibraryBig,
  lookup: CarFront,
  review: ListChecks,
  registry: BookUser,
  visits: ArrowRightLeft,
  flow: Activity,
  stats: ChartNoAxesColumn,
  storage: HardDrive,
} satisfies Record<Page, typeof ScanLine>;
