"""Launch both copies, each with its own mock providers, ports and fresh SQLite files."""
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
import secrets

here = Path(__file__).resolve().parent
baseline, dist, grafana, prometheus, data = map(lambda a: Path(a).resolve(), sys.argv[1:])
data.mkdir(parents=True,exist_ok=True)
run = data / time.strftime('%Y%m%d-%H%M%S')
run.mkdir()
children = []


def start(name, cmd, cwd, **env):
    with (run / (name+'.log')).open('w') as log:
        children.append(subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **env},
                                         stdout=log, stderr=subprocess.STDOUT))


def stack(repo, base):
    for i,name in enumerate(['web','booking-service','seat-service','payment-service','notification-service','mock-gateway','mock-gateway']):
        if i == 6 and repo == baseline:
            break
        src = repo/'services'/name if i else here
        db = run/f'{base+i}.db'
        if i == 2:
            with sqlite3.connect(db) as conn:
                conn.create_function('LPAD',3,lambda n,w,c:str(n).rjust(w,c))
                conn.create_function('CONCAT',2,lambda a,b:a+b)
                for script in ['schema.sql','seed.sql','seed_corridors.sql']:
                    conn.executescript((src/script).read_text().replace('INSERT IGNORE','INSERT OR IGNORE'))
        start(str(base+i),[sys.executable,'-m','uvicorn','app.main:app' if i else 'web:app',
              '--host','127.0.0.1','--port',str(base+i)],src,BASE=str(base),DIST=str(dist),
              PYTHONPATH=str(here),DB_URL=f'sqlite:///{db}',HOLD_SECONDS='30',
              SEAT_SERVICE_URL=f'http://127.0.0.1:{base+2}', PAYMENT_SERVICE_URL=f'http://127.0.0.1:{base+3}',
              NOTIFICATION_SERVICE_URL=f'http://127.0.0.1:{base+4}',GATEWAY_URL=f'http://127.0.0.1:{base+5}',
              BACKUP_GATEWAY_URL=f'http://127.0.0.1:{base+6}' if repo != baseline else '',
              PAYMENT_TIMEOUT_SECONDS='8' if repo == baseline else '16')


def stop(*_):
    raise SystemExit


if __name__ == '__main__':
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,stop)
    try:
        for kind in ['datasources','dashboards']:
            (run/'provisioning'/kind).mkdir(parents=True)
        (run/'provisioning/datasources/compare.yaml').write_text("""apiVersion: 1
datasources:
  - name: Comparison
    type: prometheus
    uid: prometheus
    access: proxy
    url: http://127.0.0.1:19190
    isDefault: true
    jsonData: {timeInterval: 2s}
""")
        (run/'provisioning/dashboards/compare.yaml').write_text(f"""apiVersion: 1
providers:
  - name: Comparison
    type: file
    options:
      path: "{here / 'dashboards'}"
""")
        stack(baseline,18100)
        stack(here.parent,18200)
        start('prometheus',[str(prometheus),'--config.file='+str(here/'prometheus.yml'),
              '--storage.tsdb.path='+str(run/'tsdb'),'--web.listen-address=127.0.0.1:19190'],run)
        start('grafana',[str(grafana/'bin/grafana'),'server'],grafana,GF_PATHS_DATA=str(run/'grafana'),
              GF_PATHS_PROVISIONING=str(run/'provisioning'),GF_SERVER_HTTP_ADDR='127.0.0.1',GF_SERVER_HTTP_PORT='13100',
              GF_AUTH_ANONYMOUS_ENABLED='true',GF_AUTH_ANONYMOUS_ORG_ROLE='Viewer',
              GF_SECURITY_ADMIN_PASSWORD=secrets.token_hex(32),GF_ANALYTICS_REPORTING_ENABLED='false')
        print('Local logs:',run,flush=True)
        while all(c.poll() is None for c in children):
            time.sleep(1)
        raise RuntimeError(f'Service stopped. Inspect {run}')
    finally:
        for c in children:
            c.terminate()
        for c in children:
            try: c.wait(timeout=4)
            except subprocess.TimeoutExpired: c.kill()
