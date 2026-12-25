"""Bind manual reviews to exact task documents and reading text."""
import hashlib
import json

from ..model import validate_document
from .files import within, write_pair


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_review(batch_directory, review_path, output_directory):
    review = json.loads(review_path.read_text(encoding='utf-8'))
    report = json.loads((batch_directory / '覆盖报告.json').read_text(encoding='utf-8'))
    tasks = {task['quest_id']: task for task in report['tasks']}
    prepared = []
    if not review.get("review_id") or not review.get("tasks"):
        raise ValueError("缺少审查编号或任务记录")
    for assessment in review['tasks']:
        task = tasks[assessment['quest_id']]
        source_json = within(batch_directory, task['files'][0])
        source_txt = within(batch_directory, task['files'][1])
        if (digest(source_json) != assessment['source_json_sha256']
                or digest(source_txt) != assessment['source_txt_sha256']):
            raise ValueError(f"Review requires revalidation for task {task['quest_id']}")
        if assessment['verdict'] not in {'readable', 'readable_with_gaps', 'materials_only'}:
            raise ValueError('Unknown reading review verdict')
        if not assessment.get('checks') or not assessment.get('summary'):
            raise ValueError('Reading review requires checks and summary')
        result = json.loads(source_json.read_text(encoding='utf-8'))
        validate_document(result, task["quest_id"])
        result['reading_review'] = assessment
        result['validation']['reading_acceptance'] = dict(
            status=assessment['verdict'], accepted=assessment['verdict'] == 'readable',
            review_id=review['review_id'], chapter_readthrough_verified=False,
            note=assessment['summary'])
        prepared.append(result)
    output_directory.mkdir(parents=True, exist_ok=True)
    for result in prepared:
        write_pair(output_directory, result)
    (output_directory / '阅读验收.json').write_text(
        json.dumps(review, ensure_ascii=False, indent=2), encoding='utf-8')
    return prepared
