import json,sys,re,collections,pcbnew
d=json.load(open(sys.argv[1],encoding="utf-8")); b=pcbnew.LoadBoard(sys.argv[2])
sh={}
for fp in b.GetFootprints():
    for p in fp.Pads():
        if p.GetNetname(): sh.setdefault(p.GetNetname(),set()).add(fp.GetSheetname() or "board")
loc=collections.Counter(); glob=collections.Counter()
for v in d.get("unconnected_items",[]):
    m=re.search(r"\[([^\]]+)\]",v["items"][0]["description"]); n=m.group(1) if m else "?"
    s=sh.get(n,{"?"})
    (loc if len(s)==1 else glob)[(next(iter(s)) if len(s)==1 else "between blocks", n)]+=1
print("local opens by block:"); c=collections.Counter()
for (blk,n),k in loc.items(): c[blk]+=k
for blk,k in c.most_common(): print(f"  {k:3} {blk}: "+", ".join(f"{n}" for (b2,n) in loc if b2==blk))
print("between blocks:", sum(glob.values()), ", ".join(f"{n} {k}" for (_,n),k in glob.most_common()))
