"""Check the first, isolated four-case run against persisted state and live Prometheus."""
import sys
import sqlite3
from pathlib import Path

import httpx

root = Path(sys.argv[1])
for base,version,expected in [(18100,'before',(1,2,0,1)),(18200,'after',(4,4,4,4))]:
    actual=[]
    for i,sql in enumerate(["SELECT count(*) FROM bookings WHERE status='CONFIRMED'",
                            "SELECT count(*) FROM payments WHERE status='CONFIRMED'",
                            "SELECT count(*) FROM notifications WHERE type='BOOKING_CONFIRMED'",
                            "SELECT count(*) FROM seats WHERE status='SOLD'"]):
        with sqlite3.connect(f"file:{root / (str(base+[1,3,4,2][i])+'.db')}?mode=ro",uri=True) as conn:
            actual.append(conn.execute(sql).fetchone()[0])
    print(version,'confirmed, paid, notified, sold',actual)
    if tuple(actual)!=expected:
        raise RuntimeError(f'Expected {expected}')
    metrics={'confirmed':expected[0],'refund_inr':35 if version=='before' else 0,
             'refunds':1 if version=='before' else 0,'notice_failures':1}
    if version=='after':
        metrics.update(backup_approved=1,slow_approved=1,protected=1,notice_recovered=1,uncertain=0)
    for name,value in metrics.items():
        query='rail_'+name+'_total{version="'+version+'"}'
        rows=httpx.get('http://127.0.0.1:19190/api/v1/query',params={'query':query},trust_env=False).raise_for_status().json()['data']['result']
        if len(rows)!=1 or float(rows[0]['value'][1])!=value:
            raise RuntimeError(f'{query} expected {value}, got {rows}')
    print(version,'verified',metrics)
