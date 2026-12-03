from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from .db import Base, SessionLocal, engine
from .models import Account, Generation, Operation

COST = 10


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Credits & Generations", lifespan=lifespan)


class TopUp(BaseModel):
    user_id: str
    payment_id: str
    amount: int = Field(gt=0)


class UserIn(BaseModel):
    user_id: str


class Result(BaseModel):
    ok: bool


@app.post("/topup")
def topup(body: TopUp):
    with SessionLocal.begin() as s:
        s.execute(insert(Account).values(user_id=body.user_id, balance=0).on_conflict_do_nothing())
        # уникальный payment_id решает гонку: второй параллельный INSERT ждёт первого и ничего не вставляет
        new_id = s.scalar(
            insert(Operation)
            .values(user_id=body.user_id, kind="topup", amount=body.amount, payment_id=body.payment_id)
            .on_conflict_do_nothing(index_elements=["payment_id"])
            .returning(Operation.id)
        )
        applied = new_id is not None
        if applied:
            s.execute(
                update(Account).where(Account.user_id == body.user_id).values(balance=Account.balance + body.amount)
            )
        else:
            prev = s.scalar(select(Operation).where(Operation.payment_id == body.payment_id))
            if prev.user_id != body.user_id or prev.amount != body.amount:
                raise HTTPException(409, "payment_id already used with different data")
        balance = s.scalar(select(Account.balance).where(Account.user_id == body.user_id))
    return {"balance": balance, "applied": applied}


@app.post("/generations", status_code=201)
def create_generation(body: UserIn):
    with SessionLocal.begin() as s:
        # проверка и списание одним атомарным UPDATE: строку блокирует БД, баланс не уйдёт в минус
        balance = s.scalar(
            update(Account)
            .where(Account.user_id == body.user_id, Account.balance >= COST)
            .values(balance=Account.balance - COST)
            .returning(Account.balance)
        )
        if balance is None:
            raise HTTPException(402, "insufficient credits")
        gen = Generation(user_id=body.user_id, status="pending", cost=COST)
        s.add(gen)
        s.flush()
        s.add(Operation(user_id=body.user_id, kind="charge", amount=-COST, generation_id=gen.id))
    return {"id": gen.id, "status": "pending", "balance": balance}


@app.post("/generations/{generation_id}/complete")
def complete(generation_id: int, body: Result):
    with SessionLocal.begin() as s:
        gen = s.scalar(select(Generation).where(Generation.id == generation_id).with_for_update())
        if gen is None:
            raise HTTPException(404, "generation not found")
        new_status = "done" if body.ok else "failed"
        if gen.status == "pending":
            gen.status = new_status
            if not body.ok:
                s.execute(
                    update(Account).where(Account.user_id == gen.user_id).values(balance=Account.balance + gen.cost)
                )
                s.add(Operation(user_id=gen.user_id, kind="refund", amount=gen.cost, generation_id=gen.id))
        elif gen.status != new_status:
            raise HTTPException(409, f"generation already {gen.status}")
    return {"id": gen.id, "status": gen.status}


@app.get("/balance")
def get_balance(user_id: str):
    with SessionLocal() as s:
        # один снимок для баланса и операций, чтобы они не разъехались
        s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        acc = s.get(Account, user_id)
        ops = s.scalars(select(Operation).where(Operation.user_id == user_id).order_by(Operation.id)).all()
    return {
        "user_id": user_id,
        "balance": acc.balance if acc else 0,
        "operations": [
            {
                "id": o.id,
                "kind": o.kind,
                "amount": o.amount,
                "payment_id": o.payment_id,
                "generation_id": o.generation_id,
                "created_at": o.created_at,
            }
            for o in ops
        ],
    }
