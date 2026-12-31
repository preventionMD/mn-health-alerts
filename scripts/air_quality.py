"""EPA AirNow public reportingarea.dat; AQI reporting only, not regulatory data."""
from datetime import datetime, timezone, timedelta
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
import re
URL="https://files.airnowtech.org/airnow/today/reportingarea.dat"
MPCA_URL="https://www.pca.state.mn.us/air-water-land-climate/current-air-quality-conditions"
CATS={"Good":"良好","Moderate":"中等","Unhealthy for Sensitive Groups":"对敏感人群不健康","Unhealthy":"不健康","Very Unhealthy":"非常不健康","Hazardous":"危险"}
OFFSETS={"CST":-6,"CDT":-5,"EST":-5,"EDT":-4,"MST":-7,"MDT":-6,"PST":-8,"PDT":-7,"UTC":0,"GMT":0}
def parse(raw,now=None):
    now=now or datetime.now(timezone.utc)
    # Newline boundaries are official records; malformed records fail closed.
    if len(raw)<100 or "<html" in raw[:1000].lower():raise ValueError("Not AirNow data")
    groups={}; count=0; rejected=0
    for line in raw.splitlines():
        fields=line.split("|")
        if len(fields)<9 or fields[8]!="MN":continue
        if len(fields)!=17:rejected+=1; continue
        issue,valid,clock,tz,seq,kind,primary,area,state,lat,lon,poll,value,cat,action,discussion,source=fields
        if kind not in ("O","F"):continue
        try:
            issue_date=datetime.strptime(issue,"%m/%d/%y").date()
            valid_date=datetime.strptime(valid,"%m/%d/%y").date()
            if not area or not source or cat not in CATS or action not in ("Yes","No","") or primary not in ("Y","N"):raise ValueError()
            if not poll or not re.fullmatch(r"[A-Za-z0-9. _-]{1,15}",poll):raise ValueError()
            number=int(value) if value else None
            if number is not None and not 0<=number<=500:raise ValueError()
            if number is not None:
                expected=list(CATS)[sum(number>x for x in (50,100,150,200,300))]
                if expected!=cat:raise ValueError()
            if kind=="O":
                if tz not in OFFSETS or number is None:raise ValueError()
                dt=datetime.strptime(valid+" "+clock,"%m/%d/%y %H:%M").replace(tzinfo=timezone(timedelta(hours=OFFSETS[tz]))).astimezone(timezone.utc)
                if dt>now+timedelta(minutes=15) or dt<now-timedelta(hours=24):continue
                timestamp=dt.isoformat()
            else:
                # Local calendar dates, never fabricated forecast hours.
                local=(now+timedelta(hours=OFFSETS.get(tz,-6))).date()
                if not(local<=valid_date<=local+timedelta(days=7)) or not(local-timedelta(days=3)<=issue_date<=local):continue
                timestamp=None
        except (ValueError,TypeError):rejected+=1;continue
        count+=1
        rec=dict(area=area,source=source,kind=kind,issue_date=issue_date.isoformat(),valid_date=valid_date.isoformat(),observed_at=timestamp,local_time=clock,timezone=tz,pollutant=poll,aqi=number,category=cat,category_zh=CATS[cat],primary=primary=="Y",action_day=action,discussion=discussion)
        # One latest record per area/source/pollutant/date for forecast, one latest observation.
        key=(area,source,kind,poll,valid_date.isoformat() if kind=="F" else "")
        old=groups.get(key)
        if old is None or (timestamp or rec["issue_date"])>(old["observed_at"] or old["issue_date"]):groups[key]=rec
    if not groups:raise ValueError("No valid current Minnesota AQI records; cannot infer clean air")
    areas={}
    for rec in groups.values():
        a=areas.setdefault(rec["area"],{"name":rec["area"],"observations":[],"forecasts":[]})
        a["observations" if rec["kind"]=="O" else "forecasts"].append(rec)
    for a in areas.values():
        a["observations"].sort(key=lambda x:(not x["primary"],x["pollutant"]))
        a["forecasts"].sort(key=lambda x:(x["valid_date"],not x["primary"],x["pollutant"]))
    return {"retrieved_at":now.isoformat(),"areas":sorted(areas.values(),key=lambda x:x["name"]),"valid_rows":count,"rejected_rows":rejected,"source_url":URL,"public_url":MPCA_URL}
def fetch():
    req=Request(URL,headers={"User-Agent":"MN Community Health Alerts (public AQI reporting)","Accept":"text/plain,*/*","Accept-Encoding":"identity"})
    with urlopen(req,timeout=35) as response:
        actual=urlsplit(response.geturl())
        if actual.scheme!="https" or actual.hostname!="files.airnowtech.org":raise ValueError("Unexpected AirNow host")
        raw=response.read(10_000_001)
        if len(raw)>10_000_000:raise ValueError("Oversized AirNow data")
        return parse(raw.decode("utf-8-sig",errors="strict"))
