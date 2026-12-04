"""Small local concurrency check, not a production capacity benchmark."""
import concurrent.futures
import json
import secrets
import statistics
import time
from pathlib import Path

import httpx


def main():
    with httpx.Client(base_url='http://127.0.0.1:9140',timeout=30) as client:
        response=client.post('/api/register',json={'email':'load-'+secrets.token_hex(4)+'@914labs.test','password':secrets.token_urlsafe(24)})
        response.raise_for_status();token=response.json()['token']
    def read(_):
        start=time.monotonic()
        with httpx.Client(timeout=30) as c:
            r=c.get('http://127.0.0.1:9140/api/projects',headers={'Authorization':'Bearer '+token})
            return r.status_code,time.monotonic()-start
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:rows=list(pool.map(read,range(100)))
    times=sorted(x[1] for x in rows)
    result={'scope':'local API read check, 100 requests / 10 threads; no browser/GPU capacity claim',
            'requests':len(rows),'successes':sum(x[0]==200 for x in rows),'wall_seconds':time.monotonic()-start,
            'median_seconds':statistics.median(times),'p95_seconds':times[94]}
    Path('outputs').mkdir(exist_ok=True);Path('outputs/load-check.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    if result['successes']!=len(rows):raise SystemExit(1)


if __name__=='__main__':main()
