"""Same frontend build for both isolated local stacks."""
import os
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

app = FastAPI()
base = int(os.environ['BASE'])
services = {'booking':1, 'seat':2, 'payment':3, 'notification':4, 'gateway':5, 'mock-gateway':5}


@app.api_route('/api/v1/{kind}/{rest:path}', methods=['POST','GET'])
@app.api_route('/api/v1/{kind}', methods=['POST','GET'])
@app.get('/health/{kind}')
async def relay(request: Request, kind: str):
    path = request.url.path
    if path.startswith('/health/'):
        target = services.get(kind)
        path = '/health'
    else:
        target = {'bookings':1, 'events':2, 'seats':2, 'notifications':4}.get(kind)
    if not target or path.endswith('/checkout'):
        return Response(status_code=404)
    headers = {k:v for k,v in request.headers.items() if k in ('content-type','idempotency-key','x-correlation-id')}
    async with httpx.AsyncClient(trust_env=False,timeout=25) as client:
        r = await client.request(request.method, f'http://127.0.0.1:{base+target}{path}',
                                 headers=headers, content=await request.body())
    return Response(r.content, status_code=r.status_code,
                    headers={k:v for k,v in r.headers.items() if k in ('content-type','idempotent-replayed','x-correlation-id')})


app.mount('/', StaticFiles(directory=os.environ['DIST'], html=True))
