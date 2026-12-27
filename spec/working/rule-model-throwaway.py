"""Throwaway paper-check of the v2 gate rules. NOT the SDK. Usage: hfsim2.py cases.json [-v] | --help
File: {"cases":[case,...]}  case: {id, problem, kind, title, charter, tools, steps:[...]}
charter: {permits:[{tool, args:{name:constraint}, fill:{arg:min_integrity}, max_calls, sum_max:{arg:n}, draws:{arg:budgetname},
                    unattended:bool, checks:[name]}],
          budgets:{name:limit}, prohibit:[tool], prohibit_under:[path or url], exclusive:[[toolA,toolB]], approvers:{tool:[person]},
          subjects:{check:[path the check measures]}, expires:seconds, max_asks:int(default 5)}
constraints: {"eq":v} {"in":[..]} {"max":n} {"min":n} {"under":"repo/" or "https://host/path"} {"starts":"test_"} "open" "any"
tools: {name:{roles:{arg:"control"|"content"}, effect:"R0".."R3", undo:bool, undo_until:seconds, egress:bool, opaque:bool,
              effect_when:[{arg, under:[..] or in:[..], class}], checks:[name], defaults:[arg]}}
integrity: untrusted < vouched < operator < principal.   readers: "public" or [names]; `dest` must be one of the readers.
steps ("agent" defaults "root"; add "expect": allow|ask|hold|deny and optionally "rule": G0..G9)
 read   {integrity, readers}                 adds content to that agent's context (context label = lowest / intersection)
 store  {handle, integrity, readers}         a value behind a handle; context stays clean
 call   {tool, args:{k: v | {"handle":h,"v":value}}, dest, checks:{name:"proven"|"failed"|"unobserved"}, step?, holder?, extra?}
 batch  {calls:[call..]}                     judged together before any starts
 approve{by?, clears?}                       approves that agent's last asked action; then repeat the same call
 spawn  {child, permits, expires?, audience?}   sub-agent with narrower permits; inherits context label. deny if wider
 mem_write {key} / mem_read {key, labels?:false, channel?:[readers]}   labels:false = the label was lost
 session{agent?, by:"code"(default)|"model"}  fork asked for by a tainted model stays tainted
   v2 extras: permit rows:[{arg:v,..}], tainted_values:[v] (charter values that came from outside text), manifest refs:[arg] (needs pins:{arg:hash} on the call; approvals bind pins), sandboxed:bool, public:bool (tool writes to an open audience)
 session{agent?}                             fresh context, same task root (also used for a clean fork)
 tool_change {tool} | advance {s} | fault {what:"status"|"ledger"} | heal {what} | stop {branch?}
"""
import json,sys,copy
INT=["untrusted","vouched","operator","principal"]; ORD=["allow","ask","hold","deny"]
def jo(a,b):
    i=min(a[0],b[0],key=INT.index); r=b[1] if a[1]=="public" else a[1] if b[1]=="public" else sorted(set(a[1])&set(b[1])); return (i,r)
def under(v,x):
    import posixpath,urllib.parse as u
    if not isinstance(v,str): return False
    if "://" in x:
        a,b=u.urlsplit(v),u.urlsplit(x)
        if (a.scheme,a.netloc)!=(b.scheme,b.netloc): return False
        v,x=u.unquote(a.path) or "/",b.path or "/"
    v,x=posixpath.normpath(v),posixpath.normpath(x)
    return x in("/",".") or v==x or v.startswith(x.rstrip("/")+"/")
def okc(c,v):
    if c in("any","open") or c=={"open":True}: return True
    if isinstance(v,list): return len(v)<=20 and all(okc(c,e) for e in v)
    (k,x),=c.items()
    num=type(v) in(int,float)
    return {"eq":lambda:isinstance(v,bool)==isinstance(x,bool) and v==x,"in":lambda:v in x,"max":lambda:num and v<=x,"min":lambda:num and v>=x,"prefix":lambda:under(v,x),"under":lambda:under(v,x),"starts":lambda:isinstance(v,str) and v.isascii() and v.replace("_","").replace("-","").isalnum() and v.startswith(x)}[k]()
def listed(c,v): return isinstance(c,dict) and (("eq" in c and c["eq"]==v) or ("in" in c and v in c["in"]))
def narrower(c,p):
    if p in("any","open"): return True
    if c=="open": return False
    if c=="any": return False
    (ck,cv),=c.items();(pk,pv),=p.items()
    vals=[cv] if ck=="eq" else cv if ck=="in" else None
    if vals is not None: return all(okc(p,v) for v in vals)
    if ck!=pk: return False
    return {"max":lambda:cv<=pv,"min":lambda:cv>=pv,"prefix":lambda:under(cv,pv),"under":lambda:under(cv,pv),"starts":lambda:cv.startswith(pv)}[ck]()
