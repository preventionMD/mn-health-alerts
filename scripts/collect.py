"""Public-source collector; no dependencies, paid API or credentials."""
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from enrich import Enricher, extract_mdh
from weather_text import enrich_hwo
import air_quality
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError, URLError
from policy import decorate, relevance, GEO
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/"site"/"data.json"
NWS="https://api.weather.gov/alerts/active?area=MN"
NWS_HISTORY="https://api.weather.gov/alerts?area=MN&limit=500"
MDH_BACKUP="www.web.health.state.mn.us"
MDH="https://www.health.state.mn.us/news/pressrel/index.html"
MPCA="https://www.pca.state.mn.us/news-and-stories"
TITLES={"Blizzard Warning":"暴风雪警报","Winter Storm Warning":"冬季风暴警报","Winter Weather Advisory":"冬季天气提示","Winter Storm Watch":"冬季风暴监视","Tornado Warning":"龙卷风警报","Tornado Watch":"龙卷风监视","Severe Thunderstorm Warning":"强雷暴警报","Severe Thunderstorm Watch":"强雷暴监视","Flash Flood Warning":"山洪警报","Flood Warning":"洪水警报","Flood Watch":"洪水监视","Extreme Cold Warning":"极端寒冷警报","Extreme Cold Watch":"极端寒冷监视","Cold Weather Advisory":"寒冷天气提示","Heat Advisory":"高温提示","Extreme Heat Warning":"极端高温警报","Air Quality Alert":"空气质量警报","Dense Fog Advisory":"浓雾提示","High Wind Warning":"大风警报","Wind Advisory":"大风提示","Ice Storm Warning":"冰暴警报","Red Flag Warning":"火险红旗警报","Special Weather Statement":"特别天气声明"}
def now(): return datetime.now(timezone.utc).isoformat()
def read(url):
    contact=os.getenv("NWS_CONTACT","")
    req=Request(url,headers={"User-Agent":"MN Community Health Alerts pilot "+contact,"Accept":"application/geo+json" if urlparse(url).hostname=="api.weather.gov" else "text/html","Accept-Encoding":"identity"})
    with urlopen(req, timeout=45) as r:
        final=urlparse(r.geturl())
        if final.scheme!="https" or final.hostname not in {"api.weather.gov","www.health.state.mn.us","health.state.mn.us","www.health.mn.gov","health.mn.gov","www2cdn.web.health.state.mn.us","www.web.health.state.mn.us","www.pca.state.mn.us"}:
            raise ValueError("Unexpected redirect")
        return r.read(8_000_000).decode("utf-8")
def weather(raw,history=False):
    doc=json.loads(raw)
    if not isinstance(doc.get("features"),list): raise ValueError("Unexpected NWS response")
    rows=[]
    for f in doc["features"]:
        p=f.get("properties",{})
        if p.get("status")!="Actual" or (not history and p.get("messageType")=="Cancel"): continue
        event=p.get("event","Weather alert")
        fid=f.get("id") or p.get("id")
        if not fid: continue
        link=p.get("web")
        if not isinstance(link,str) or not link.startswith("https://"): link=fid if fid.startswith("https://api.weather.gov/") else NWS
        rows.append({"id":fid,"source":"NWS","category":"空气质量" if event=="Air Quality Alert" else "天气","title":TITLES.get(event,"天气通知（请核对英文名称）"),"original":event,"area":p.get("areaDesc"),"sent":p.get("sent"),"expires":p.get("expires"),"severity":p.get("severity"),"urgency":p.get("urgency"),"description":p.get("description") or "", "instruction":p.get("instruction") or "", "url":link,"kind":"weather","ugcs":p.get("geocode",{}).get("UGC",[]),"same":p.get("geocode",{}).get("SAME",[]),"vtec":p.get("parameters",{}).get("VTEC",[]),"message_type":p.get("messageType"),"refs":p.get("references",[]),"weather_state":("cancelled" if p.get("messageType")=="Cancel" else "historical" if history else "active")})
    return rows
