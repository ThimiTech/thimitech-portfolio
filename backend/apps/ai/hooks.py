"""Entry points pm calls (imported lazily so pm never depends on apps.ai at import time)."""


def on_task_saved(task, previous_assignee_id, actor):
    from .services import on_task_saved
    on_task_saved(task, previous_assignee_id, actor)


def on_comment(comment):
    from .services import on_comment
    on_comment(comment)
