"""Resolve one stable case and its project binding across report-generation attempts."""
from .io import read_json
from .workspace_session import case_project_generation
from flask import abort


def is_report_case(job):
    return job.get('source') in ('kml', 'planner')


def project_binding(fields):
    owner = [fields.get(k, '') for k in ('projectId', 'projectVersion')]
    if any(not isinstance(v, str) or len(v)>200 for v in owner):
        raise ValueError('工程编号和版本须为200字符以内的文本')
    project_id, version = (v.strip() for v in owner)
    if bool(project_id) != bool(version):
        raise ValueError('工程编号与版本须同时提供')
    generation = case_project_generation((project_id, version)) if project_id else None
    if fields.get('projectGeneration') and fields['projectGeneration'] != generation:
        abort(409, description='工程已重建，请重新选择工程。')
    return dict(project_id=project_id, project_version=version, project_generation=generation)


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
