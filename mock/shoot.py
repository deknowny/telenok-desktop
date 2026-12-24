import subprocess, sys
from pathlib import Path
D = Path(__file__).parent; O = D / "out"; O.mkdir(exist_ok=True)
C = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" if sys.platform == "darwin" else "google-chrome"
for l in (D / "jobs.txt").read_text().split("\n"):
    n, w, h, s = l.split()
    try:
        r = subprocess.run([C, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files", f"--force-device-scale-factor={s}", f"--window-size={w},{h}", f"--user-data-dir={D}/p-{n}", f"--screenshot={O/(n+'.png')}", (D / (n + ".html")).as_uri()], capture_output=True, text=True, timeout=60)
        print(n, r.returncode, r.stderr.strip()[-100:], flush=True)
    except subprocess.TimeoutExpired:
        print(n, "timeout, file:", (O / (n + ".png")).exists(), flush=True)
