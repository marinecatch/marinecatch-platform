# app/api/v1/routes/whatsapp_messages.py
#
# Admin-facing WhatsApp message log — visibility into
# every conversation without logging into Meta Business Manager.

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional

from app.database.connection import get_db
from app.api.v1.routes.users import get_current_user
from app.models.whatsapp_message import WhatsAppMessage

router = APIRouter(prefix="/whatsapp-log", tags=["WhatsApp Log"])


@router.get("/conversations")
def list_conversations(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    List unique phone numbers with their most recent message —
    an inbox-style overview.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    latest_ids = db.query(
        func.max(WhatsAppMessage.id).label('max_id')
    ).group_by(WhatsAppMessage.phone_number).subquery()

    latest_messages = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.id.in_(db.query(latest_ids.c.max_id))
    ).order_by(WhatsAppMessage.created_at.desc()).all()

    return {
        "total": len(latest_messages),
        "conversations": [
            {
                "phone_number":  m.phone_number,
                "sender_name":   m.sender_name,
                "user_role":     m.user_role,
                "last_message":  m.message_text,
                "direction":     m.direction,
                "last_activity": m.created_at,
            } for m in latest_messages
        ]
    }


@router.get("/conversation/{phone_number}")
def get_conversation(
    phone_number: str,
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Full message history for one phone number."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    messages = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.phone_number == phone_number
    ).order_by(WhatsAppMessage.created_at.asc()).all()

    return {
        "phone_number": phone_number,
        "total": len(messages),
        "messages": [
            {
                "direction":    m.direction,
                "message_text": m.message_text,
                "button_id":    m.button_id,
                "ad_source_id": m.ad_source_id,
                "ad_headline":  m.ad_headline,
                "created_at":   m.created_at,
            } for m in messages
        ]
    }


@router.get("/ads")
def chats_by_advert(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """
    Chats that started from a click-to-WhatsApp advert, grouped by advert.
    Counts people (distinct phone numbers), not messages. Meta only sends the
    advert details on the first message of such a chat.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    rows = db.query(
        WhatsAppMessage.ad_source_id,
        func.max(WhatsAppMessage.ad_headline).label("headline"),
        func.max(WhatsAppMessage.ad_source_type).label("source_type"),
        func.count(func.distinct(WhatsAppMessage.phone_number)).label("people"),
        func.min(WhatsAppMessage.created_at).label("first_chat"),
        func.max(WhatsAppMessage.created_at).label("last_chat"),
    ).filter(
        WhatsAppMessage.ad_source_id.isnot(None)
    ).group_by(WhatsAppMessage.ad_source_id).order_by(
        func.count(func.distinct(WhatsAppMessage.phone_number)).desc()
    ).all()

    return {
        "ads": [
            {
                "ad_source_id": r.ad_source_id,
                "headline":     r.headline,
                "source_type":  r.source_type,
                "people":       r.people,
                "first_chat":   r.first_chat,
                "last_chat":    r.last_chat,
            } for r in rows
        ]
    }


@router.get("/overview")
def whatsapp_overview(
    current_user = Depends(get_current_user),
    db: Session  = Depends(get_db)
):
    """Summary stats for the admin dashboard."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    total_messages = db.query(WhatsAppMessage).count()
    total_conversations = db.query(
        func.count(func.distinct(WhatsAppMessage.phone_number))
    ).scalar()
    inbound = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.direction == "inbound"
    ).count()
    outbound = db.query(WhatsAppMessage).filter(
        WhatsAppMessage.direction == "outbound"
    ).count()

    return {
        "total_messages":       total_messages,
        "total_conversations":  total_conversations,
        "inbound":              inbound,
        "outbound":             outbound,
    }