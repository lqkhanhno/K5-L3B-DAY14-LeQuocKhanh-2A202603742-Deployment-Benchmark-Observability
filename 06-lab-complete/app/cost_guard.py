"""Reserve and reconcile the agent's shared daily LLM budget in Redis."""
from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException

from .config import settings
from .redis_client import r

NANOS_PER_USD = 1_000_000_000
INPUT_NANOS_PER_TOKEN = 150
OUTPUT_NANOS_PER_TOKEN = 600

reserve = r.register_script("""
local spent = tonumber(redis.call('GET', KEYS[1]) or '0')
local cost = tonumber(ARGV[1])
if spent + cost > tonumber(ARGV[2]) then
    return 0
end
redis.call('INCRBY', KEYS[1], cost)
redis.call('EXPIREAT', KEYS[1], ARGV[3])
return 1
""")

refund = r.register_script("""
if redis.call('EXISTS', KEYS[1]) == 1 then
    redis.call('DECRBY', KEYS[1], ARGV[1])
end
""")


def check_budget(input_tokens: int, max_output_tokens: int) -> tuple[str, int]:
    day = datetime.now(timezone.utc).date()
    midnight = datetime.combine(day + timedelta(days=1), time(), timezone.utc)
    key = f"day14:cost:{day.isoformat()}"
    reserved = input_tokens * INPUT_NANOS_PER_TOKEN + max_output_tokens * OUTPUT_NANOS_PER_TOKEN
    budget = int(settings.daily_budget_usd * NANOS_PER_USD)
    if not reserve(keys=[key], args=[reserved, budget, int(midnight.timestamp())]):
        raise HTTPException(status_code=402, detail="Daily LLM budget exceeded")
    return key, reserved


def record_cost(reservation: tuple[str, int], input_tokens: int, output_tokens: int) -> float:
    key, reserved = reservation
    actual = input_tokens * INPUT_NANOS_PER_TOKEN + output_tokens * OUTPUT_NANOS_PER_TOKEN
    if reserved != actual:
        refund(keys=[key], args=[reserved - actual])
    return actual / NANOS_PER_USD
