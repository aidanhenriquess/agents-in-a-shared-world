import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
def strip(o):
    o = dict(o); o.pop('root', None); return o
A, Bb = strip(a), strip(b)
same = json.dumps(A['all_requests'], sort_keys=True) == json.dumps(Bb['all_requests'], sort_keys=True)
docs = A['command_docs'] == Bb['command_docs']
convo = all(json.dumps(A['convo'][k], sort_keys=True) == json.dumps(Bb['convo'][k], sort_keys=True) for k in A['convo'])
br = json.dumps(A['bot_responder'], sort_keys=True) == json.dumps(Bb['bot_responder'], sort_keys=True)
print(f"{sys.argv[2].split('/')[-1]}: requests={len(A['all_requests'])}/{len(Bb['all_requests'])} identical_requests={same} docs={docs} convo={convo} bot_responder={br}")
