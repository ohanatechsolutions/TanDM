"""Run a real Chromium UI smoke test against an isolated local TanDM server.

Does not sign into Google, call Meta, send emails or use production data.
Install optional `requirements-browser.txt` and `playwright install chromium` first.
"""
from __future__ import annotations

import os
from contextlib import closing
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tandm.app import COOKIE, Settings, connect, create_app, ingest_events, store_session  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory(prefix='tandm-browser-') as temporary:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        origin=f'http://127.0.0.1:{port}'
        path=Path(temporary)/'test.sqlite3'
        settings=Settings(DATABASE=str(path),ORIGIN=origin, ORG_SLUG='test-org', ORG_NAME='Test Organization',
                          META_PAGE_ID='demo-page', META_APP_SECRET='not-real',
                          GOOGLE_CLIENT_ID='', GOOGLE_CLIENT_SECRET='')
        create_app(settings)
        with closing(connect(settings)) as db:
            org=db.execute('SELECT id FROM organizations').fetchone()[0]
            user=db.execute("INSERT INTO users(email,name) VALUES ('sample@example.org','Test Admin')").lastrowid
            agent=db.execute("INSERT INTO users(email,name) VALUES ('worker@example.org','Worker')").lastrowid
            db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,user,'admin'))
            db.execute('INSERT INTO memberships VALUES (?,?,?)',(org,agent,'agent'))
            token,_ = store_session(db,user)
            ingest_events(db,{'object':'page','entry':[{'id':'demo-page','messaging':[{'sender':{'id':'synthetic-person'},
                'recipient':{'id':'demo-page'},'timestamp':int(time.time()*1000),
                'message':{'mid':'synthetic-message-1','text':'What time is the festival?'}}]}]})
        env=os.environ.copy()
        env.update({'TANDM_DATABASE':str(path),'TANDM_ORIGIN':origin,'TANDM_ORG_SLUG':'test-org',
                    'TANDM_ORG_NAME':'Test Organization','TANDM_META_PAGE_ID':'demo-page',
                    'TANDM_META_APP_SECRET':'not-real','TANDM_GOOGLE_CLIENT_ID':'','TANDM_GOOGLE_CLIENT_SECRET':''})
        process=subprocess.Popen([sys.executable,'-m','uvicorn','tandm.app:app','--host','127.0.0.1',
                                  '--port',str(port),'--no-access-log'],cwd=str(ROOT),env=env,
                                 stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            for _ in range(60):
                try:
                    if urlopen(origin+'/health',timeout=1).status==200:break
                except (OSError,TimeoutError):time.sleep(.1)
            else:raise AssertionError('Local server failed to start')
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(headless=True,
                    executable_path=shutil.which('chromium') or None,args=['--no-sandbox'])
                ctx=browser.new_context(viewport={'width':1440,'height':900})
                ctx.add_cookies([{'name':COOKIE,'value':token,'url':origin,'httpOnly':True,'sameSite':'Lax'}])
                page=ctx.new_page()
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(origin,wait_until='domcontentloaded')
                page.get_by_role('heading',name='Shared inbox').wait_for(timeout=10000)
                page.get_by_text('synthetic-person').first.wait_for(timeout=10000)
                page.get_by_role('button',name='Messenger').first.click()
                page.get_by_text('What time is the festival?').first.wait_for(timeout=10000)
                page.get_by_role('button',name='Update assignment').click()
                page.get_by_text('Assignment saved').wait_for(timeout=10000)
                note=page.get_by_placeholder('Note for teammates only')
                note.fill('Teammate should check the calendar')
                page.get_by_role('button',name='Add private note').click()
                page.get_by_text('Teammate should check the calendar').wait_for(timeout=10000)
                page.locator('#reply-title').fill('Greetings')
                page.locator('#reply-body').fill('Aloha from the team')
                page.get_by_role('button',name='Save reply').click()
                page.get_by_text('Aloha from the team').first.wait_for(timeout=10000)
                page.locator('#knowledge-title').fill('Hours')
                page.locator('#knowledge-content').fill('Festival hours are posted on the website')
                page.get_by_role('button',name='Save knowledge').click()
                page.get_by_text('Festival hours are posted on the website').first.wait_for(timeout=10000)
                assert page.locator('#send-form').is_hidden(), 'Unconfigured sending must not be shown'
                assert page.locator('#ai-panel').is_hidden(), 'Unconfigured AI must not be shown'
                assert not errors, f'Browser script exceptions: {errors}'
                page.set_viewport_size({'width':390,'height':800})
                page.wait_for_timeout(200)
                width=page.evaluate('document.documentElement.scrollWidth')
                assert width<=390, f'Mobile horizontal overflow: {width}px'
                assert page.get_by_role('heading',name='Shared inbox').is_visible()
                browser.close()
            print('BROWSER PASS: Chromium login-cookie session, inbox, thread, assignment, note, saved reply, knowledge, blocked send/AI, 390px mobile')
        finally:
            process.terminate()
            try:process.communicate(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.communicate(timeout=5)


if __name__=='__main__':main()