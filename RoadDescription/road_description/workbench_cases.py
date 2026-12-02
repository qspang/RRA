"""Resolve one stable case and its project binding across report-generation attempts."""
from .io import read_json


def case_record(manager, job):
    case_id = job.get('case_id')
    if not case_id:
        # Historic attempts can have been explicitly filed in different projects.
        # Preserve that split while following retries that share their original owner.
        current = job
        seen = {job['id']}
        while (parent_id := current.get('retry_of')) and parent_id not in seen:
            path = manager.folder(parent_id)/'job.json'
            if not path.is_file():
                break
            parent = read_json(path)
            if any((parent.get(k) or '') != (current.get(k) or '')
                   for k in ('project_id','project_version','project_generation')):
                break
            current = parent
            seen.add(parent_id)
        case_id = current.get('case_id') or current['id']
    binding = manager.folder(case_id)/'case-project.json'
    return case_id, read_json(binding) if binding.is_file() else job
