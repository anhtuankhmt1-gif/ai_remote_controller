import base64
import io
import json
import os
import random
import secrets
import sys
import time
import mss
import pyautogui
from PIL import Image
import websocket

from ai_executor import AITaskExecutor, AuditLogger

pyautogui.FAILSAFE = True


def load_config() -> dict:
    cfg_path = os.environ.get("AGENT_CONFIG", "config.json")
    default_cfg = {
        "relay_url": os.environ.get("RELAY_URL", "ws://localhost:8080"),
        "device_id": os.environ.get("DEVICE_ID", ""),
        "fixed_password": os.environ.get("FIXED_PASSWORD", ""),
        "require_approval": False,
        "allowed_search_roots": ["."],
        "require_confirmation_for_dangerous": True,
        "audit_log_path": "audit_log.jsonl",
        "openai_api_key": os.environ.get("OPENAI_API_KEY", ""),
        "openai_model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
    }
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        default_cfg.update(user_cfg)

    dev_id = str(default_cfg.get("device_id", "")).strip()
    if not (len(dev_id) == 9 and dev_id.isdigit()):
        dev_id = str(random.randint(100000000, 999999999))
        default_cfg["device_id"] = dev_id
        try:
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(default_cfg, f, indent=2, ensure_ascii=False)
        except OSError:
            pass

    default_cfg["temp_password"] = secrets.token_hex(3)
    return default_cfg


CFG = load_config()
executor = AITaskExecutor(
    allowed_roots=CFG.get("allowed_search_roots", ["."]),
    require_confirmation=CFG.get("require_confirmation_for_dangerous", True),
    audit_logger=AuditLogger(CFG.get("audit_log_path", "audit_log.jsonl")),
    openai_api_key=CFG.get("openai_api_key", ""),
    openai_model=CFG.get("openai_model", "gpt-4o-mini"),
)


def capture_screen_b64(max_width: int = 1280, quality: int = 70) -> str:
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.rgb)
        if img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def execute_command(ws, payload: dict):
    action = payload.get("action")
    if action == "mouse_move":
        pyautogui.moveTo(float(payload["x"]), float(payload["y"]), duration=0.05)
    elif action == "click":
        button = payload.get("button", "left")
        if "x" in payload and "y" in payload:
            pyautogui.click(float(payload["x"]), float(payload["y"]), button=button)
        else:
            pyautogui.click(button=button)
    elif action == "type_text":
        pyautogui.write(str(payload.get("text", "")), interval=0.02)
    elif action == "press_key":
        pyautogui.press(str(payload.get("key", "enter")))
    elif action == "capture_screen":
        b64_img = capture_screen_b64(
            max_width=int(payload.get("maxWidth", 1280)),
            quality=int(payload.get("quality", 70)),
        )
        ws.send(json.dumps({"type": "screen_frame", "imageBase64": b64_img}))
    elif action == "ai_task":
        instruction = str(payload.get("instruction", "")).strip()
        source = str(payload.get("source", "chat"))
        result = executor.execute_instruction(instruction, source=source)
        ws.send(json.dumps({"type": "ai_task_result", "payload": result}, ensure_ascii=False))
    elif action == "confirm_ai_action":
        action_id = str(payload.get("actionId", ""))
        approve = bool(payload.get("approve", False))
        result = executor.confirm_action(action_id, approve=approve)
        ws.send(json.dumps({"type": "ai_task_result", "payload": result}, ensure_ascii=False))


def on_open(ws):
    ws.send(json.dumps({
        "type": "register_host",
        "deviceId": CFG["device_id"],
        "tempPassword": CFG["temp_password"],
        "fixedPassword": CFG.get("fixed_password", ""),
        "requireApproval": bool(CFG.get("require_approval", False)),
    }))


def on_message(ws, message):
    data = json.loads(message)
    msg_type = data.get("type")
    if msg_type == "registered":
        print("=" * 48)
        print("ID THIẾT BỊ CỦA BẠN :", data["deviceId"])
        print("MẬT KHẨU TẠM THỜI   :", data["tempPassword"])
        print("MẬT KHẨU CỐ ĐỊNH    :", "Đã bật" if data.get("fixedPasswordConfigured") else "Chưa đặt")
        print("=" * 48)
    elif msg_type == "connection_request":
        req_id = data.get("requestId")
        ws.send(json.dumps({"type": "approve_connection", "requestId": req_id, "approve": True}))
    elif msg_type == "controller_connected":
        print(f"[PHIÊN] Thiết bị điều khiển đã kết nối (controllerId={data.get('controllerId')})")
    elif msg_type == "command":
        try:
            execute_command(ws, data)
            ws.send(json.dumps({"type": "ack", "action": data.get("action"), "ok": True}))
        except Exception as exc:
            ws.send(json.dumps({"type": "ack", "action": data.get("action"), "ok": False, "error": str(exc)}))


def run_agent():
    while True:
        try:
            ws = websocket.WebSocketApp(
                CFG["relay_url"],
                on_open=on_open,
                on_message=on_message,
            )
            ws.run_forever(ping_interval=20, ping_timeout=10)
        except KeyboardInterrupt:
            sys.exit(0)
        except Exception as exc:
            print(f"[HOST] Mất kết nối, thử lại sau 3s: {exc}")
            time.sleep(3)


if __name__ == "__main__":
    run_agent()
