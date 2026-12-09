import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from readmaster.comet_service import ResidentWorker


class ServiceTests(unittest.TestCase):
    def test_idle_timer_releases_worker_and_finishes_its_input_loop(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / 'fixture_worker.py'
            worker.write_text("""import json, sys
from pathlib import Path
for line in sys.stdin:
    out = Path(json.loads(line)['output'])
    temp = out.with_suffix('.tmp')
    temp.write_text('{}')
    temp.replace(out)
Path(__file__).with_suffix('.closed').touch()
""", encoding='utf-8')
            service = ResidentWorker(idle_seconds=.1)
            try:
                # Model the boundary where the timer wakes before the elapsed-time
                # clock reports the deadline. The worker should still be retired.
                with patch('readmaster.comet_service.time', wraps=time) as clock:
                    clock.monotonic.side_effect = lambda: 10.099 if service.timer else 10.0
                    service.invoke(sys.executable, worker, root, root/'input', root/'out', lambda: False)
                    process = service.process
                    if process is not None:
                        try:
                            process.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            self.fail('idle worker never stopped')
                self.assertTrue(worker.with_suffix('.closed').exists(), 'worker did not finish its input loop')
            finally:
                service.close()

    def test_process_reused_then_idle_released(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root / 'fake.py'
            worker.write_text('''import sys,json,os
from pathlib import Path
n=0
for line in sys.stdin:
    req=json.loads(line);n+=1
    out=Path(req['output']);tmp=out.with_suffix('.tmp')
    tmp.write_text(json.dumps({'pid':os.getpid(),'calls':n}))
    tmp.replace(out)
''', encoding='utf-8')
            service = ResidentWorker(idle_seconds=.2)
            try:
                inp = root / 'input.json'
                inp.write_text('{}')
                first = service.invoke(sys.executable, worker, root, inp, root/'a.json', lambda: False)
                second = service.invoke(sys.executable, worker, root, inp, root/'b.json', lambda: False)
                self.assertEqual(first['pid'], second['pid'])
                self.assertEqual(second['calls'], 2)
                process = service.process
                process.wait(timeout=4)
                third = service.invoke(sys.executable, worker, root, inp, root/'c.json', lambda: False)
                self.assertEqual(third['calls'], 1)
            finally:
                service.close()

    def test_cancellation_kills_inflight_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            worker = root/'fake.py'
            worker.write_text('import time; time.sleep(30)', encoding='utf-8')
            service = ResidentWorker()
            start = time.monotonic()
            try:
                with self.assertRaises(InterruptedError):
                    service.invoke(sys.executable, worker, root, root/'in.json', root/'out.json',
                                   lambda: time.monotonic()-start > .2)
                self.assertIsNone(service.process)
            finally:
                service.close()
