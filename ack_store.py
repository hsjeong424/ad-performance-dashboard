"""데이터 품질 경고를 '확인함' 처리하면 다음날까지 재노출되지 않도록 파일에 기록한다."""
import json
import os

ACK_FILE = os.path.join(os.path.dirname(__file__), "state", "acks.json")


def _load() -> set[str]:
    if not os.path.exists(ACK_FILE):
        return set()
    with open(ACK_FILE, encoding="utf-8") as f:
        return set(json.load(f))


def is_acked(key: str) -> bool:
    return key in _load()


def ack(key: str) -> None:
    acks = _load()
    acks.add(key)
    os.makedirs(os.path.dirname(ACK_FILE), exist_ok=True)
    with open(ACK_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(acks), f, ensure_ascii=False, indent=2)


def unack(key: str) -> None:
    acks = _load()
    acks.discard(key)
    os.makedirs(os.path.dirname(ACK_FILE), exist_ok=True)
    with open(ACK_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(acks), f, ensure_ascii=False, indent=2)
