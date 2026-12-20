from fastapi import APIRouter, Depends

from app.api.client.deps import get_current_user
from app.models.user import User
from app.shared.exceptions.http import APIException

router = APIRouter()


@router.get("/temporary-credentials")
async def get_temporary_credentials(current_user: User = Depends(get_current_user)):
    # As in backoffice, never issue an unscoped storage session to a client.
    raise APIException(status_code=503, message="Storage credential issuance is unavailable")
