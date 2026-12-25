import unittest
from unittest.mock import patch

from wuwa_story.sources.speakers import SpeakerResolver


class EmptySpeakerTests(unittest.TestCase):
    def test_explicit_empty_differs_from_missing_and_anonymous(self):
        records = {
            83: {'name': '', 'source': 'NameStringKey', 'configured_empty_name': True},
            84: {'name': '', 'source': 'unresolved'},
            85: {'name': '？？？', 'source': 'NameStringKey'},
        }
        resolver = SpeakerResolver(records)
        empty = resolver.identify(83)
        self.assertEqual(empty['display_name'], '无署名')
        self.assertEqual(empty['identity_status'], 'configured_empty_name')
        self.assertIsNone(empty['resolved_speaker_id'])
        self.assertEqual(resolver.identify(84)['identity_status'], 'unresolved')
        self.assertEqual(resolver.identify(85)['display_name'], '？？？')

    def test_empty_mapping_requires_present_text_key(self):
        def source_rows(database, table):
            if database.startswith('zh-Hans'):
                return [{'Id': 1, 'Content': 'Speaker_empty_Name'},
                        {'Id': 2, 'Content': 'Speaker_missing_Name'}]
            return [{'Id': 83, 'NameStringKey': 1, 'BinData': b'empty'},
                    {'Id': 84, 'NameStringKey': 2, 'BinData': b'missing'}]
        with patch("wuwa_story.sources.speakers.Buffer") as buf:
            buf.return_value.root.return_value.number.return_value = -1
            resolver = SpeakerResolver.from_rows(source_rows, {"Speaker_empty_Name": ""})
        self.assertEqual(resolver.identify(83)["identity_status"], "configured_empty_name")
        self.assertEqual(resolver.identify(84)["identity_status"], "unresolved")
