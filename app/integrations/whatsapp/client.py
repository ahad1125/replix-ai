import httpx
import logging
from app.core.config import settings

logger = logging.getLogger("app.whatsapp.client")

GRAPH_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

def send_text_message(to: str, message: str) -> dict:
    
    url = f"{GRAPH_API_BASE}/{settings.whatsapp_phone_number_id}/messages"
    
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message}
    }
    
    with httpx.Client(timeout=10.0) as client:
        response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()
    
    
def send_interactive_buttons(to: str, body_text: str, buttons: list[dict], header_text: str | None = None , footer_text: str | None = None) -> dict:
    
    url = f"{GRAPH_API_BASE}/{settings.whatsapp_phone_number_id}/messages"
    
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json"
    }
    
    formatted_buttons = [
        {
            "type": "reply",
            "reply": {"id": b["id"], "title": b["title"][:20]}
        }
        for b in buttons[:3]
    ]
    
    
    
    action_dict = {
        "buttons": formatted_buttons
    }
    
    interactive_obj = { 
        "type": "button",
        "body": {"text": body_text},
        "action": action_dict
    }
    
    if header_text:
        interactive_obj["header"] = {"type": "text", "text": header_text}
    if footer_text:
        interactive_obj["footer"] = {"text": footer_text}
        
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": interactive_obj
    }
    
    with httpx.Client(timeout=10.0) as client:
        response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()
    
    
def send_interactive_list(
    to: str,
    body_text: str,
    button_label: str,
    sections: list[dict],
    header_text: str | None = None,
    footer_text: str | None = None,
) -> dict:
    
    url = f"{GRAPH_API_BASE}/{settings.whatsapp_phone_number_id}/messages"
        
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json"
    }
    
    interactive_obj = {
        "type": "list",
        "body": {"text": body_text},
        "action": {
            "button": button_label[:20],
            "sections": sections,
        }
    }
    
    if header_text:
        interactive_obj["header"] = {"type": "text", "text": header_text}
        
    if footer_text:
        interactive_obj["footer"] = {"text": footer_text}
        
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": interactive_obj
    }
    
    with httpx.Client(timeout=10.0) as client:
        response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        return response.json()
    
    