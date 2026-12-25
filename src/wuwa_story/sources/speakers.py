from .binary import Buffer


def anonymous(name):
    return bool(name) and set(name.strip()) <= {'?', '？'}


class SpeakerResolver:
    def __init__(self, records):
        self.records = records

    @classmethod
    def from_rows(cls, rows, texts):
        lang = {r['Id']: r['Content'] for r in rows('zh-Hans/lang_speaker.db', 'Speaker')}
        records = {}
        for row in rows('db_speaker.db', 'speaker'):
            # This client's speaker FlatBuffer field 3 is a fallback Name index.
            candidates = [('NameStringKey', row['NameStringKey']),
                          ('BinData.Name(field3)', Buffer(row['BinData']).root().number(3))]
            result = {'name': '', 'source': 'unresolved'}
            for source, index in candidates:
                if index < 0 or index not in lang:
                    continue
                raw = lang[index]
                name = texts.get(raw, raw)
                if raw in texts and name == '':
                    result = {'name': '', 'source': source, 'language_index': index,
                              'raw_name': raw, 'name_text_id': raw,
                              'configured_empty_name': True}
                    break
                if name and not name.startswith('Speaker_'):
                    result = {'name': name, 'source': source, 'language_index': index,
                              'raw_name': raw}
                    break
            records[row['Id']] = result
        return cls(records)

    def identify(self, sid):
        record = self.records.get(sid, {'name': '', 'source': 'unresolved'})
        empty_name = record.get('configured_empty_name') is True
        name = '无署名' if empty_name else record['name'] or ('旁白' if sid is None else '未知说话人')
        result = {'speaker_id': sid, 'display_name': name, 'name_source': record,
                  'resolved_speaker_id': None, 'resolved_name': None,
                  'identity_status': 'configured_empty_name' if empty_name else 'unresolved' if anonymous(name) or not record['name'] else 'display_name_only'}
        return result