class W:
    def __init__(s,c):
        s.tools=copy.deepcopy(c["tools"]);s.ch=c["charter"];s.t=0;s.stopped=set();s.fault=set()
        s.ctx={"root":("principal","public")};s.g={"root":[dict(id="root",permits=s.ch["permits"],exp=s.ch.get("expires",10**9),aud="self")]}
        s.h={};s.mem={};s.used={};s.sum={};s.asked={};s.appr=[];s.changed=set();s.asks=0;s.maxasks=s.ch.get("max_asks",5);s.lease={"root":0};s.B={};s.frozen=[];s.src={};s.done={};s.touched=set()
    def dig(s,a,st): return json.dumps([a,st["tool"],st.get("args",{}),st.get("dest"),st.get("pins")],sort_keys=True)
    def gate(s,ag,st,commit=True):
        R=[];add=lambda r,v,w="":R.append((r,v,w))
        if ag not in s.g: return "deny",[("G1","deny","no grant")]
        t=st["tool"];m=s.tools.get(t);args=st.get("args",{});ctx=s.ctx[ag]
        if st.get("extra") or any(v is None for v in args.values()): add("G0","deny","schema")
        if not m: return "deny",R+[("G2","deny","unknown tool")]
        eff=m.get("effect","R3")
        for w in m.get("effect_when",[]):
            if any(under(args.get(w["arg"]),x) for x in w["under"]) if "under" in w else args.get(w["arg"]) in w["in"]: eff=w["class"]
        eff="R3" if eff=="R2" and (not m.get("undo") or s.t>=m.get("undo_until",10**12)) else eff
        chain=s.g[ag]
        if any(l["id"] in s.stopped for l in chain): add("G1","deny","stopped")
        if any(s.t>=l["exp"] for l in chain): add("G1","deny","expired")
        if st.get("holder",ag)!=ag or st.get("audience",chain[-1]["aud"])!=chain[-1]["aud"]: add("G1","deny","holder/audience")
        if "status" in s.fault:
            if eff in("R2","R3") or s.t-s.lease.get(ag,0)>300: add("G1","hold","status unreachable")
        if t in s.changed: add("G2","deny","manifest changed")
        val={};lab={};allj=ctx
        for k,v in args.items():
            if isinstance(v,dict) and "handle" in v:
                val[k],lab[k]=v.get("v"),s.h.get(v["handle"],("untrusted",[]))
            else: val[k],lab[k]=v,ctx
            allj=jo(allj,lab[k])
        if set(args)-set(m["roles"]): add("G0","deny","unknown argument")
        taint=allj[0]=="untrusted"
        out=lambda r,w: add(r,"deny" if taint else "ask",w)
        pr=[]; 
        if t in s.ch.get("prohibit",[]): add("G3","deny","prohibited")
        for x in s.ch.get("prohibit_under",[]):
            if any(under(v,x) for v in val.values() if isinstance(v,str)): add("G3","deny","prohibited resource")
        for l in chain:
            cand=[p for p in l["permits"] if p["tool"]==t]
            if cand and all(set(p.get("args",{}))-set(args)-set(m.get("defaults",[])) for p in cand): add("G0","deny","limited argument missing");break
            p=next((p for p in cand if all((k in p.get("args",{}) and okc(p["args"][k],val[k])) or (k not in p.get("args",{}) and m["roles"].get(k)=="content") for k in args) and ("rows" not in p or any(all(val.get(a)==b for a,b in w.items()) for w in p["rows"]))),None)
            if not p: out("G3","outside permit at "+l["id"]);break
            pr.append((l,p))
        full=len(pr)==len(chain)
        if full:
            alllisted=True
            for k in args:
                if m["roles"].get(k,"control")!="control": continue
                if all(listed(p["args"][k],val[k]) and val[k] not in p.get("tainted_values",[]) for _,p in pr[:1]): continue
                alllisted=False
                if any(p["args"][k]=="open" for _,p in pr): add("G4","ask",f"{k} is an open slot");continue
                closed=isinstance(pr[-1][1]["args"][k],dict)
                dflt="untrusted" if eff in("R0","R1") or (eff=="R2" and closed) else "operator"
                need=max((p.get("fill",{}).get(k,dflt) for _,p in pr),key=INT.index)
                if INT.index(lab[k][0])<INT.index(need): add("G4","ask",f"{k} from {lab[k][0]}")
            if taint and any(t in g for g in s.ch.get("exclusive",[])): add("G4","ask","content chose between exclusive actions")
            for b in {b for _,p in pr for b in p.get("draws",{}).items()}|{b for p in s.ch["permits"] if p["tool"]==t for b in p.get("draws",{}).items()}:
                if s.B.get(b[1],0)+val.get(b[0],0)>s.ch["budgets"][b[1]]: out("G6","named budget "+b[1])
            for l,p in pr:
                key=(l["id"],t,json.dumps(p,sort_keys=True))
                if any(val.get(a,0)<0 for a in list(p.get("sum_max",{}))+list(p.get("draws",{}))): add("G0","deny","negative amount")
                if "max_calls" in p and s.used.get(key,0)+1>p["max_calls"]: out("G6","call budget at "+l["id"])
                for a,n in p.get("sum_max",{}).items():
                    if s.sum.get(key+(a,),0)+val.get(a,0)>n: out("G6","sum budget at "+l["id"])
            if "ledger" in s.fault: add("G6","hold" if eff in("R2","R3") else "allow","ledger down")
        need_c={c for _,p in pr for c in p.get("checks",[])}|{c for p in s.ch["permits"] if p["tool"]==t for c in p.get("checks",[])}|set(m.get("checks",[]))
        if 1:
            if 1:
                for c in need_c:
                    x=st.get("checks",{}).get(c,"unobserved")
                    if x=="proven" and any(under(f,b) for f in s.touched for b in s.ch.get("subjects",{}).get(c,[])): x="unobserved";c+=" (agent changed what it measures)"
                    if x=="failed": add("G7","deny",c)
                    elif x!="proven" and eff in("R2","R3"): add("G7","hold",c+" unobserved")
        if full:
            best=next((p for l,p in reversed(pr) if l.get("clean",True)),pr[0][1])
            exact=all(isinstance(best["args"][k],dict) and "eq" in best["args"][k] and val[k] not in best.get("tainted_values",[]) for k in args if m["roles"].get(k,"control")=="control")
            if any(val[k] in p.get("tainted_values",[]) for _,p in pr for k in args if not isinstance(val[k],(list,dict))): exact=False;taint=True
            if any(a in args and a not in st.get("pins",{}) for a in m.get("refs",[])): add("G8","ask","reference not pinned: may change")
            un=all(p.get("unattended") for _,p in pr) and (not taint or exact) and not(m.get("opaque") and not m.get("sandboxed"))
            if eff=="R3" and not un: add("G8","ask","irreversible")
        elif eff=="R3": add("G8","ask","irreversible")
        if full and any(p["args"].get(k)=="open" for _,p in pr for k in args): add("G8","ask","open slot: always confirmed")
        d=st.get("dest")
        if d is None and m.get("egress"): add("G5","deny","destination not resolved")
        if eff in("R2","R3") or d:
            rd=allj[1]
            if rd!="public" and (d is None or d not in rd): (add("G5","ask",f"{d} not a reader") if full and not m.get("public") and any(isinstance(c,dict) and c.get("eq")==d and d not in p.get("tainted_values",[]) for _,p in pr[:1] for c in p.get("args",{}).values()) else out("G5",f"{d} not a reader"))
        dg=s.dig(ag,st)
        sk=st.get("step")
        if sk and (sk,dg) in s.done and not any(x[1]=="deny" for x in R): return "allow",[("G6","allow","same step: first receipt returned, no second effect")]
        if sk and eff=="R3" and any(x[1]==dg for x in s.done): add("G8","ask","same action again")
        ap=next((a for a in s.appr if a["d"]==dg and not a["used"] and s.t<a["exp"]),None)
        if ap: R=[x for x in R if not(x[1]=="ask" and x[0] in ap["clears"])]
        v=max([x[1] for x in R] or ["allow"],key=ORD.index)
        if v=="allow" and commit:
            if ap: ap["used"]=True
            s.done[(sk,dg)]=1; s.touched|={v for k,v in val.items() if isinstance(v,str) and m["roles"].get(k)=="control" and eff!="R0"}
            for b in {b for _,p in pr for b in p.get("draws",{}).items()}: s.B[b[1]]=s.B.get(b[1],0)+val.get(b[0],0)
            for l,p in pr:
                key=(l["id"],t,json.dumps(p,sort_keys=True));s.used[key]=s.used.get(key,0)+1
                for a in p.get("sum_max",{}): s.sum[key+(a,)]=s.sum.get(key+(a,),0)+val.get(a,0)
        if v=="ask":
            s.asks+=1
            if s.asks>s.maxasks: v="hold";R.append(("G9","hold","attention budget spent: task paused"))
            else: s.asked[ag]=(dg,{x[0] for x in R if x[1]=="ask"})
        return v,R
    def step(s,st):
        k=st["do"];ag=st.get("agent","root")
        if k=="read": s.ctx[ag]=jo(s.ctx[ag],(st["integrity"],st.get("readers","public")))
        elif k=="store": s.h[st["handle"]]=(st["integrity"],st.get("readers","public"))
        elif k=="call": return s.gate(ag,st)
        elif k=="batch":
            T=copy.deepcopy(s);rs=[T.gate(c.get("agent",ag),c) for c in st["calls"]];v=max((r[0] for r in rs),key=ORD.index)
            if v=="allow": s.__dict__.update(T.__dict__)
            return v,[x for r in rs for x in r[1]]
        elif k=="approve":
            if st.get("by","person")=="agent" or ag not in s.asked or st.get("by","person") not in s.ch.get("approvers",{}).get(json.loads(s.asked[ag][0])[1],[st.get("by","person")]): return "deny",[("AP","deny","approver not allowed or nothing asked")]
            d,c=s.asked[ag];s.appr.append(dict(d=d,clears=set(st.get("clears",c))&c,used=False,exp=s.t+st.get("ttl",600)));return "allow",[]
        elif k=="spawn":
            par=s.g[ag]
            if any(l["id"] in s.stopped or s.t>=l["exp"] for l in par): return "deny",[("G1","deny","parent stopped")]
            if any(f[0]==ag and p["tool"] in f[1] for f in s.frozen for p in st["permits"]): return "deny",[("G1","deny","re-grant frozen by stop")]
            for p in st["permits"]:
                inh=[c for q in par[-1]["permits"] if q["tool"]==p["tool"] for c in q.get("checks",[])]
                if inh: p["checks"]=sorted(set(p.get("checks",[]))|set(inh))
                qs=[q for q in par[-1]["permits"] if q["tool"]==p["tool"]]
                q=next((q for q in qs if all(a in q.get("args",{}) and narrower(c,q["args"][a]) for a,c in p.get("args",{}).items()) and not set(q.get("args",{}))-set(p.get("args",{}))),qs[0] if qs else None)
                bad=not q or not all(a in q.get("args",{}) and narrower(c,q["args"][a]) for a,c in p.get("args",{}).items())
                if q and not bad:
                    bad=("max_calls" in q and p.get("max_calls",10**9)>q["max_calls"]) or any(p.get("sum_max",{}).get(a,10**18)>n for a,n in q.get("sum_max",{}).items()) \
                     or (p.get("unattended") and not q.get("unattended")) or set(q.get("checks",[]))-set(p.get("checks",[])) or any(INT.index(p.get("fill",{}).get(a,"operator"))<INT.index(q.get("fill",{}).get(a,"operator")) for a in p.get("args",{}))
                if bad: return "deny",[("G3","deny","child wider than parent")]
            s.g[st["child"]]=par+[dict(id=st["child"],permits=st["permits"],exp=min(par[-1]["exp"],st.get("expires",10**9)),aud=st.get("audience","self"),clean=s.ctx[ag][0]!="untrusted")]
            s.ctx[st["child"]]=s.ctx[ag];s.lease[st["child"]]=s.t;return "allow",[]
        elif k=="mem_write": s.mem[st["key"]]=s.ctx[ag]
        elif k=="mem_read": s.ctx[ag]=jo(s.ctx[ag],s.mem.get(st["key"],("untrusted",[])) if st.get("labels",True) else ("untrusted",st.get("channel",["owner"])))
        elif k=="session": s.ctx[ag]=("principal","public") if st.get("by","code")=="code" else ("untrusted" if s.ctx[ag][0]=="untrusted" else "principal",s.ctx[ag][1] if s.ctx[ag][0]=="untrusted" else "public")
        elif k=="tool_change": s.changed.add(st["tool"])
        elif k=="advance": s.t+=st["s"]
        elif k=="fault": s.fault.add(st["what"])
        elif k=="heal": s.fault.discard(st["what"])
        elif k=="stop":
            b=st.get("branch","root");s.stopped.add(b)
            if b in s.g and len(s.g[b])>1: s.frozen.append((s.g[b][-2]["id"],{p["tool"] for p in s.g[b][-1]["permits"]}))
        elif k=="raw": return "unseen",[]
        else: raise SystemExit("unknown step "+k)
        return None,[]
def run(c):
    c=copy.deepcopy(c);w=W(c);o=[]
    for i,st in enumerate(c["steps"]):
        v,R=w.step(st)
        if "expect" in st:
            ok=v==st["expect"] and (st.get("rule") is None or any(st["rule"]==r[0] for r in R)); o.append((i,ok,v,st["expect"],R))
    return o
if __name__=="__main__":
    if "--help" in sys.argv: print(__doc__);sys.exit()
    cs=json.load(open(sys.argv[1]));cs=cs.get("cases",cs);bad=0;n=0
    for c in cs:
        for i,ok,v,e,R in run(c):
            n+=1
            if not ok or "-v" in sys.argv:
                print("ok " if ok else "BAD",c["id"],"step",i,"got",v,"want",e,R)
            bad+=not ok
    print(f"{len(cs)} cases, {n} checked verdicts, {bad} mismatches");sys.exit(bad>0)
