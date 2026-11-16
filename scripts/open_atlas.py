"""Start/reuse the loopback atlas service and open it in the user's browser."""
import argparse
import json
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

URL = 'http://127.0.0.1:8788/'


def ready():
    try:
        with urlopen(URL+'api/health', timeout=1) as response:
            value = json.loads(response.read())
            if value.get('hazard_source_nodata') != 255 or value.get('shape') != [15779, 43201]:
                raise RuntimeError('Port 8788 is occupied by a different service')
            return True
    except URLError:
        return False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    if not ready():
        folder = ROOT / 'data/atlas-landslide-site'
        if not (folder / 'dist/index.html').exists():
            raise SystemExit('Prepare and build the atlas first; see atlas/README.md')
        with (folder / 'server.log').open('ab') as log:
            process = subprocess.Popen([sys.executable, str(ROOT / 'scripts/serve_atlas.py'), '--port', '8788'],
                                       cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
        (folder / 'server.pid').write_text(str(process.pid)+'\n')
        for _ in range(100):
            if ready():
                break
            time.sleep(.1)
        else:
            raise SystemExit('The atlas did not start. Inspect data/atlas-landslide-site/server.log')
    print(URL)
    if not args.no_browser:
        webbrowser.open(URL)
