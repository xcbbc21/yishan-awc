from fastapi import APIRouter, Depends, Query

from ...security import require_admin
from ...services import audit as service

router = APIRouter()


@router.get('/audit', dependencies=[Depends(require_admin)])
def audit(limit: int = Query(default=200, ge=1, le=1000)):
    return service.list_audit(limit)