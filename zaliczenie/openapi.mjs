// Zapisuje specyfikację API z backendu w openapi.yaml. Przekierowanie `>` w PowerShellu zepsułoby polskie znaki.
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';

const compose = (args, stdout) =>
  execFileSync('docker', ['compose', ...args.split(' ')], {
    cwd: new URL('..', import.meta.url),
    stdio: ['ignore', stdout, 'inherit'],
    maxBuffer: 50 * 1024 * 1024,
  });

// Osobno, bo `run --build` wypisałby log budowania do specyfikacji.
compose('build backend', 'inherit');
const spec = compose(
  'run --rm --no-deps -T backend python manage.py spectacular --validate --fail-on-warn',
  'pipe',
);
writeFileSync(new URL('openapi.yaml', import.meta.url), spec);
