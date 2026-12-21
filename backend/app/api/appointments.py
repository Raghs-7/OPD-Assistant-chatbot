"""Booking endpoints. Patient identity always comes from an active visit."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime
from sqlalchemy.exc import IntegrityError

from app.api.doctor import Operator
from app.api.routes import Store, Token
from app.core.security import Actor
from app.schemas import Input
from app.services.appointments import CONFLICT, Calendar, PatientSchedule, TeamSchedule

router = APIRouter(prefix="/api/v1")


class Slot(Input):
    starts_at: AwareDatetime


class Reschedule(Slot):
    previous: AwareDatetime


async def patient(store: Store, token: Token) -> Actor:
    return Actor(store.get(token).id, "patient")


async def calendar(request: Request) -> AsyncIterator[Calendar]:
    state = request.app.state
    # Ephemeral SQLite shares one connection across all sessions. Serialize access
    # there only. PostgreSQL uses row locks and unique constraints across workers.
    if state.settings.in_memory and not hasattr(state, "schedule_lock"):
        state.schedule_lock = asyncio.Lock()
    guard = state.schedule_lock if state.settings.in_memory else nullcontext()
    try:
        async with guard, state.db.begin() as db:
            yield Calendar(db)
    except IntegrityError:
        raise HTTPException(409, CONFLICT) from None


type Schedule = Annotated[Calendar, Depends(calendar, scope="function")]
type Patient = Annotated[Actor, Depends(patient)]


@router.get("/appointments")
async def own(actor: Patient, schedule: Schedule) -> PatientSchedule:
    return await schedule.patient(actor)


@router.post("/appointments", status_code=201)
async def reserve(body: Slot, actor: Patient, schedule: Schedule) -> PatientSchedule:
    await schedule.reserve(actor, body.starts_at)
    return await schedule.patient(actor)


@router.post("/appointments/confirm")
async def confirm(body: Slot, actor: Patient, schedule: Schedule) -> PatientSchedule:
    await schedule.update(actor, body.starts_at)
    return await schedule.patient(actor)


@router.post("/appointments/reschedule")
async def reschedule(body: Reschedule, actor: Patient, schedule: Schedule) -> PatientSchedule:
    await schedule.update(actor, body.starts_at, body.previous)
    return await schedule.patient(actor)


@router.get("/operations/appointments")
async def appointments(actor: Operator, schedule: Schedule) -> TeamSchedule:
    return await schedule.team(actor)


@router.post("/operations/appointments/{appointment_id:uuid}/confirm")
async def confirm_for_patient(
    appointment_id: UUID, body: Slot, actor: Operator, schedule: Schedule
) -> TeamSchedule:
    await schedule.update(actor, body.starts_at, appointment_id=appointment_id)
    return await schedule.team(actor)


@router.post("/operations/appointments/{appointment_id:uuid}/reschedule")
async def reschedule_for_patient(
    appointment_id: UUID, body: Reschedule, actor: Operator, schedule: Schedule
) -> TeamSchedule:
    await schedule.update(actor, body.starts_at, body.previous, appointment_id=appointment_id)
    return await schedule.team(actor)
