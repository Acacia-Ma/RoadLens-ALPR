import { spawn } from 'node:child_process';
import { once } from 'node:events';
import path from 'node:path';
import { createInterface } from 'node:readline';

// Explicit stdin lifetime works with the Windows venv launcher and its child.
export default async function server() {
  const root = path.resolve('..');
  const python = path.join(
    root,
    '.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
  );
  const child = spawn(python, ['tools/serve_tests.py'], {
    cwd: root,
    windowsHide: true,
    env: {
      ...process.env,
      PORT: process.env.ROADLENS_TEST_PORT || '15026',
      MODEL_DEVICE: process.env.TEST_DEVICE || 'cpu',
      PYTHONUTF8: '1',
    },
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const lines = createInterface({ input: child.stdout });
  const exit = once(child, 'exit');
  try {
    await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => reject(Error('Test service start timed out')), 60000);
      const failed = () => {
        clearTimeout(timer);
        reject(Error('Test service failed to start'));
      };
      child.once('error', failed);
      child.once('exit', failed);
      lines.on('line', (line) => {
        if (line.trim() === 'ROADLENS_TEST_READY') {
          clearTimeout(timer);
          child.off('exit', failed);
          child.off('error', failed);
          resolve();
        }
      });
    });
  } catch (err) {
    child.stdin.end();
    throw err;
  }
  return async () => {
    child.stdin.end();
    const [code] = await exit;
    if (code !== 0) throw Error('Test service exited with status ' + code);
  };
}
