from __future__ import annotations

import json
import queue
import threading
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import accounting, actions, behaviour, catalog, dashboards, demo_data, engine as engine_mod
from app.agent import Agent
from app.api.deps import current_user, get_agent, get_db, require_roles
from app.credit import decide
from app.ledger import LedgerError, balance_of, cash_code
from app.models import AuditLog, ChatMessage, Device, PaymentLink, SavingsGoal, User
from app.money_ops import balance, book_of, premium_active, register_user, utcnow
from app.phrases import say
from app.scoring import compute_score
from app.tools import (
    REGISTRY,
    ToolContext,
    _credit_card,
    _score_card,
    fmt,
    list_goals,
    mission_status,
    run_tool,
    _goal_card,
)

router = APIRouter(prefix="/api/v1")

PERSONA_ORDER = ["+21620000003", "+21620000002", "+21620000001", "+21620000004", "+21620000006", "+21620000005", "+21620030001"]
PERSONA_BLURB = {
    "artisan": "Artisan, Sidi Bouzid",
    "parent": "Parent",
    "student": "Student (minor)",
    "elder": "Elder with a keychain",
    "cash_agent": "Cash agent (wakil)",
    "advertiser": "Advertiser / investor",
    "ops": "Kashy operations",
}


def _hide_in_prod(request: Request) -> None:
    if not request.app.state.settings.demo_mode:
        raise HTTPException(status_code=404, detail="Not available.")


@router.get("/personas")
def personas(request: Request, session: Session = Depends(get_db)) -> dict:
    _hide_in_prod(request)
    by_phone = {u.phone: u for u in session.scalars(select(User)).all()}
    rows = []
    for phone in PERSONA_ORDER:
        user = by_phone.get(phone)
        if user is None:
            continue
        rows.append({"id": user.id, "name": user.display_name, "role": user.role, "blurb": PERSONA_BLURB.get(user.role, user.role), "status": user.status})
    return {"personas": rows}


class RegisterBody(BaseModel):
    phone: str
    name: str = Field(min_length=1, max_length=40)
    role: str
    regionCode: str | None = None
    guardianPhone: str | None = None
    cinLast4: str | None = None
    tradeName: str | None = None
    withKeychain: bool = False


@router.post("/register")
def register(body: RegisterBody, request: Request, session: Session = Depends(get_db)) -> dict:
    _hide_in_prod(request)
    user = register_user(
        session,
        phone=body.phone,
        name=body.name,
        role=body.role,
        region_code=body.regionCode,
        guardian_phone=body.guardianPhone,
        cin_last4=body.cinLast4,
        trade_name=body.tradeName,
        with_keychain=body.withKeychain,
    )
    return {"id": user.id, "name": user.display_name, "role": user.role, "status": user.status}


def _profile(session: Session, user: User) -> dict:
    book = book_of(user)
    merchant = catalog.merchant_for_user(session, user.id)
    score = compute_score(session, user)
    decision = decide(session, user, score)
    device = session.scalar(select(Device).where(Device.user_id == user.id))
    pending = [actions.summary_of(p) for p in actions.pending_for(session, user)]
    till = balance_of(session, cash_code(user.id), "live") if user.role == "cash_agent" else None
    return {
        "tillMillimes": till,
        "id": user.id,
        "name": user.display_name,
        "role": user.role,
        "status": user.status,
        "isMinor": user.is_minor,
        "locale": user.locale,
        "mode": book,
        "balanceMillimes": balance(session, user, book),
        "nudgesMuted": user.nudges_muted,
        "premium": premium_active(user, utcnow()),
        "score": score.score,
        "creditEligible": decision.eligible,
        "merchant": None
        if merchant is None
        else {"tradeName": merchant.trade_name, "publicCode": merchant.public_code, "qrPayload": catalog.merchant_qr_payload(merchant)},
        "keychain": None if device is None else {"code": device.public_code, "status": device.status},
        "pending": pending,
        "activation": behaviour.activation_state(session, user),
        "simulated": True,
    }


