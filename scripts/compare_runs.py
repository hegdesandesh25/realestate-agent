import json, sys

runs = sys.argv[1:]                                     # e.g. baseline_v2 keyword hybrid
data = {r: json.load(open(f"runs/{r}.json"))["summary"] for r in runs}
metrics = list(data[runs[0]].keys())

print(f"{'metric':22s}" + "".join(f"{r:>15s}" for r in runs))
for m in metrics:
    print(f"{m:22s}" + "".join(f"{data[r].get(m, 0):>15.2f}" for r in runs))
