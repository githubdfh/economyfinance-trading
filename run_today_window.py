import asyncio, time, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, ".")
from scheduler import SignalCollector

CST = timezone(timedelta(hours=8))

async def main():
    now = datetime.now(CST)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    c = SignalCollector(config_path="config.yaml")
    c.with_analysis = True; c.with_importance = False; c.allow_rules_fallback = False
    c.read_output_dir = "./output/incomplete"
    c.export_targets = [
        {"name":"incomplete","output_dir":"./output/incomplete","include_importance":True,"min_importance":1,"suffix":"_incomplete"},
        {"name":"significant","output_dir":"./output/significant","include_importance":True,"min_importance":3,"suffix":"_significant"},
    ]
    c.config.setdefault("benefit_analysis", {})["mode"] = "llm"
    c._get_batch_window = lambda: (start.timestamp(), now.timestamp())
    print("WINDOW", start, "->", now)
    t=time.perf_counter()
    await c.init()
    c.setup_spiders()
    await c.start_batch(with_analysis=True)
    print("TOTAL %.1fs" % (time.perf_counter()-t))
asyncio.run(main())
