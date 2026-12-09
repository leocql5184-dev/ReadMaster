"""Exercise every HTTP regression in an isolated copy of the real-paper library."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from readmaster import server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--if-available', action='store_true',
                        help='run the ordinary suite when the default private fixture is absent')
    args = parser.parse_args()
    ident='f285b0971ae4a790e402fb93'
    original = Path(os.environ.get('READMASTER_HTTP_FIXTURE',
                                   ROOT/'output/ReadMaster-Client-Windows-x64/data/documents'/ident))
    tests = [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q']
    if args.if_available and 'READMASTER_HTTP_FIXTURE' not in os.environ and not original.exists():
        print('Private 33-page fixture absent; running unittest discovery with its usual skips.', flush=True)
        subprocess.run(tests, cwd=ROOT, check=True)
        return
    if not all((original / name).is_file() for name in ('original.pdf', 'document.json')):
        raise SystemExit(f'Set READMASTER_HTTP_FIXTURE to the document folder for {ident}.')
    data=ROOT/'.build'/('comet-http-'+uuid.uuid4().hex[:8])
    folder=data/'documents'/ident
    folder.mkdir(parents=True)
    for name in ('original.pdf','document.json'):
        shutil.copy2(original/name,folder/name)
    server.DATA=data
    server.DOCS.clear()
    http=server.create_server(0)
    thread=threading.Thread(target=http.serve_forever,daemon=True)
    thread.start()
    env=dict(os.environ)
    env['READMASTER_TEST_URL']=f'http://127.0.0.1:{http.server_port}'
    try:
        subprocess.run(tests, cwd=ROOT, env=env, check=True)
        report={'passed':True,'http_tests_enabled':True,'live_models_tested':False,
                'library':str(data),'port':http.server_port}
        (ROOT/'.build/comet-http-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report),flush=True)
    finally:
        http.shutdown()
        thread.join(timeout=5)
        http.server_close()


if __name__=='__main__':
    main()