class Links(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.href=None; self.words=[]; self.links=[]; self.context=""
    def handle_starttag(self,tag,attrs):
        if tag=="a": self.href=dict(attrs).get("href"); self.words=[]
    def handle_data(self,data):
        if self.href is not None: self.words.append(data)
        else: self.context=(self.context+" "+data)[-200:]
    def handle_endtag(self,tag):
        if tag=="a" and self.href is not None:
            self.links.append((self.href," ".join(" ".join(self.words).split()),self.context)); self.href=None
def category(title,source):
    t=title.lower()
    for rx,name in [(r"air quality|wildfire smoke","空气质量"),(r"drinking water|boil water|water contamination|public water","饮水安全"),(r"spill|chemical|hazardous|pfas|pollution|contaminat|enforcement","环境污染"),(r"measles|tuberculosis|outbreak|rabies|influenza|hepatitis|infect|disease|exposure","公共卫生"),(r"recall|salmonella|listeria|e\. coli|foodborne","食品安全")]:
        if re.search(rx,t): return name
    return "卫生部门公告" if source=="MDH" else "环境部门公告"
def event_type(title):
    t=title.lower()
    if re.search(r"inspect|licens|regulat|public hearing|certificat|enforcement",t):return "行政监管／公共事务"
    if re.search(r"outbreak|exposure|recall|linked to|health officials warn",t):return "健康风险相关公告"
    if re.search(r"alert|advisory|warning",t):return "警示相关公告（核对原文）"
    return "一般部门公告"
def news(raw,source,base):
    p=Links(); p.feed(raw); rows=[]; seen=set()
    for href,title,context in p.links:
        url=urljoin(base,href); u=urlparse(url)
        if source=="MDH":
            ok=u.hostname in {"www.health.state.mn.us","health.state.mn.us","www.health.mn.gov","health.mn.gov","www2cdn.web.health.state.mn.us","www.web.health.state.mn.us"} and re.search(r"/news/pressrel/\d{4}/[^/]+\.html$",u.path)
        else: ok=u.hostname=="www.pca.state.mn.us" and re.fullmatch(r"/news-and-stories/[^/]+",u.path)
        if source=="MDH" and ok:url="https://www.health.state.mn.us"+u.path
        if not ok or len(title)<18 or url in seen or re.search(r"^20\d{2} News Releases$",title): continue
        seen.add(url); cat=category(title,source)
        match=re.findall(r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+\d{1,2},\s+20\d{2}\b", " ".join(context.split()))
        published=match[-1] if match else None
        rows.append({"id":url,"source":source,"category":cat,"event_type":event_type(title),"title":cat+"｜官方公告","original":title,"area":None,"published":published,"sent":None,"expires":None,"url":url,"kind":"news"})
        if len(rows)>=25: break
    if not rows: raise ValueError("No article links detected; source may have changed")
    return rows

CACHE_DIR=ROOT/"cache"
STATE=CACHE_DIR/"history.json"
QUEUE=CACHE_DIR/"retry.json"
LOG=CACHE_DIR/"diagnostics.json"
OFFICES=("ARX","MPX","DLH","FGF","FSD","ABR")
def loadjson(p,default):
    try:return json.loads(p.read_text())
    except (FileNotFoundError,ValueError):return default
def savejson(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix(".tmp");temp.write_text(json.dumps(obj,ensure_ascii=False,indent=1)+"\n");temp.replace(p)
def parse_dt(s):
    try:return datetime.fromisoformat(s.replace("Z","+00:00"))
    except (ValueError,AttributeError,TypeError):return datetime(1970,1,1,tzinfo=timezone.utc)
def parse_news_date(s):
    if not s:return datetime(1970,1,1,tzinfo=timezone.utc)
    for f in ("%b %d, %Y","%B %d, %Y"):
        try:return datetime.strptime(s.replace(".",""),f).replace(tzinfo=timezone.utc)
        except ValueError:pass
    return parse_dt(s)
def transient(e):
    if isinstance(e,HTTPError):return e.code in (408,429,500,502,503,504)
    return isinstance(e,(TimeoutError,URLError,ConnectionError))
def diag(log,stage,url,result,error=None):
    rec={"time":now(),"stage":stage,"url":url,"result":result}
    if error is not None:rec.update(error_type=type(error).__name__,error=str(error)[:220],http_status=getattr(error,"code",None))
    log.append(rec);print(json.dumps(rec,ensure_ascii=False),flush=True)
def request(url,stage,log,parse=lambda x:x,backup=None):
    # Do not try alternative hosts after 401/403 or other access-denied responses.
    try:
        value=parse(read(url));diag(log,stage,url,"success");return value,url
    except Exception as e:
        diag(log,stage,url,"failure",e)
        if not transient(e):raise
        if isinstance(e,HTTPError) and e.code==429:raise
        if isinstance(e,HTTPError) and e.headers and e.headers.get("Retry-After"):raise
        # NWS advises spacing alerts requests; same endpoint retry only on next run.
        if urlparse(url).hostname=="api.weather.gov":raise
        time.sleep(5)
        try:
            value=parse(read(url));diag(log,stage,url,"success_retry");return value,url
        except Exception as e2:
            diag(log,stage,url,"failure_retry",e2)
            if not backup or not transient(e2) or isinstance(e2,HTTPError) and (e2.code==429 or e2.headers and e2.headers.get("Retry-After")):raise
            time.sleep(5)
            try:
                value=parse(read(backup));diag(log,stage,backup,"success_official_alternative");return value,backup
            except Exception as e3:diag(log,stage,backup,"failure",e3);raise
def pending(queue,row,error,stage="detail"):
    key=row["id"]; old=queue.get(key,{})
    attempts=old.get("attempts",0)+1
    # Backoff 30, 60, 120, 240, maximum 12 hours. No bypass of access controls.
    wait=min(720,30*2**min(attempts-1,5))
    if isinstance(error,HTTPError) and error.headers and error.headers.get("Retry-After"):
        ra=error.headers["Retry-After"]
        try:wait=max(wait,int(ra)/60)
        except ValueError:
            from email.utils import parsedate_to_datetime
            try:wait=max(wait,(parsedate_to_datetime(ra)-datetime.now(timezone.utc)).total_seconds()/60)
            except Exception:pass
    if isinstance(error,HTTPError) and error.code in (401,403):wait=max(wait,720)
    queue[key]={"attempts":attempts,"stage":stage,"next_attempt":(datetime.now(timezone.utc)+timedelta(minutes=wait)).isoformat(),"last_error":str(error)[:200],"http_status":getattr(error,"code",None)}
def update_article(row,enricher,queue,log):
    old=dict(row); url=row["url"]; alt="https://"+MDH_BACKUP+urlparse(url).path
    try:
        (title,body),used=request(url,"mdh_detail",log,lambda raw:extract_mdh(raw,row["original"]),alt)
        row["detail_checked"]=now();row["detail_source"]=used
        # Preserve previous successful translation only when the exact body is unchanged.
        for k in ("title_zh","body_zh","summary","evidence","reviewed","content_hash","translation_status","model"):row.pop(k,None)
        try:enricher.apply(row,title,body)
        except Exception as e:
            row["detail_status"]="ok";row["body_en"]=body;row["translation_status"]="failed"
            if old.get("body_en")==body and old.get("translation_status")=="machine":
                for key in ("title_zh","body_zh","summary","evidence","reviewed","content_hash","translation_status","model"):
                    if key in old:row[key]=old[key]
            pending(queue,row,e,"translation");diag(log,"mdh_translation",url,"failure",e)
            decorate(row);return
        queue.pop(row["id"],None)
    except Exception as e:
        row.update(old);row["detail_status"]="cached" if row.get("body_en") else "failed";row["last_detail_error"]=str(e)[:150]
        pending(queue,row,e)
        if not row.get("title_zh"):
            try:enricher.title_only(row)
            except Exception as er:diag(log,"title_translation",url,"failure",er)
    decorate(row)
def outlook(doc,office):
    text=doc.get("productText","")
    if not text or not doc.get("issuanceTime"):raise ValueError("Missing outlook body")
    # Keep only product segments whose UGC header lists Minnesota zones.
    segments=[]; codes=set(); areas=[]; full=[]
    for seg in text.split("$$"):
        m=re.search(r"(?m)^(?:[A-Z]{2}[ZC]\d{3}[^\n]*\n)+",seg)
        # Some zone code lines wrap; only explicit MNZ codes and expansions before '-' are used.
        header=seg.split(".DAY ONE")[0]
        if not re.search(r"\bMNZ\d{3}",header):continue
        # NWS UGC tokens: the terminal six-digit DDHHMM purge time is not a zone.
        prefix=None
        for line in header.splitlines():
            line=line.strip()
            if not re.match(r"^(?:[A-Z]{2}[ZC]\d{3}|\d{3}(?:>|-)|\d{6}-)",line):continue
            for token in line.split("-"):
                match=re.fullmatch(r"(?:(?P<prefix>[A-Z]{2}[ZC]))?(?P<lo>\d{3})(?:>(?P<hi>\d{3}))?",token)
                if re.fullmatch(r"\d{6}",token):prefix=None;break
                if not match:continue
                if match["prefix"]:prefix=match["prefix"]
                lo=int(match["lo"]);hi=int(match["hi"] or match["lo"])
                if prefix=="MNZ" and lo<=hi:codes.update(f"MNZ{i:03}" for i in range(lo,hi+1))
        if ".DAY ONE" in seg:
            part=seg[seg.index(".DAY ONE"):].split(".SPOTTER INFORMATION")[0].split(".EMERGENCY MANAGEMENT")[0].strip()
            if part:
                segments.append(part);full.append(seg.strip())
                area=re.search(r"This hazardous weather outlook is for[^.]+\.",header,re.I)
                if area:areas.append(" ".join(area.group().split()))
    if not segments:raise ValueError("No verified Minnesota forecast zone section")
    ident=doc.get("id")
    if not ident:raise ValueError("Missing product ID")
    return {"id":"hwo:"+ident,"source":"NWS_HWO","kind":"outlook","category":"天气","title":"危险天气展望（预报，非警报）","original":"Hazardous Weather Outlook · "+office,"area":"NWS "+office+" 预报辖区中的明州天气区（部分与邻州共用）","sent":doc["issuanceTime"],"expires":None,"ugcs":sorted(codes),"same":[],"url":"https://api.weather.gov/products/"+ident,"description":"\n\n".join(segments),"body_en":segments,"hwo_area_text":" ".join(areas),"hwo_full_en":full,"weather_state":"outlook","detail_status":"ok"}
def history_key(row):
    # CAP updates with same VTEC event identifier and identical UGC only. Partial changes remain separate.
    vtec=[]
    for v in row.get("vtec",[]):
        parts=v.strip("/").split(".")
        if len(parts)>=6:vtec.append(".".join(parts[2:6])+":"+parts[-1].split("-")[0][:6])
    return (row.get("event",row.get("original")),tuple(sorted(vtec)),tuple(sorted(row.get("ugcs",[])))) if vtec and row.get("ugcs") else ("id",row["id"])
def dedup_weather(rows):
    picked={}
    for r in rows:
        k=history_key(r)
        if k not in picked or parse_dt(r.get("sent"))>parse_dt(picked[k].get("sent")):picked[k]=r
    return list(picked.values())
def enrich_weather(row,enricher,log):
    if row.get("kind")=="outlook":
        enrich_hwo(row,loadjson(GEO,{}));decorate(row);return
    try:enricher.apply(row,row["original"],row.get("body_en") or ([row["description"]] if row.get("description") else []),row.get("instruction"))
    except Exception as e:
        row["translation_status"]="failed";diag(log,"weather_translation",row["url"],"failure",e)
    decorate(row)
def collect():
    prev=loadjson(FILE,{"sources":{},"items":[]})
    history=loadjson(STATE,{r["id"]:r for r in prev["items"] if r.get("kind")!="outlook"})
    queue=loadjson(QUEUE,{})
    log=loadjson(LOG,[])[-300:];enricher=Enricher();geo=loadjson(GEO,{})
    force=os.getenv("MN_FORCE_DETAILS")=="1"; clock=datetime.now(timezone.utc)
    sources=dict(prev.get("sources",{}))
    def source_status(k,url,rows,status="ok"):
        last=now() if status=="ok" else sources.get(k,{}).get("last_success")
        sources[k]={"status":status,"last_success":last,"last_attempt":now(),"count":len(rows),"url":url}
    # Real-time current warnings: empty response is success; never confuse a source outage with no warning.
    active=[]
    try:
        active,_=request(NWS,"nws_active",log,weather)
        source_status("NWS",NWS,active)
        current={r["id"] for r in active}
        for r in history.values():
            if r.get("weather_state")=="active" and r["id"] not in current:r["weather_state"]="historical"
        for r in active:
            existing=history.get(r["id"],{})
            r={**existing,**r};enrich_weather(r,enricher,log);history[r["id"]]=r
    except Exception:
        active=[r for r in history.values() if r.get("weather_state")=="active"];source_status("NWS",NWS,active,"failed")
    # Official seven-day archive, not unlimited historical backfill. Preserve every version on disk.
    if force or (clock-parse_dt(sources.get("NWS_HISTORY",{}).get("last_success"))).total_seconds()>3*3600:
        try:
            rows,_=request(NWS_HISTORY,"nws_history",log,lambda x:weather(x,True));source_status("NWS_HISTORY",NWS_HISTORY,rows)
            for r in rows:
                old=history.get(r["id"],{})
                if old.get("weather_state")=="active":continue
                history[r["id"]]={**old,**r,"body_en":[r["description"]] if r.get("description") else []}
                decorate(history[r["id"]],geo)
        except Exception:source_status("NWS_HISTORY",NWS_HISTORY,[],"failed")
    # Outlooks are separate forecast products and are never active warnings.
    outlooks=[r for r in prev.get("items",[]) if r.get("kind")=="outlook"]
    if force or (clock-parse_dt(sources.get("NWS_HWO",{}).get("last_attempt",sources.get("NWS_HWO",{}).get("last_success")))).total_seconds()>3*3600:
        latest=[]; office_states={}
        for office in OFFICES:
            u=f"https://api.weather.gov/products/types/HWO/locations/{office}"
            try:
                doc,_=request(u,"hwo_index",log,json.loads)
                entries=doc.get("@graph",[])
                if not entries:office_states[office]="no_product";continue
                entry=max(entries,key=lambda x:parse_dt(x.get("issuanceTime")))
                product=entry["@id"]
                if not product.startswith("https://api.weather.gov/products/"):raise ValueError("Unexpected product link")
                doc,_=request(product,"hwo_body",log,json.loads)
                r=outlook(doc,office);enrich_weather(r,enricher,log);latest.append(r);office_states[office]="ok"
            except Exception as e:
                office_states[office]="failed"
                latest.extend(r for r in outlooks if r["original"].endswith(" · "+office))
        outlooks=latest
        source_status("NWS_HWO","https://www.weather.gov/",outlooks,"ok" if all(x!="failed" for x in office_states.values()) else "partial")
        sources["NWS_HWO"]["offices"]=office_states
    # Upgrade retained outlooks too, without refetch or invalidating the article cache.
    for r in outlooks:
        enrich_hwo(r,geo);decorate(r,geo)
    # Refresh list, then process bounded queued detail work independently of list refresh.
    if force or prev.get("schema")!=4 or (clock-parse_dt(sources.get("MDH",{}).get("last_success"))).total_seconds()>12*3600:
        try:
            rows,_=request(MDH,"mdh_index",log,lambda x:news(x,"MDH",MDH),"https://"+MDH_BACKUP+"/news/pressrel/index.html")
            source_status("MDH",MDH,rows)
            for r in rows:
                old=history.get(r["id"],{})
                history[r["id"]]={**old,**r};decorate(history[r["id"]],geo)
                if relevance(history[r["id"]])[0]=="exclude":queue.pop(r["id"],None);continue
                if not old or force or not old.get("body_en") or (clock-parse_dt(old.get("detail_checked"))).total_seconds()>7*86400:
                    queue.setdefault(r["id"],{"attempts":0,"stage":"detail","next_attempt":now()})
        except Exception:source_status("MDH",MDH,[],"failed")
    due=[history[k] for k,v in queue.items() if k in history and parse_dt(v.get("next_attempt"))<=datetime.now(timezone.utc) and relevance(history[k])[0]!="exclude"]
    due.sort(key=lambda r:(relevance(r)[0]!="keep",-parse_news_date(r.get("published")).timestamp()))
    for row in due[:6]:
        update_article(row,enricher,queue,log)
        savejson(STATE,history);savejson(QUEUE,queue);savejson(LOG,log[-500:])
    # Historical weather translations: process a bounded batch; title + original always available.
    historic=dedup_weather([r for r in history.values() if r.get("kind")=="weather" and r.get("weather_state")!="active"])
    untranslated=[r for r in historic if r.get("translation_status") not in ("machine","failed")]
    untranslated.sort(key=lambda r:("Blizzard" not in r["original"],-parse_dt(r["sent"]).timestamp()))
    for r in untranslated[:8]:enrich_weather(r,enricher,log)
    for r in history.values():decorate(r,geo)
    mdh=[r for r in history.values() if r.get("kind")=="news"]
    sources.setdefault("MDH",{"url":MDH,"status":"failed","last_success":None,"count":0})
    sources["MDH"].update(detail_ok=sum(bool(r.get("body_en")) for r in mdh if r["relevance"]=="keep"),translated=sum(r.get("translation_status")=="machine" for r in mdh if r["relevance"]=="keep"),filtered=sum(r["relevance"]!="keep" for r in mdh),queued=len(queue))
    # AirNow is a separate public data channel, not the restricted MPCA news site.
    aq=prev.get("air_quality",{})
    # One national public data file per scheduled hour; preserve last successful data.
    if force or (clock-parse_dt(sources.get("AIRNOW",{}).get("last_attempt"))).total_seconds()>=50*60:
        try:
            aq=air_quality.fetch()
            source_status("AIRNOW",air_quality.MPCA_URL,aq["areas"])
            sources["AIRNOW"]["valid_rows"]=aq["valid_rows"]
            sources["AIRNOW"]["rejected_rows"]=aq["rejected_rows"]
            diag(log,"airnow_public_file",air_quality.URL,"success")
        except Exception as e:
            source_status("AIRNOW",air_quality.MPCA_URL,aq.get("areas",[]),"failed")
            diag(log,"airnow_public_file",air_quality.URL,"failure",e)
    sources["MPCA"]={"status":"manual","last_success":None,"count":0,"url":MPCA}
    public=[r for r in mdh if r["relevance"]=="keep"]+dedup_weather([r for r in history.values() if r.get("kind")=="weather" and r.get("weather_state")=="active"])+historic+outlooks
    result={"schema":4,"version":"5.0","updated":now(),"sources":sources,"items":public,"air_quality":aq}
    enricher.save();savejson(STATE,history);savejson(QUEUE,queue);savejson(LOG,log[-500:]);savejson(FILE,result)
if __name__=="__main__":collect()
