"""Frontline-to-executive loop: night events become tasks and a brief."""
from __future__ import annotations

from .kernel import Kernel
from .report import morning_brief_hu


class Frontline:
    def __init__(self, kernel: Kernel, tenant_name: str):
        self.kernel = kernel
        self.tenant_name = tenant_name
        # Continue after the highest existing suffix, not the count:
        # after deletions/restarts a count-based counter collides.
        suffixes = [int(obj["id"].rsplit("-", 1)[1])
                    for obj in kernel.list_objects("Incident")
                    if obj["id"].rsplit("-", 1)[-1].isdigit()]
        self._counter = max(suffixes, default=0)

    def record_event(self, actor: dict, site: str, summary: str,
                     create_task: bool = True,
                     client_event_id: str | None = None) -> dict:
        # Offline sync idempotency: a retried submission with the same
        # client_event_id returns the original incident, never a copy.
        if client_event_id:
            for obj in self.kernel.list_objects("Incident"):
                if obj["props"].get("client_event_id") == client_event_id:
                    return {"incident": obj["id"], "task": None,
                            "duplicate": True}
        types = self.kernel.spec["types"]
        if "Incident" not in types or (create_task and "Task" not in types):
            raise ValueError("model has no Incident/Task type")
        self._counter += 1
        incident_id = f"inc-{self._counter:04d}"
        self.kernel.create_object(actor, incident_id, "Incident", "reported",
                                  {"site": site, "summary": summary,
                                  "client_event_id": client_event_id})
        task_id = None
        if create_task:
            task_id = f"task-{self._counter:04d}"
            self.kernel.create_object(actor, task_id, "Task", "open",
                                      {"site": site, "summary": summary,
                                       "incident": incident_id})
            self.kernel.link(actor, task_id, "covers", incident_id)
        return {"incident": incident_id, "task": task_id}

    def morning_brief(self, date: str) -> str:
        incidents = self.kernel.list_objects("Incident")
        events = [{"site": i["props"].get("site"), "summary": i["props"].get("summary")}
                  for i in incidents if i["state"] in ("reported", "assigned")]
        open_tasks = [{"id": t["id"], "summary": t["props"].get("summary"),
                       "assignee": t["props"].get("assignee")}
                      for t in self.kernel.list_objects("Task")
                      if t["state"] in ("open", "in_progress")]
        return morning_brief_hu(self.tenant_name, date, events, open_tasks)
