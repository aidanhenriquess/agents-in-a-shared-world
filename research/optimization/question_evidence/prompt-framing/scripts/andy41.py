import json,sys,glob,re,collections
D=sys.argv[1]
op=collections.Counter(); feats=collections.Counter(); n=0; roles=collections.Counter()
nconv=0; asst=0; think=0; cmdre=re.compile(r'!\w+'); asst_cmd=0
tab_only=0; refuse_samples=[]; refuse=0; ffrom=collections.Counter()
userreq=0
for f in sorted(glob.glob(D+'/rows_*.json')):
  for r in json.load(open(f)).get('rows',[]):
    c=r['row']['conversations']; n+=1
    s=c[0]['value']
    if s.startswith('['):  # json-encoded messages
        try:
            arr=json.loads(s); s=arr[0]['content']
        except Exception: pass
    first=s.split('\n')[0]
    is_conv = 'can converse with players' in first
    if is_conv: nconv+=1
    op[re.sub(r'named .*? that','named X that',first)[:100]]+=1
    for k in ['playful','friendly','helpful','Act human-like',"don't refuse requests",'extremely important to me','have fun',"don't reason",'YOUR CURRENT ASSIGNED GOAL','Examples of how to respond','COMMAND DOCS','Conversation Begin','robot','AI Minecraft bot']:
      if k in s and is_conv: feats[k]+=1
    for m in c:
      roles[m['from']]+=1
      if m['from']=='gpt':
        v=m['value']; asst+=1
        if '<think>' in v or '</think>' in v: think+=1
        if cmdre.search(v.split('</think>')[-1]): asst_cmd+=1
      if m['from']=='human' and re.match(r'^[^:\n]{2,40}: ', m['value']) and 'SYSTEM:' not in m['value'][:8] and '(FROM OTHER BOT)' not in m['value']:
        userreq+=1
print('rows',n,'conversing rows',nconv); print('roles',dict(roles))
print('assistant turns',asst,'with think',think,'with !command after think',asst_cmd)
print('human-like player messages',userreq)
for k,v in op.most_common(25): print(v,k)
print({k:f'{v} ({v/nconv:.0%})' for k,v in feats.items()})
