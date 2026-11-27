import json, sys
def load(p):
    d = json.load(open(p)); d.pop("root", None); d.pop("ext", None); return d
for m in sys.argv[1:]:
    base, off, fo = (load(f"req_{m}_{x}.json") for x in ("base", "off", "flagoff"))
    n = len(base["all_requests"])
    print(m, "requests", n, len(off["all_requests"]), len(fo["all_requests"]),
          "| off == base:", off == base, "| flagoff == base:", fo == base, "| off == flagoff:", off == fo,
          "| bodies identical:", json.dumps(off["all_requests"]) == json.dumps(base["all_requests"]))
