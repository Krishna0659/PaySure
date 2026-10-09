import uuid
from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.user import (
    UserResponse,
    UserUpdate,
    AdminUserUpdate,
    OnboardingRequest,
)
from app.services.user_service import get_user_by_id, update_user, get_all_users
from app.core.security import get_current_user, require_role, get_auth_claims
from app.utils.response import success_response

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("/me/sync")
def sync_identity(db: Session = Depends(get_db), payload=Depends(get_auth_claims)):
    from app.core.security import resolve_identity

    return success_response(
        data=UserResponse.model_validate(resolve_identity(db, payload, provision=True))
    )


@router.get("/me")
def get_my_profile(current_user=Depends(get_current_user)):
    """Returns the currently authenticated user's profile."""
    return success_response(data=UserResponse.model_validate(current_user))


from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import get_dashboard_data


@router.get("/me/dashboard", response_model=dict)
def get_my_dashboard(
    db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Returns aggregated dashboard stats and recent lists."""
    data = get_dashboard_data(db, current_user)
    return success_response(data=DashboardResponse.model_validate(data).model_dump())


@router.put("/me")
def update_my_profile(
    data: UserUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Update profile fields. Protected fields are rejected by the request schema."""
    user = update_user(db, current_user.id, data)
    return success_response(
        data=UserResponse.model_validate(user),
        message="Profile updated successfully",
    )


@router.post("/me/onboarding")
def onboard(
    data: OnboardingRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.services.user_service import complete_onboarding

    user = complete_onboarding(db, current_user.id, data)
    return success_response(
        data=UserResponse.model_validate(user), message="Onboarding complete"
    )


@router.get("/{user_id}")
def get_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin")),
):
    """Fetches any user by ID — admin only."""
    user = get_user_by_id(db, user_id)
    return success_response(data=UserResponse.model_validate(user))


@router.get("/")
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin")),
):
    """Returns paginated list of all users — admin only. Max 200 per page."""
    users = get_all_users(db, skip=skip, limit=limit)
    return success_response(data=[UserResponse.model_validate(u) for u in users])


@router.put("/{user_id}")
def admin_update_user(
    user_id: uuid.UUID,
    data: AdminUserUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin")),
):
    """Updates any user including is_active status — admin only."""
    user = update_user(db, user_id, data, actor_id=current_user.id)
    return success_response(
        data=UserResponse.model_validate(user),
        message="User updated successfully",
    )


@router.delete("/{user_id}")
def delete_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_role("admin")),
):
    """Deletes a user — admin only."""
    from app.services.user_service import delete_user as service_delete_user

    service_delete_user(db, user_id)
    return success_response(message="User deleted successfully")
