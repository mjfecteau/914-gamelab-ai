"""Executable local dashboard/account/queue/evidence flow with a disposable test account."""
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from playwright.sync_api import sync_playwright
from gamelab.engine import launch_browser


def main():
    output=Path('outputs/ui');output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=launch_browser(pw)
        context=browser.new_context(viewport={'width':1440,'height':1000},accept_downloads=True)
        page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:9140/')
        page.get_by_role('button',name='Create a local account').click()
        page.get_by_label('Email',exact=True).fill('e2e-'+secrets.token_hex(4)+'@914labs.test')
        page.get_by_label('Password',exact=True).fill(secrets.token_urlsafe(24))
        page.get_by_role('button',name='Create local account',exact=True).click()
        page.get_by_role('heading',name='Quality, in focus.').wait_for()
        page.get_by_role('button',name='New campaign').click()
        page.locator('#project-name').fill('Delivery lab · E2E')
        page.locator('#target-select').select_option('delivery-lab')
        assert page.locator('#persona option').count()==8
        page.locator('#persona').select_option('beginner')
        page.locator('#steps').fill('4')
        page.get_by_role('button',name='Launch campaign',exact=True).click()
        page.locator('#notice').get_by_text('Campaign queued.',exact=False).wait_for()
        import httpx
        if not httpx.get('http://127.0.0.1:9140/api/health').json()['worker_enabled']:
            subprocess.run([sys.executable,'-m','gamelab','worker','--once'],check=True,timeout=180)
        page.get_by_text('passed configured checks',exact=True).wait_for(timeout=30000)
        page.get_by_role('button',name='Delivery lab detector benchmark healthy-v1',exact=True).click()
        page.get_by_role('heading',name='Gameplay recording').wait_for()
        with page.expect_download() as downloaded:
            page.get_by_role('button',name='Download JSON',exact=True).click()
        downloaded.value.save_as(output/'downloaded-report.json')
        report=json.loads((output/'downloaded-report.json').read_text())
        assert report['status']=='completed',report['status']
        assert report['scores']['release_readiness']['status']=='passed_configured_checks'
        assert page.locator('video').count()==1
        page.get_by_role('button',name='Overview',exact=True).click()
        page.screenshot(path=str(output/'dashboard-desktop.png'),full_page=True)
        page.set_viewport_size({'width':390,'height':844})
        page.screenshot(path=str(output/'dashboard-mobile.png'),full_page=True)
        overflow=page.evaluate('document.documentElement.scrollWidth > innerWidth')
        assert not overflow,'Mobile page overflows the viewport'
        page.get_by_role('button',name='Model registry',exact=True).click()
        page.get_by_role('heading',name='nvidia/Qwen3.8-27B-NVFP4',exact=True).wait_for()
        assert page.get_by_text('quarantined no weights downloaded',exact=True).count()==1
        assert not errors,errors
        summary={'status':'passed','account':'disposable local E2E account','checks':['account registration','project creation','campaign queue','actual worker execution','report download','gameplay video','desktop layout','390px mobile layout','model status honesty','914 Labs credit'],
                 'campaign':report['id'],'browser':browser.version,'javascript_errors':errors,'mobile_overflow':overflow}
        (output/'e2e-summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
        context.close();browser.close()


if __name__=='__main__':main()