@router.get("/me")
def me(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return _profile(session, user)


class PatchMe(BaseModel):
    locale: str | None = None
    nudgesMuted: bool | None = None


@router.patch("/me")
def patch_me(body: PatchMe, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    if body.locale in {"arabizi", "ar"}:
        user.locale = body.locale
    if body.nudgesMuted is not None:
        user.nudges_muted = body.nudgesMuted
    session.flush()
    return _profile(session, user)


@router.get("/me/activity")
def my_activity(limit: int = 30, offset: int = 0, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    limit = max(1, min(limit, 100))
    return {"items": accounting.activity(session, user, book_of(user), limit=limit, offset=max(0, offset))}


@router.get("/me/summary")
def my_summary(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return accounting.summary(session, user, book_of(user))


@router.get("/me/receipt/{entry_id}")
def my_receipt(entry_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    try:
        return accounting.receipt(session, user, entry_id)
    except LedgerError as error:
        raise HTTPException(status_code=404 if error.reason_code == "NOT_FOUND" else 403, detail=str(error))


@router.get("/me/score")
def my_score(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    ctx = ToolContext(session=session, user=user, locale=user.locale)
    card, score, decision = _score_card(ctx)
    behaviour.snapshot_score(session, user, score.score, decision.eligible)
    return {"score": card, "credit": _credit_card(decision, ctx)}


@router.get("/me/goals")
def my_goals(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return {"goals": [_goal_card(session, goal) for goal in list_goals(session, user)]}


@router.get("/me/missions")
def my_missions(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return {"missions": mission_status(session, user), "sandbox": user.sandbox_mode}


@router.get("/me/links")
def my_links(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    rows = session.scalars(select(PaymentLink).where(PaymentLink.merchant_user_id == user.id).order_by(PaymentLink.created_at.desc()).limit(20)).all()
    return {
        "links": [
            {"code": r.code, "amountMillimes": r.amount_millimes, "description": r.description, "status": r.status, "url": f"sb://link/{r.code}"}
            for r in rows
        ]
    }


def _history_item(row: ChatMessage) -> dict:
    cards = json.loads(row.cards_json or "[]")
    speech = next((c.get("text", "") for c in cards if c.get("type") == "speech"), "")
    return {"role": row.role, "text": row.text, "cards": [c for c in cards if c.get("type") != "speech"], "avatarState": row.avatar_state, "speech": speech}


@router.get("/me/chat")
def my_chat(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    rows = session.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id).order_by(ChatMessage.created_at.desc()).limit(40)).all()
    return {
        "messages": [
            _history_item(r)
            for r in reversed(rows)
        ]
    }


class ChatBody(BaseModel):
    text: str = Field(min_length=1, max_length=600)


def _chat_payload(session: Session, user: User, agent: Agent, text: str) -> dict:
    reply = agent.reply(session, user, text)
    payload = reply.as_json()
    payload["balanceMillimes"] = balance(session, user, book_of(user))
    return payload


@router.post("/chat")
def chat(body: ChatBody, user: User = Depends(current_user), session: Session = Depends(get_db), agent: Agent = Depends(get_agent)) -> dict:
    return _chat_payload(session, user, agent, body.text)


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/chat/stream")
def chat_stream(body: ChatBody, request: Request, user: User = Depends(current_user), agent: Agent = Depends(get_agent)):
    """Server-sent events. The model can take a while on a laptop, so the work runs in its own thread
    with its own database session and the stream reports progress (thinking, which tool) meanwhile."""
    user_id = user.id
    session_factory = request.app.state.session_factory
    inbox: queue.Queue = queue.Queue()

    def work() -> None:
        db = session_factory()
        try:
            person = db.get(User, user_id)
            reply = agent.reply(db, person, body.text, progress=lambda event, data: inbox.put((event, data)))
            payload = reply.as_json()
            payload["balanceMillimes"] = balance(db, person, book_of(person))
            db.commit()
            inbox.put(("result", payload))
        except Exception as error:  # noqa: BLE001
            db.rollback()
            inbox.put(("error", {"message": say("error_generic", "arabizi"), "detail": str(error)[:200]}))
        finally:
            db.close()

    threading.Thread(target=work, daemon=True).start()

    def events():
        yield _sse("avatar", {"state": "thinking"})
        while True:
            try:
                kind, data = inbox.get(timeout=8)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if kind == "status":
                yield _sse("status", data)
                continue
            if kind == "error":
                yield _sse("error", data)
                return
            payload = data
            words = payload["text"].split(" ")
            for index in range(0, len(words), 3):
                yield _sse("text", {"chunk": " ".join(words[index : index + 3]) + " "})
            for card in payload["cards"]:
                yield _sse("card", card)
            for proposal in payload["proposals"]:
                yield _sse("proposal", proposal)
            for reaction in payload["reactions"]:
                yield _sse("reaction", reaction)
            yield _sse(
                "done",
                {
                    "avatarState": payload["avatarState"],
                    "engine": payload["engine"],
                    "engineNote": payload["engineNote"],
                    "model": payload["model"],
                    "latencyMs": payload["latencyMs"],
                    "toolCalls": payload["toolCalls"],
                    "balanceMillimes": payload["balanceMillimes"],
                    "speech": payload.get("speech", ""),
                },
            )
            return

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------- which brain Silbankeji uses (LM Studio, Claude, or the built-in Darija rules) ----------


class EngineBody(BaseModel):
    provider: str | None = None
    mode: str | None = None
    baseUrl: str | None = None
    model: str | None = None
    timeout: int | None = None
    temperature: float | None = None
    toolMode: str | None = None


class EngineTestBody(BaseModel):
    baseUrl: str | None = None
    model: str | None = None


@router.get("/engine")
def engine_status(request: Request, user: User = Depends(current_user)) -> dict:
    return engine_mod.public_view(request.app.state.settings)


@router.put("/engine")
def engine_update(body: EngineBody, request: Request, user: User = Depends(current_user)) -> dict:
    _hide_in_prod(request)
    settings = request.app.state.settings
    patch: dict = {}
    for source, target in (
        ("provider", "llm_provider"),
        ("mode", "agent_mode"),
        ("baseUrl", "lmstudio_base_url"),
        ("model", "lmstudio_model"),
        ("timeout", "lmstudio_timeout"),
        ("temperature", "lmstudio_temperature"),
        ("toolMode", "lmstudio_tool_mode"),
    ):
        value = getattr(body, source)
        if value is not None:
            patch[target] = value
    if body.provider is not None and body.provider not in engine_mod.PROVIDERS:
        raise HTTPException(status_code=422, detail="Unknown provider.")
    if body.mode is not None and body.mode not in engine_mod.MODES:
        raise HTTPException(status_code=422, detail="Unknown mode.")
    try:
        engine_mod.update(settings, patch)
    except Exception as error:  # noqa: BLE001  (a bad address is the usual cause)
        raise HTTPException(status_code=422, detail=str(error)[:200]) from error
    request.app.state.agent = None  # next message builds the agent with the new settings
    return engine_mod.public_view(settings)


@router.post("/engine/test")
def engine_test(body: EngineTestBody, request: Request, user: User = Depends(current_user)) -> dict:
    """Checks the local server: reachable, which models are loaded, and whether tool calling works."""
    _hide_in_prod(request)
    return engine_mod.probe(request.app.state.settings, base_url=body.baseUrl, model=body.model)


@router.get("/actions/pending")
def pending(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return {"pending": [actions.summary_of(p) for p in actions.pending_for(session, user)]}


class ConfirmBody(BaseModel):
    pin: str | None = None
    acknowledgeRisk: bool = False


@router.post("/actions/{action_id}/confirm")
def confirm_action(action_id: str, body: ConfirmBody, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    outcome = actions.confirm(session, user, action_id, pin=body.pin, acknowledge_risk=body.acknowledgeRisk)
    if not outcome.ok and outcome.error_code == "ACTION_NOT_FOUND":
        raise HTTPException(status_code=404, detail="No such action.")
    return {
        "ok": outcome.ok,
        "status": outcome.status,
        "errorCode": outcome.error_code,
        "message": outcome.message or (say("error_generic", user.locale) if not outcome.ok else ""),
        "result": outcome.result,
        "reactions": outcome.reactions,
        "replayed": outcome.replayed,
        "balanceMillimes": balance(session, user, book_of(user)),
    }


@router.post("/actions/{action_id}/cancel")
def cancel_action(action_id: str, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    outcome = actions.cancel(session, user, action_id)
    if outcome.error_code == "ACTION_NOT_FOUND":
        raise HTTPException(status_code=404, detail="No such action.")
    return {"ok": outcome.ok, "status": outcome.status, "message": outcome.message}


class ToolBody(BaseModel):
    args: dict = Field(default_factory=dict)


@router.get("/tools")
def list_tools(user: User = Depends(current_user)) -> dict:
    return {"tools": [name for name, spec in REGISTRY.items() if not spec.roles or user.role in spec.roles]}


@router.post("/tools/{name}")
def call_tool(name: str, body: ToolBody, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    """GUI buttons use the same typed tools as the agent. Money tools still only return a slip."""
    ctx = ToolContext(session=session, user=user, locale=user.locale, source="gui")
    result = run_tool(ctx, name, body.args)
    text = ""
    if result.message_key:
        try:
            text = say(result.message_key, user.locale, **result.message_values)
        except KeyError:
            text = ""
    return {
        "ok": result.ok,
        "errorCode": result.error_code,
        "message": text,
        "data": result.data,
        "cards": result.cards,
        "proposal": result.proposal,
        "avatarState": result.avatar_state,
    }


class EventBody(BaseModel):
    kind: str
    value: int = 0


@router.post("/events")
def post_event(body: EventBody, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    if body.kind not in {"confirm_dwell", "revisit", "error", "cancel", "app_open", "idle_check"}:
        raise HTTPException(status_code=422, detail="Unknown event.")
    fired = behaviour.handle_event(session, user, body.kind, max(0, min(body.value, 600_000)))
    fired = [r for r in fired if r is not None]
    payloads = [behaviour.reaction_payload(r, user.locale) for r in fired]
    for r in fired:
        r.seen_at = utcnow()
    return {"reactions": payloads}


@router.get("/reactions")
def reactions(user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    return {"reactions": [behaviour.reaction_payload(r, user.locale) for r in behaviour.unseen(session, user)]}


@router.get("/me/trace")
def trace(request: Request, user: User = Depends(current_user), session: Session = Depends(get_db)) -> dict:
    """The 'Under the hood' panel: tool calls, risk flags and reason codes. No hidden reasoning."""
    rows = session.scalars(select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.created_at.desc()).limit(15)).all()
    score = compute_score(session, user)
    decision = decide(session, user, score)
    return {
        "toolCalls": [
            {"at": r.created_at.isoformat(), "tool": r.tool_name, "action": r.action, "codes": json.loads(r.reason_codes or "[]"), "correlationId": r.correlation_id}
            for r in rows
        ],
        "scoreReasonCodes": score.reason_codes,
        "creditReasonCodes": decision.reason_codes,
        "engine": {"anthropic": "claude", "lmstudio": "lmstudio", "rules": "fallback"}[engine_mod.effective_provider(request.app.state.settings)],
        "model": {
            "anthropic": request.app.state.settings.anthropic_model,
            "lmstudio": request.app.state.settings.lmstudio_model or "auto",
            "rules": None,
        }[engine_mod.effective_provider(request.app.state.settings)],
        "mode": request.app.state.settings.agent_mode,
    }


@router.get("/agent/customers")
def agent_customers(q: str = "", user: User = Depends(require_roles("cash_agent")), session: Session = Depends(get_db)) -> dict:
    people = catalog.search_directory(session, q, exclude_id=user.id)
    return {"customers": [{"name": p.display_name, "phone": p.phone[:4] + "****" + p.phone[-4:], "status": p.status} for p in people[:5]]}


@router.get("/dashboards/advertiser")
def advertiser(user: User = Depends(require_roles("advertiser", "ops")), session: Session = Depends(get_db)) -> dict:
    return dashboards.advertiser_view(session)


@router.get("/dashboards/ops")
def ops(user: User = Depends(require_roles("ops")), session: Session = Depends(get_db)) -> dict:
    return dashboards.ops_view(session)


@router.post("/demo/boost")
def demo_boost(request: Request, session: Session = Depends(get_db)) -> dict:
    _hide_in_prod(request)
    return demo_data.boost_artisan(session)


@router.post("/demo/reset")
def demo_reset(request: Request) -> dict:
    _hide_in_prod(request)
    from app.main import rebuild_database

    rebuild_database(request.app)
    return {"ok": True}
