"""Synthetic service-state tests. No real service is stopped by these tests."""
import copy,json,tempfile,unittest
from pathlib import Path
from gamelab.capacity_window import capacity_window,service_names,ServiceRestoreError

class FakeServices:
    def __init__(self):
        self.rows={'fixture-active.service':{'ActiveState':'active','UnitFileState':'disabled'},'fixture-idle.service':{'ActiveState':'inactive','UnitFileState':'enabled'}}
        self.calls=[];self.stop_failure=False;self.start_failure=False
    def state(self,name):return copy.deepcopy(self.rows[name])
    def stop(self,names):
        self.calls.append(('stop',list(names)))
        for name in names:self.rows[name]['ActiveState']='inactive'
        if self.stop_failure:raise RuntimeError('synthetic partial stop')
    def start(self,names):
        self.calls.append(('start',list(names)))
        if self.start_failure:raise RuntimeError('synthetic start failure')
        for name in names:self.rows[name]['ActiveState']='active'

class CapacityWindowTests(unittest.TestCase):
    def test_approval_and_explicit_service_list_are_required(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(PermissionError):
                with capacity_window(Path(d)/'x'):pass
        for names in [[],['--bad.service'],['../bad.service'],['same.service','same.service']]:
            with self.assertRaises(ValueError):service_names(names)

    def test_disabled_but_running_service_is_restored_without_enabling_it(self):
        with tempfile.TemporaryDirectory() as d:
            manager=FakeServices();before=copy.deepcopy(manager.rows);path=Path(d)/'state.json'
            with capacity_window(path,approved=True,services=list(before),manager=manager):
                self.assertTrue(all(r['ActiveState']=='inactive' for r in manager.rows.values()))
            self.assertEqual(manager.rows,before);self.assertEqual(manager.calls,[('stop',['fixture-active.service']),('start',['fixture-active.service'])])
            self.assertEqual(json.loads(path.read_text())['phase'],'restored')

    def test_caller_and_partial_stop_failures_both_restore_saved_states(self):
        for stop_failure in [True,False]:
            with self.subTest(stop_failure=stop_failure),tempfile.TemporaryDirectory() as d:
                manager=FakeServices();before=copy.deepcopy(manager.rows);manager.stop_failure=stop_failure
                with self.assertRaises(RuntimeError):
                    with capacity_window(Path(d)/'state.json',approved=True,services=list(before),manager=manager):raise RuntimeError('synthetic body failure')
                self.assertEqual(manager.rows,before)

    def test_restore_failures_are_durable_and_never_reported_as_success(self):
        with tempfile.TemporaryDirectory() as d:
            manager=FakeServices();manager.start_failure=True;path=Path(d)/'state.json'
            with self.assertRaises(ServiceRestoreError):
                with capacity_window(path,approved=True,services=list(manager.rows),manager=manager):pass
            self.assertEqual(json.loads(path.read_text())['phase'],'restore_failed')

    def test_unverified_model_cleanup_defers_restore_to_avoid_memory_overcommit(self):
        with tempfile.TemporaryDirectory() as d:
            manager=FakeServices();path=Path(d)/'state.json'
            with self.assertRaises(ServiceRestoreError):
                with capacity_window(path,approved=True,services=list(manager.rows),manager=manager,safe_to_restore=lambda:False):pass
            self.assertEqual(manager.calls,[('stop',['fixture-active.service'])])
            self.assertEqual(json.loads(path.read_text())['phase'],'restore_deferred_model_cleanup_unverified')

    def test_previous_window_journal_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'saved';path.write_text('keep')
            with self.assertRaises(FileExistsError):
                with capacity_window(path,approved=True,services=['fixture-active.service']):pass
            self.assertEqual(path.read_text(),'keep')
