import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\b",
    r"\bdel\s+/f\b",
    r"\bformat\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bmkfs\b",
    r"\bdd\s+if=\b",
    r"\breg\s+delete\b",
]


def is_dangerous_command(text: str) -> bool:
    lowered = text.lower()
    return any(re.search(pat, lowered) for pat in DANGEROUS_PATTERNS)


class AuditLogger:
    def __init__(self, log_path: str = "audit_log.jsonl"):
        self.log_path = Path(log_path)

    def record(self, event: Dict[str, Any]):
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **event}
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class AITaskExecutor:
    def __init__(
        self,
        allowed_roots: List[str] = None,
        require_confirmation: bool = True,
        audit_logger: AuditLogger = None,
        openai_api_key: str = "",
        openai_model: str = "gpt-4o-mini",
    ):
        self.allowed_roots = [Path(r).resolve() for r in (allowed_roots or ["."])]
        self.require_confirmation = require_confirmation
        self.audit = audit_logger or AuditLogger()
        self.openai_api_key = openai_api_key or os.environ.get("OPENAI_API_KEY", "")
        self.openai_model = openai_model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self.pending_confirmations: Dict[str, Dict[str, Any]] = {}

    def search_files(self, keyword: str, max_results: int = 25) -> Dict[str, Any]:
        matches: List[str] = []
        kw_lower = keyword.lower().strip()
        for root in self.allowed_roots:
            if not root.exists():
                continue
            for dirpath, _, filenames in os.walk(root):
                for fname in filenames:
                    if kw_lower in fname.lower():
                        matches.append(str(Path(dirpath) / fname))
                        if len(matches) >= max_results:
                            break
                if len(matches) >= max_results:
                    break
        return {"tool": "search_files", "keyword": keyword, "count": len(matches), "matches": matches}

    def open_url(self, url: str) -> Dict[str, Any]:
        if not (url.startswith("http://") or url.startswith("https://")):
            url = "https://" + url
        webbrowser.open(url)
        return {"tool": "open_url", "url": url, "status": "opened"}

    def open_app(self, app_name: str) -> Dict[str, Any]:
        exe_path = shutil.which(app_name)
        if exe_path:
            subprocess.Popen([exe_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"tool": "open_app", "app": app_name, "executable": exe_path, "status": "launched"}
        if os.name == "nt":
            subprocess.Popen(["cmd", "/c", "start", "", app_name], shell=False)
            return {"tool": "open_app", "app": app_name, "status": "launched_via_start"}
        return {"tool": "open_app", "app": app_name, "status": "not_found"}

    def run_shell_safe(self, command: str, confirmed: bool = False) -> Dict[str, Any]:
        if self.require_confirmation and is_dangerous_command(command) and not confirmed:
            action_id = f"confirm_{int(time.time() * 1000)}"
            self.pending_confirmations[action_id] = {"tool": "run_shell", "command": command}
            return {
                "status": "confirmation_required",
                "actionId": action_id,
                "reason": "Lệnh có dấu hiệu tác động hệ thống/dữ liệu nhạy cảm",
                "command": command,
            }
        proc = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=20)
        return {
            "tool": "run_shell",
            "command": command,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-2000:],
            "stderr": proc.stderr[-2000:],
        }

    def _plan_with_llm(self, instruction: str) -> List[Dict[str, Any]]:
        if not self.openai_api_key:
            return []
        system_prompt = (
            "You are a desktop task planner. Return ONLY a JSON array of actions. "
            "Allowed tools: "
            '{"tool":"search_files","keyword":"..."}, '
            '{"tool":"open_url","url":"..."}, '
            '{"tool":"open_app","app":"..."}, '
            '{"tool":"run_shell","command":"..."}'
        )
        body = json.dumps({
            "model": self.openai_model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": instruction},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.openai_api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        content = payload["choices"][0]["message"]["content"].strip()
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
        parsed = json.loads(content)
        return parsed if isinstance(parsed, list) else []

    def _plan_rule_based(self, instruction: str) -> List[Dict[str, Any]]:
        text = instruction.strip()
        lower = text.lower()
        actions: List[Dict[str, Any]] = []

        file_match = re.search(r"(?:tìm(?: kiếm)?\s+(?:tệp|file|tài liệu)?\s*)(.+)", text, flags=re.IGNORECASE)
        if ("tìm" in lower or "search" in lower or "file" in lower or "tệp" in lower) and file_match:
            kw = file_match.group(1).strip().strip('"\'')
            if kw:
                actions.append({"tool": "search_files", "keyword": kw})
                return actions

        url_match = re.search(r"(https?://\S+|www\.\S+|[a-zA-Z0-9-]+\.(?:com|vn|org|net|io|ai|dev)(?:/\S*)?)", text)
        if url_match:
            actions.append({"tool": "open_url", "url": url_match.group(1)})
            return actions

        if "mở youtube" in lower:
            actions.append({"tool": "open_url", "url": "https://www.youtube.com"})
            return actions
        if "mở google" in lower:
            actions.append({"tool": "open_url", "url": "https://www.google.com"})
            return actions

        app_match = re.search(r"(?:mở|khởi chạy|open|launch)\s+(?:ứng dụng|app)?\s*([a-zA-Z0-9_.-]+)", text, flags=re.IGNORECASE)
        if app_match:
            actions.append({"tool": "open_app", "app": app_match.group(1)})
            return actions

        if lower.startswith("cmd:") or lower.startswith("shell:") or lower.startswith("chạy lệnh "):
            cmd = re.sub(r"^(?:cmd:|shell:|chạy lệnh\s+)", "", text, flags=re.IGNORECASE).strip()
            actions.append({"tool": "run_shell", "command": cmd})
            return actions

        return actions

    def execute_instruction(self, instruction: str, source: str = "chat") -> Dict[str, Any]:
        actions = []
        if self.openai_api_key:
            try:
                actions = self._plan_with_llm(instruction)
            except Exception:
                actions = []
        if not actions:
            actions = self._plan_rule_based(instruction)

        results = []
        for act in actions:
            tool = act.get("tool")
            if tool == "search_files":
                res = self.search_files(act.get("keyword", ""))
            elif tool == "open_url":
                res = self.open_url(act.get("url", ""))
            elif tool == "open_app":
                res = self.open_app(act.get("app", ""))
            elif tool == "run_shell":
                res = self.run_shell_safe(act.get("command", ""), confirmed=False)
            else:
                res = {"tool": tool, "status": "unsupported"}
            results.append(res)
            self.audit.record({"source": source, "instruction": instruction, "action": act, "result": res})

        return {
            "source": source,
            "instruction": instruction,
            "plannedActions": len(actions),
            "results": results,
        }

    def confirm_action(self, action_id: str, approve: bool) -> Dict[str, Any]:
        pending = self.pending_confirmations.pop(action_id, None)
        if not pending:
            return {"status": "not_found", "actionId": action_id}
        if not approve:
            res = {"status": "cancelled", "actionId": action_id}
            self.audit.record({"event": "confirm_cancelled", "actionId": action_id})
            return res
        res = self.run_shell_safe(pending["command"], confirmed=True)
        self.audit.record({"event": "confirm_approved", "actionId": action_id, "result": res})
        return res
