import importlib.util
import pathlib
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

root = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('sentinel', root / 'agent.py')
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class AgentTests(unittest.TestCase):
    def test_demo_finds_and_orders_issues(self):
        apps, machines = agent.fixture()
        result = agent.assess(apps, machines, 'demo')
        self.assertEqual((result['apps'], result['machines']), (2, 4))
        self.assertEqual([x['severity'] for x in result['findings']], ['urgent', 'urgent', 'review', 'review'])
        self.assertEqual(result['status'], 'attention')

    def test_live_identifiers_are_private(self):
        apps = [{'name': 'private-account'}]
        machines = {'private-account': [{'name': 'secret-worker', 'id': 'private-id', 'state': 'failed'}]}
        result = agent.assess(apps, machines, 'live')
        self.assertNotIn('private-account', str(result))
        self.assertNotIn('secret-worker', str(result))
        self.assertEqual(result['findings'][0]['app'], 'App 1')

    def test_empty_live_account_does_not_claim_all_clear(self):
        result = agent.assess([], {}, 'live')
        self.assertEqual(result['status'], 'no_inventory')
        self.assertEqual(result['findings'], [])

    def test_saved_empty_live_check_keeps_no_inventory_status(self):
        old_db = agent.DB
        try:
            with tempfile.TemporaryDirectory() as folder:
                agent.DB = pathlib.Path(folder) / 'checks.sqlite3'
                agent.record(agent.assess([], {}, 'live'))
                self.assertEqual(agent.recent('live', 1)[0]['status'], 'no_inventory')
        finally:
            agent.DB = old_db

    def test_live_app_with_no_machines_needs_attention(self):
        apps = [{'name': 'private-account', 'machine_count': 0}]
        result = agent.assess(apps, {'private-account': []}, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual([x['kind'] for x in result['findings']], ['no_running_machine'])
        self.assertNotIn('private-account', str(result))

    def test_large_live_fleet_cannot_be_reported_clear(self):
        apps = [{'name': f'app-{i}'} for i in range(51)]
        machines = {f'app-{i}': [] for i in range(50)}
        result = agent.assess(apps, machines, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual(result['apps'], 51)
        incomplete = next(x for x in result['findings'] if x['kind'] == 'inventory_incomplete')
        self.assertEqual(incomplete['detail'], 'Checked Machines for the first 50 of 51 apps.')
        self.assertEqual(len(result['findings']), 51)

    def test_missing_machine_inventory_cannot_be_reported_clear(self):
        apps = [{'name': 'private-account', 'machine_count': 2}]
        result = agent.assess(apps, {'private-account': []}, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual(result['findings'][0]['kind'], 'machine_inventory_incomplete')
        self.assertNotIn('private-account', str(result))

    def test_unreadable_app_inventory_cannot_be_reported_clear(self):
        apps = [{'name': 'private-account'}]
        result = agent.assess(apps, {}, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual(result['findings'][0]['kind'], 'app_inventory_unavailable')
        self.assertNotIn('private-account', str(result))

    def test_unrecognized_machine_state_cannot_be_reported_clear(self):
        apps = [{'name': 'private-account', 'machine_count': 2}]
        machines = {'private-account': [
            {'name': 'healthy', 'state': 'started'},
            {'name': 'secret-worker', 'state': 'mystery'},
        ]}
        result = agent.assess(apps, machines, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual([x['kind'] for x in result['findings']], ['machine_state_unknown'])
        self.assertNotIn('private-account', str(result))
        self.assertNotIn('secret-worker', str(result))

    def test_stopped_machine_without_usable_time_cannot_be_reported_clear(self):
        apps = [{'name': 'private-account', 'machine_count': 2}]
        machines = {'private-account': [
            {'state': 'started'}, {'state': 'stopped', 'updated_at': 'not-a-time'},
        ]}
        result = agent.assess(apps, machines, 'live')
        self.assertEqual(result['status'], 'attention')
        self.assertEqual([x['kind'] for x in result['findings']], ['stop_age_unknown'])
        self.assertNotIn('private-account', str(result))

    def test_malformed_connector_response_does_not_expose_app_name(self):
        private_name = 'private-account-name'
        with patch.object(agent, 'gateway_get', side_effect=[
            {'apps': [{'name': private_name}]}, {'unexpected': 'response'}
        ]):
            with self.assertRaises(ValueError) as failure:
                agent.live_inventory()
        self.assertNotIn(private_name, str(failure.exception))

    def test_unusable_app_record_fails_instead_of_skipping_it(self):
        for app in ({'machine_count': 1}, None):
            with self.subTest(app=app):
                with patch.object(agent, 'gateway_get', return_value={'apps': [app]}):
                    with self.assertRaises(ValueError):
                        agent.live_inventory()

    def test_unusable_machine_record_fails_instead_of_claiming_clear(self):
        with patch.object(agent, 'gateway_get', side_effect=[
            {'apps': [{'name': 'private-account'}]}, [None]
        ]):
            with self.assertRaises(ValueError) as failure:
                agent.live_inventory()
        self.assertNotIn('private-account', str(failure.exception))

    def test_public_error_hides_connector_request_path(self):
        old_db = agent.DB
        try:
            with tempfile.TemporaryDirectory() as folder:
                agent.DB = pathlib.Path(folder) / 'checks.sqlite3'
                agent.record(agent.assess([], {}, 'live'))
                handler = object.__new__(agent.Handler)
                handler.path = '/api/live/check'
                private_url = 'http://sprite.internal/v1/apps/private-account-name/machines'
                with patch.object(agent, 'run_check', side_effect=urllib.error.URLError(private_url)):
                    with patch.object(handler, 'send_json') as send:
                        handler.do_POST()
                status, body = send.call_args.args
                self.assertEqual(status, 503)
                self.assertNotIn('private-account-name', str(body))
                self.assertNotIn('sprite.internal', str(body))
                latest = agent.recent('live', 1)[0]
                self.assertEqual(latest['status'], 'attention')
                self.assertEqual(latest['findings'][0]['kind'], 'inventory_unavailable')
                self.assertNotIn('private-account-name', str(latest))
        finally:
            agent.DB = old_db


if __name__ == '__main__':
    unittest.main()
