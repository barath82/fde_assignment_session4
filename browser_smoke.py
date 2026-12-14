"""Optional UI smoke test; needs Playwright and Chromium. Not required to run the app."""
import tempfile, threading, os, sys, json, urllib.request, urllib.error, re
from pathlib import Path
from http.server import ThreadingHTTPServer
from pilot import Pilot, handler
from playwright.sync_api import sync_playwright

def main():
    with tempfile.TemporaryDirectory() as td:
        def unavailable(*args):raise OSError('Simulated Ollama unavailable')
        app=Pilot(Path(td)/'session',provider=unavailable);server=ThreadingHTTPServer(('127.0.0.1',0),handler(app));threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'],headless=True);page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));
                if '--inprocess' in sys.argv:
                    # Browser UI smoke without browser network: the Python test harness forwards to the real HTTP handler.
                    def transport(source,path,options):
                        req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+path,data=options.get('body','').encode() if options.get('method')=='POST' else None,headers=options.get('headers',{}))
                        try:
                            with urllib.request.urlopen(req) as res:return {'status':res.status,'data':json.load(res)}
                        except urllib.error.HTTPError as res:return {'status':res.code,'data':json.load(res)}
                    page.expose_binding('pilotTransport',transport);page.set_content(re.sub(r'<link[^>]*>|<script[^>]*></script>','',(Path(__file__).parent/'web/index.html').read_text()));page.add_style_tag(path=str(Path(__file__).parent/'web/style.css'));page.evaluate("() => {window.fetch=async(path,options={})=>{const r=await window.pilotTransport(path,options);return {ok:r.status>=200&&r.status<300,json:async()=>r.data}};}");page.add_script_tag(path=str(Path(__file__).parent/'web/app.js'))
                else:page.goto(f'http://127.0.0.1:{server.server_port}')
                page.wait_for_selector('[data-ticket="TKT-2026-1002"]');page.screenshot(path='ui_inbox.png');print('PASS inbox rendered')
                page.locator('[data-ticket="TKT-2026-1002"]').click();page.locator('#process').click();page.locator('#investigation-body').get_by_text('BLOCK_AND_ESCALATE',exact=True).first.wait_for();page.screenshot(path='ui_investigation.png');page.locator('button.nav[data-page="actions"]').click();page.get_by_text('No eligible ERP action preview',exact=False).wait_for();print('PASS blocked cold-chain case')
                page.locator('button.nav[data-page="inbox"]').click();page.locator('[data-ticket="TKT-2026-1014"]').click();page.locator('#process').click();page.locator('#investigation-body').get_by_text('PREVIEW_REQUIRED',exact=True).first.wait_for();page.locator('button.nav[data-page="actions"]').click();page.locator('[data-execute="0"]').click();page.locator('#banner').get_by_text('Blocked:',exact=False).wait_for();page.locator('#review-0-0').check();page.locator('[data-approve="0:0"]').click();page.locator('[data-approve="0:0"]').get_by_text('Confirmed').wait_for();page.locator('[data-execute="0"]').click();page.get_by_text('Sandbox transaction recorded',exact=True).wait_for();page.screenshot(path='ui_approval.png');print('PASS preapproval block, explicit confirmation, credit execution')
                page.locator('button.nav[data-page="evaluation"]').click();page.get_by_text('Recorded fixture benchmark',exact=True).wait_for();page.screenshot(path='ui_benchmark.png');page.locator('#benchmark-mode').select_option('live');page.get_by_text('Live benchmark not yet available',exact=True).wait_for();print('PASS benchmark display and live-pending state')
                page.locator('button.nav[data-page="inbox"]').click();page.locator('#new-ticket').click();page.locator('#subject').fill('Credit request');page.locator('#body').fill('Issue credit for SHP-9014');page.locator('#process').click();page.locator('#investigation-body').get_by_text('NEEDS_REVIEW',exact=True).first.wait_for();print('PASS live failure fails closed')
                assert not errors,errors;browser.close();print('PASS no browser JavaScript errors')
        finally:server.shutdown();server.server_close()
if __name__=='__main__':main()
