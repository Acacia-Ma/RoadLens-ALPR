// SPDX-License-Identifier: AGPL-3.0-only
import { createApp } from 'vue';
import { language, setLanguage } from './lib/i18n';
import { warn } from './lib/workspace';
import App from './App.vue';
import './fonts/fonts.css';
import './styles/hero.css';
import './styles/base.css';
import './styles/shell.css';
import './styles/workbench.css';
import './styles/pages.css';
import './styles/dialogs.css';
import './styles/responsive.css';
import './styles/traffic.css';
import './styles/regions.css';
import './styles/lookup.css';
import './styles/parking.css';
import './styles/intake.css';
import './styles/frames.css';
import './styles/zones.css';
import './styles/storage.css';
import './styles/inbox.css';
import './styles/session.css';
import './styles/clips.css';
import './styles/flow.css';
import './styles/studio.css';
import './styles/bench.css';
import './styles/tasks.css';
import './styles/statistics.css';
import './styles/camera.css';
import './styles/light.css';
import './styles/contrast.css';
import './styles/locale.css';
async function start() {
  if (language.value === 'en') {
    try {
      await setLanguage('en', false);
    } catch {
      await setLanguage('zh', false);
      warn('Unable to load English. Check the local service and try again.');
    }
  }
  createApp(App).mount('#app');
}
void start();
