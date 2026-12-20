from collections import OrderedDict, deque
from datetime import datetime
from threading import RLock

class SessionMemory:
    """
    In-memory conversation buffer. Stores the last N messages.
    Lives in RAM — cleared when server restarts.
    Uses deque with maxlen so oldest messages drop automatically.
    """
    def __init__(self, max_messages: int = 10, max_sessions: int = 1000):
        self.max_messages = max_messages
        self.max_sessions = max_sessions
        self._sessions: OrderedDict[str, deque] = OrderedDict()
        self._lock = RLock()

    def _get_buffer(self, session_id: str) -> deque:
        messages = self._sessions.get(session_id)
        if messages is None:
            messages = deque(maxlen=self.max_messages)
            self._sessions[session_id] = messages
        self._sessions.move_to_end(session_id)
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)
        return messages

    def add_message(self, role: str, content: str, session_id: str = "default"):
        """Add a message. role = 'user' or 'assistant'."""
        with self._lock:
            self._get_buffer(session_id).append({
                "role": role,
                "content": content,
                "timestamp": datetime.now().isoformat()
            })

    def get_context_string(self, session_id: str = "default") -> str:
        """
        Returns conversation history as a formatted string
        ready to inject into a prompt.
        """
        with self._lock:
            messages = self._sessions.get(session_id)
            if not messages:
                return ""
            self._sessions.move_to_end(session_id)
            lines = ["Recent conversation:"]
            for msg in messages:
                prefix = "User" if msg["role"] == "user" else "Assistant"
                lines.append(f"{prefix}: {msg['content'][:200]}")
            return "\n".join(lines)

    def clear(self, session_id: str = "default"):
        """Clear the session — call this to start a new conversation."""
        with self._lock:
            self._sessions.pop(session_id, None)

    def __len__(self, session_id: str = "default"):
        with self._lock:
            return len(self._sessions.get(session_id, ()))

# Single global instance shared across the app
session_memory = SessionMemory(max_messages=10)        