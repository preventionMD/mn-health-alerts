"""Source-bound HWO summaries. Unknown sentences stay English, never silently guessed."""
import re
from urllib.parse import urlencode
VERSION="hwo-safe-1"
OFFICES={"ARX","MPX","DLH","FGF","FSD","ABR"}
def norm(s): return " ".join(s.split())
def human_url(office):
    if office not in OFFICES:return "https://www.weather.gov/"
    return "https://forecast.weather.gov/product.php?"+urlencode(dict(site=office,issuedby=office,product="HWO",format="CI",version=1,glossary=1))
# Exact, source-matched reviewed sentences and headings. No inferred official advice.
TRANSLATIONS={
 "areas of fog are expected tonight.":"预计今晚部分地区将出现雾。",
 "there is a chance for dense fog and freezing fog at times, with impacts to visibilities and the potential for slick travel.":"可能间歇出现浓雾和冻雾，影响能见度，并可能造成道路湿滑。",
 "a more active pattern brings increased rain chances early next week across the central and northern plains.":"下周初天气形势将更加活跃，美国中部和北部大平原降雨概率增加。",
 "there is a 20 percent chance for minor winter impacts due to a wintry mix.":"出现冬季混合降水并造成轻微影响的概率为20%。",
 "spotter activation is not anticipated today.":"预计今天不需要启动天气观测员报告机制。",
 "no hazardous weather is expected at this time.":"预计目前不会出现危险天气。",
 "this hazardous weather outlook is for portions of eastern north dakota, west central and northwest minnesota.":"本危险天气展望涵盖北达科他州东部及明尼苏达州西部中部、西北部部分地区。",
}
DAYS={"Monday":"周一","Tuesday":"周二","Wednesday":"周三","Thursday":"周四","Friday":"周五","Saturday":"周六","Sunday":"周日","Tonight":"今晚","Today":"今天"}
def heading(s):
    m=re.fullmatch(r"\.(DAY ONE|DAYS TWO THROUGH SEVEN)\.{3}\s*(.*)",s,re.I)
    if not m:return None
    label="第一天" if m[1].upper()=="DAY ONE" else "第2至7天"
    tail=m[2].strip()
    for en,zh in DAYS.items():tail=re.sub(r"\b"+en+r"\b",zh,tail,flags=re.I)
    tail=re.sub(r"\bthrough\b","至",tail,flags=re.I)
    return label+("（"+tail+"）" if tail else "")
def split_body(s):
    # Split headings before sentence splitting, not at NWS ellipses.
    chunks=re.split(r"(?mi)^\s*(?=\.(?:DAY ONE|DAYS TWO THROUGH SEVEN)\.{3})",s)
    for chunk in chunks:
        for block in re.split(r"\n\s*\n",chunk.strip()):
            lines=block.splitlines()
            if not lines:continue
            h=heading(lines[0].strip())
            if h:
                yield {"en":lines[0].strip(),"zh":h,"heading":True}
                lines=lines[1:]
            if lines:
                for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])",norm(" ".join(lines))):
                    if sent:yield {"en":sent,"zh":TRANSLATIONS.get(sent.lower())}
def enrich_hwo(row,geo):
    # Always regenerate legacy machine output, including cached outlooks.
    for k in ("title_zh","body_zh","summary","evidence","reviewed","content_hash","model"):
        row.pop(k,None)
    raw=row.get("body_en") or ([row["description"]] if row.get("description") else [])
    pairs=[p for text in raw for p in split_body(text)]
    content=[p for p in pairs if not p.get("heading")]
    translated=[p for p in content if p.get("zh")]
    zones=[geo.get("zones",{}).get(z,z) for z in row.get("ugcs",[])]
    row["hwo_safe_version"]=VERSION
    row["human_url"]=human_url(row.get("original","").split(" · ")[-1])
    row["hwo_area_text"]=row.get("hwo_area_text") or ""
    row["hwo_area_zh"]=TRANSLATIONS.get(norm(row["hwo_area_text"]).lower()) or ""
    row["hwo_zones"]=zones
    row["hwo_lines"]=pairs
    row["hwo_summary"]=translated[:4]
    row["hwo_untranslated"]=sum(not p.get("zh") for p in content)
    row["translation_status"]="weather_reviewed" if content and not row["hwo_untranslated"] else "weather_partial"
    # Do not claim an explicit demographic or official actions absent a verified one.
    row["hwo_uncertainty"]=[p for p in content if re.search(r"\b(chance|possible|potential|may|could|probability|likely)\b",p["en"],re.I)]
    return row
