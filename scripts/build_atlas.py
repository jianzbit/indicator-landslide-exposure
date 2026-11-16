"""Bundle the local atlas with the pinned esbuild package's native executable."""
import json
from pathlib import Path
import os
import subprocess
import hashlib

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2)+'\n')


def build():
    deps = next((p for p in [ROOT / 'data/atlas-deps/node_modules', ROOT / 'atlas/node_modules']
                 if p.exists()), None)
    if deps is None:
        raise RuntimeError('Install atlas/package-lock.json dependencies with npm ci --prefix atlas')
    binaries = list((deps / '@esbuild').glob('*/bin/esbuild'))
    if len(binaries) != 1:
        raise RuntimeError('Expected one platform-specific esbuild binary')
    site = ROOT / 'data/atlas-landslide-site'
    site.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'NODE_PATH': str(deps)}
    for name in ['point-worker', 'app']:
        subprocess.run([str(binaries[0]), str(ROOT / f'atlas/src/{name}.js'), '--bundle', '--minify',
                        '--platform=browser', '--format=iife', '--target=es2022',
                        f'--outfile={site / (name+".js")}'], env=env, check=True)
    subprocess.run([str(binaries[0]), str(deps / 'maplibre-gl/dist/maplibre-gl-worker.mjs'),
                    '--bundle', '--minify', '--platform=browser', '--format=iife', '--target=es2022',
                    f'--outfile={site / "map-worker.js"}'], env=env, check=True)
    subprocess.run([str(binaries[0]), str(ROOT / 'atlas/src/point-engine.js'), '--bundle',
                    '--platform=node', '--format=esm', f'--outfile={site / "point-engine.mjs"}'], env=env, check=True)
    template = (ROOT / 'atlas/src/index.html').read_text()
    safe = lambda text: text.replace('</script', '<\\/script')
    worker = (site / 'point-worker.js').read_text()
    replacements = {
        '__CSS__': (deps / 'maplibre-gl/dist/maplibre-gl.css').read_text()+'\n'+(ROOT / 'atlas/src/style.css').read_text(),
        '__ATLAS_DATA__': safe((site / 'atlas-data.json').read_text()),
        '__POINT_WORKER__': safe(json.dumps(worker)),
        '__MAP_WORKER__': safe(json.dumps((site / 'map-worker.js').read_text())),
        '__APP__': safe((ROOT / 'atlas/vendor/topojson-client.min.js').read_text()+'\n'+(site / 'app.js').read_text())}
    for key, value in replacements.items():
        template = template.replace(key, value)
    output = site / 'dist/index.html'
    output.write_text(template)
    (site / 'point-worker-test.js').write_text(worker)
    (site / 'dist/assets/THIRD-PARTY-NOTICES.txt').write_text((ROOT / 'atlas/THIRD-PARTY-NOTICES.txt').read_text())
    save_json(ROOT / 'results/atlas/build-audit.json', {'status': 'built', 'html_bytes': output.stat().st_size,
              'html_sha256': digest(output), 'point_worker_bytes': len(worker.encode()),
              'source_data_commit': 'fbda352343a29cbecf905508349d44b0cf175f9a',
              'native_hazard_service': 'loopback only; original uint8 ranks and NoData=255', 'heat_scenarios_used': False})
    print(f'Built {output.stat().st_size:,} bytes')


if __name__ == '__main__':
    build()
