# app/modules/invitations/Service.py

"""
InvitationService:
- Orchestrates invitation creation
- Acceptance → creates user + tenant membership + group membership
- Integrates Audit logging
"""

import secrets
from uuid import UUID
from datetime import datetime

from fastapi import HTTPException, status
from pydantic import str

from app.modules.invitations.repository import InvitationRepository
from app.modules.invitations.schemas import (
    InvitationCreate,
    InvitationResponse,
    InvitationAcceptRequest,
)
from app.modules.users.repository import UserRepository
from app.modules.groups.repository import GroupRepository
from app.modules.roles.repository import RoleRepository
from app.modules.audit.repository import AuditRepository
from app.modules.audit.schemas import AuditLogCreate


class InvitationService:
    def __init__(
        self,
        repo: InvitationRepository,
        user_repo: UserRepository,
        group_repo: GroupRepository,
        role_repo: RoleRepository,
        audit_repo: AuditRepository,
        conn,
    ):
        self.repo = repo
        self.user_repo = user_repo
        self.group_repo = group_repo
        self.role_repo = role_repo
        self.audit_repo = audit_repo
        self.conn = conn

    # ---------------------------------------------------------
    # CREATE INVITATION
    # ---------------------------------------------------------
    async def create_invitation(
        self,
        tenant_id: UUID,
        invited_by_user_id: UUID,
        payload: InvitationCreate,
        ip_address: str | None,
    ) -> tuple[InvitationResponse, str]:
        """
        Returns (invitation_response, raw_token_for_email)
        """
        # Raw token sent via email
        token_plain = secrets.token_urlsafe(32)

        # Persist invitation (repository is responsible for hashing token etc.)
        invitation = await self.repo.create_invitation(
            tenant_id=tenant_id,
            invited_by_user_id=invited_by_user_id,
            payload=payload,
            token_plain=token_plain,
        )

        # Audit
        await self.audit_repo.log_event(
            AuditLogCreate(
                action_type="invitation.create",
                resource_type="invitation",
                resource_id=str(invitation.invitation_id),
                details={
                    "tenant_id": str(tenant_id),
                    "email": invitation.email,
                    "roles": invitation.roles,
                    "group_ids": [str(g) for g in invitation.group_ids],
                    "expires_at": invitation.expires_at.isoformat()
                    if invitation.expires_at
                    else None,
                },
            ),
            actor_user_id=invited_by_user_id,
            ip_address=ip_address,
        )

        return invitation, token_plain

    # ---------------------------------------------------------
    # ACCEPT INVITATION
    # ---------------------------------------------------------
    async def accept_invitation(
        self,
        body: InvitationAcceptRequest,
        ip_address: str | None,
    ):
        """
        - Verify token
        - Check not expired / revoked / accepted
        - Create user + tenant membership
        - Add groups
        - Mark invitation accepted
        - Audit everything
        """
        # 1. Lookup invitation by token
        data = await self.repo.get_by_token(body.token)
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid invitation token",
            )

        if data["status"] != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation not pending",
            )

        if data["expires_at"] < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invitation expired",
            )

        tenant_id: UUID = data["tenant_id"]
        email: str = data["email"]
        roles: list[str] = data["roles"]
        group_ids: list[UUID] = data["group_ids"]
        invitation_id: UUID = data["invitation_id"]

        # 2. Create user + membership in transaction
        async with self.conn.transaction():
            # 2.1 Create user (user_repo handles password hashing internally)
            # We adapt to the existing create_user signature by passing a simple
            # object with the expected attributes.
            user_resp = await self.user_repo.create_user(
                user=type(
                    "obj",
                    (),
                    {
                        "email": email,
                        "password": body.password,
                        "display_name": body.display_name,
                        "role": roles[0] if roles else "member",
                    },
                ),
                tenant_id=tenant_id,
            )

            # 2.2 Resolve user_tenant_id for group membership
            row = await self.conn.fetchrow(
                """
                SELECT user_tenant_id
                FROM user_tenants
                WHERE tenant_id = $1 AND user_id = $2
                """,
                tenant_id,
                user_resp.user_id,
            )
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="User tenant relationship not found after invitation acceptance",
                )

            user_tenant_id = row["user_tenant_id"]

            # 2.3 Add to groups
            for gid in group_ids:
                await self.group_repo.add_user_to_group(gid, user_tenant_id)

            # (Optional) If you later add explicit role assignment here,
            # you can call self.role_repo.assign_roles_to_user(...)

            # 2.4 Mark invitation accepted
            await self.repo.mark_accepted(invitation_id)

        # 3. Audit
        await self.audit_repo.log_event(
            AuditLogCreate(
                action_type="invitation.accept",
                resource_type="invitation",
                resource_id=str(invitation_id),
                details={
                    "tenant_id": str(tenant_id),
                    "email": email,
                    "roles": roles,
                    "group_ids": [str(g) for g in group_ids],
                },
            ),
            actor_user_id=user_resp.user_id,
            ip_address=ip_address,
        )

        return {"message": "Invitation accepted"}

    # ---------------------------------------------------------
    # REVOKE INVITATION
    # ---------------------------------------------------------
    async def revoke_invitation(
        self,
        tenant_id: UUID,
        invitation_id: UUID,
        actor_user_id: UUID,
        ip_address: str | None,
    ):
        success = await self.repo.revoke(tenant_id, invitation_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found",
            )

        await self.audit_repo.log_event(
            AuditLogCreate(
                action_type="invitation.revoke",
                resource_type="invitation",
                resource_id=str(invitation_id),
                details={"tenant_id": str(tenant_id)},
            ),
            actor_user_id=actor_user_id,
            ip_address=ip_address,
        )

        return {"message": "Invitation revoked"}

    # ---------------------------------------------------------
    # LIST
    # ---------------------------------------------------------
    async def list_invitations(self, tenant_id: UUID):
        return await self.repo.list_for_tenant(tenant_id)
