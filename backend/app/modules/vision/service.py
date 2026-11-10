from .schemas import ModelsStatus, Readiness

def status() -> ModelsStatus:
    return ModelsStatus(head=Readiness(ready=False, reason="not_integrated"),
                        gaze=Readiness(ready=False, reason="not_integrated"))
