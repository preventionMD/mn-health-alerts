"""Conservative topic and geographic classification; not an emergency authority."""
import re,json
from pathlib import Path
GEO=Path(__file__).resolve().parents[1]/"site"/"geography.json"
def norm(s):return re.sub(r"\s+"," ",str(s).lower().replace("’","'")).strip()
DIRECT=r"\b(outbreak|exposur\w*|recall|health alert|health advisory|warning|warns?|linked to|contaminat\w*|boil water|do not drink|chemical spill|air quality|wildfire smoke|measles cases|rabies|water standards|healthcare service\w* (?:closure|disruption)|hospital clos\w*|closure of|vaccine recommendations|drug overdose|overdose death\w*)\b"
CEREMONY=r"\b(honou?rs?|honorees?|awards?|champion|celebrat\w*|commemorat\w*|anniversar\w*|recognizes?|appoint\w*|nominations?|retire\w*|named (?:as|new)|rural health day|challenge)\b"
RISK=r"\b(outbreak|exposur\w*|recall|contaminat\w*|boil water|measles|rabies|salmonella|listeria|e\. coli|tuberculosis|hantavirus|hepatitis|influenza|pfas|air quality|drinking water|overdose|suicide|infant abuse|vaccin\w*|medical care|hospital|health care|healthcare)\b"
ACTION=r"\b(should|urges?|advises?|recommends?|encourages?|do not|watch for symptoms|contact (?:their|your|a)|call (?:their|your|a)|closure|closed|interruption|immediate)\b"
def relevance(row):
 if row.get("kind") in {"weather","outlook"}:return "keep","官方天气预警或风险展望"
 t=norm(row.get("original",""));body=norm(" ".join(row.get("body_en",[])))
 if re.search(DIRECT,t):return "keep","标题涉及具体健康风险／服务变动"
 if re.search(CEREMONY,t):return "exclude","表彰、纪念、人事或宣传活动"
 if re.search(RISK,t) and (re.search(ACTION,body) or re.search(r"cases|exposure|risk|statement|investigation|water quality|transmission|elimination|prevent",t)):return "keep","涉及居民健康风险／防护"
 if body and re.search(r"\b(outbreak|recall|confirmed exposure|do not (?:drink|use|eat)|boil water|evacuat\w*)\b",body) and re.search(ACTION,body):return "keep","正文包含具体风险和行动线索"
 return "review","未确认与居民健康风险直接相关，暂不公开"
def geographic(row,geo=None):
 if geo is None:geo=json.loads(GEO.read_text())
 kind=row.get("kind")
 if kind=="weather":
  same=row.get("same",[]); ugc=row.get("ugcs",[])
  counts=set()
  for code in same:
   if re.fullmatch(r"\d27\d{3}",str(code)):counts.add(str(code)[1:])
  for code in ugc:
   if re.fullmatch(r"MNC\d{3}",code):counts.add("27"+code[-3:])
  # Forecast zone labels may be partial counties; match known official county names as a conservative inclusion.
  for code in ugc:
   name=geo["zones"].get(code,"").lower()
   for f,c in geo["counties"].items():
    c=c.lower().removesuffix(" county")
    if name and (name==c or re.search(r"(?<![\w])"+re.escape(c)+r"(?![\w])",name)):
     counts.add(f)
  return {"scope":"county" if counts else "unknown","counties":sorted(counts),"cities":[],"partial":True}
 if kind=="outlook":
  # Exact geography of forecast zone codes, not the entire advisory office.
  return geographic({"kind":"weather","ugcs":row.get("ugcs",[]),"same":[]},geo)
 title=norm(row.get("original","")); body=norm(" ".join(row.get("body_en",[])))
 statewide=bool(re.search(r"\b(?:statewide|all of minnesota|across minnesota|throughout minnesota|across the state|throughout the state|all minnesotans)\b",title+" "+body))
 # Explicit statewide public guidance, separate from the geographic site of exposure.
 guidance=bool(re.search(r"\bminnesotans (?:are|should|can|need to)\b",body))
 counties=[];cities=[]
 for f,name in geo["counties"].items():
  if re.search(r"\b"+re.escape(name.lower())+r"\b",title+" "+body):counties.append(f)
 # Avoid ambiguous place names such as 'Hope' in arbitrary prose; prioritize direct location phrases.
 for city,fs in geo["cities"].items():
  if len(city)<4:continue
  pat=r"\b(?:in|at|near|of|from|around) "+re.escape(city)+r"\b"
  if re.search(pat,title+" "+body):cities.append(city);counties.extend(fs)
 if "mall of america" in title+" "+body:cities.append("bloomington");counties.extend(geo["cities"].get("bloomington",[]))
 return {"scope":"statewide" if statewide or guidance else "county" if counties else "unknown","counties":sorted(set(counties)),"cities":sorted(set(cities)),"statewide_guidance":guidance,"partial":False}
def decorate(row,geo=None):
 row["relevance"],row["relevance_reason"]=relevance(row)
 row["geography"]=geographic(row,geo)
 return row
