"""Time the answer step on a cloud VM at several core counts, using the exact prompts from our laptop tests.

  python3 speedtest.py 4 8 16      -> results.json + a table

Same settings as answer_writer.py and config.json (qwen3:4b-instruct, temperature 0, 16,384 token window, no thinking).
num_thread limits how many cores the model uses, so one big VM stands in for the smaller sizes."""
import json, platform, statistics, subprocess, sys, time, urllib.request

MODEL = "qwen3:4b-instruct"
prompts = json.load(open("prompts.json", encoding="utf-8"))


def chat(messages, threads):
    body = {"model": MODEL, "messages": messages, "stream": False, "think": False,
            "options": {"temperature": 0, "num_ctx": 16384, "num_thread": threads}}
    req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=3600) as r:
        out = json.load(r)
    return out, round(time.time() - t, 1)


cpu = subprocess.run("lscpu | grep 'Model name'", shell=True, capture_output=True, text=True).stdout.strip()
results = {"cpu": cpu, "machine": platform.node(), "runs": {}}
print(cpu)
for threads in map(int, sys.argv[1:]):
    chat([{"role": "user", "content": "hi"}], threads)  # reload the model with this thread count
    rows = []
    for p in prompts:
        out, secs = chat(p["messages"], threads)
        rows.append({"q": p["q"], "total_s": secs, "prompt_tokens": out.get("prompt_eval_count"),
                     "answer": out["message"]["content"][:200]})
        print(f"{threads:>2} threads {secs:7.1f}s  {p['q'][:60]}", flush=True)
    results["runs"][threads] = rows
    json.dump(results, open("results.json", "w"), indent=1)

print("\nthreads | typical (median) | kilogram question | hollow section question")
for threads, rows in results["runs"].items():
    t = {r["q"][:20]: r["total_s"] for r in rows}
    print(f"{threads:>7} | {statistics.median(r['total_s'] for r in rows):>9.1f}s | "
          f"{t['How many pounds are ']:>9.1f}s | {t['What is the weight p']:>9.1f}s")
