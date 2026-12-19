"""Apply matching faults to the two dedicated local stacks."""
import httpx
import webbrowser


def apply(case):
    for base in [18100,18200]:
        for offset, path, body in [(5, 'mode', {'mode':case if case in ('limbo','slow','down') else 'ok'}),
                                   (4, 'degrade', {'failure_rate':int(case=='notice'),'delay_seconds':0})]:
            httpx.post(f'http://127.0.0.1:{base+offset}/admin/{path}',json=body,trust_env=False).raise_for_status()


if __name__ == '__main__':
    try:
        apply('ok')
        for url in ['http://127.0.0.1:18100','http://127.0.0.1:18200',
                    'http://127.0.0.1:13100/d/rail-compare/mumbai-local?from=now-5m&to=now&refresh=5s&kiosk']:
            webbrowser.open_new_tab(url)
        choices={'1':'notice','2':'down','3':'slow','4':'limbo','0':'ok'}
        print('18100 = BEFORE    18200 = AFTER    13100 = Grafana')
        print('Select a fault, then hold and pay for a fresh seat on EACH site.')
        while True:
            key=input('1 Notices   2 Down   3 Slow   4 Late approval   0 Healthy   Q Exit > ').strip().lower()
            if key=='q':
                break
            if key in choices:
                apply(choices[key])
                print('Both stacks:',choices[key])
                if key=='1':
                    print('After both payments, enter 0. Wait 7s and refresh Notification Records.')
                if key=='4':
                    print('Click Pay with 2s left on each site. Complete one site at a time.')
    finally:
        apply('ok')
