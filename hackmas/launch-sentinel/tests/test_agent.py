import importlib.util
import pathlib
import unittest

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

    def test_empty_live_account_is_clear(self):
        result = agent.assess([], {}, 'live')
        self.assertEqual(result['status'], 'clear')
        self.assertEqual(result['findings'], [])


if __name__ == '__main__':
    unittest.main()
