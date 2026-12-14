"""Exploration: 12 minutes of churn, RSS from /metrics every 0.25 s."""
import asyncio, sys, json, httpx
from lab.env import load_api_key
from lab.server import Server
from lab.scenario import Context, LIGHT_MODELS, warm, observe, rss_samples
from lab.client import constant_rate
from lab.run import ASSET

async def main(extra_env, out):
    key = load_api_key()
    s = Server(key, env={"INFERENCE_MAX_ACTIVE_MODELS": "2", **extra_env}); s.start()
    try:
        async with httpx.AsyncClient(base_url=s.base_url) as c:
            ctx = Context(s, key, ASSET.read_bytes(), c)
            for m in LIGHT_MODELS: await warm(ctx, m)
            recs, obs = await observe(ctx, constant_rate(c, LIGHT_MODELS, ctx.image, key, 4, 720), settle_s=2)
            rss = rss_samples(obs.points); t0 = rss[0][0]
            per30 = [(round(t - t0), round(mb)) for t, mb in rss[::120]]
            json.dump({"env": extra_env, "rss": per30, "ok": sum(r.status == 200 for r in recs), "n": len(recs)}, open(out, "w"))
            print(extra_env, per30, flush=True)
    finally:
        s.stop()

env = dict(a.split("=", 1) for a in sys.argv[2:])
asyncio.run(main(env, sys.argv[1]))
