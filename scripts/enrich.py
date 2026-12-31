"""Extract full official articles; select source excerpts, not generated facts."""
import re,json,hashlib,os
from pathlib import Path
from bs4 import BeautifulSoup
from translate import OfflineTranslator,MODEL_ID

VERSION="detail-v3.0.1"
CACHE=Path(__file__).resolve().parents[1]/"cache"/"translations.json"
OVERRIDES=Path(__file__).resolve().parents[1]/"cache"/"reviewed.json"
def norm(s): return " ".join(s.replace("\u00a0"," ").split())
def extract_mdh(raw, expected):
    soup=BeautifulSoup(raw,"html.parser")
    # New Drupal layout: article's field item contains headline and article.
    for heading in soup.select("article h1, main h1, #content h1"):
        title=norm(heading.get_text(" ",strip=True))
        if norm(expected).casefold()!=title.casefold(): continue
        container=heading.find_parent(class_="field__item") or heading.find_parent("article") or heading.find_parent("main")
        if not container: continue
        body=[]; after=False
        for node in container.find_all(["h1","h2","h3","p","li"]):
            if node is heading: after=True;continue
            if not after or node.find_parent(["nav","form","footer","aside"]):continue
            if node.name=="li" and node.find_parent("li"):continue
            t=norm(node.get_text(" ",strip=True))
            if re.match(r"^(?:[-–— ]*MDH[-–— ]*$|media (?:inquiries|contact)|contact information|sign up for news)",t,re.I):break
            if t:body.append(t)
        if body and sum(map(len,body))>=100:return title,body
    # Refuse generic page extraction if the article layout changed or verification appeared.
    raise ValueError("Article headline/body not verified; source layout or access changed")

def sentences(p):
    p=re.sub(r"\s+"," ",p).strip()
    # Keep paragraphs in original order; sentence extraction without adding claims.
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"])",p) if x.strip()]
PATTERNS={
 "area":r"\b(?:county|counties|city of|cities of|Minnesota|Minneapolis|St\. Paul|Rochester|Duluth|Appleton|Mall of America|Mankato|St\. Cloud|Bloomington)\b",
 "population":r"\b(?:people|residents|patients|children|infants|adults|workers|students|visitors|pregnant|individuals|families|those who|anyone who|customers|consumers)\b",
 "action":r"\b(?:recommends?|urges?|advises?|encourages?|asks? (?:people|residents|parents|anyone)|should|must|do not|contact (?:your|a) (?:health|doctor|provider)|seek (?:medical|health)|if you|call (?:your|911))\b",
 "uncertainty":r"\b(?:may|might|could|possible|potential|suspected|uncertain|investigat\w*|not (?:yet|been able|confirmed)|unknown|concerns?|unable|not known)\b"
}
class Enricher:
    def __init__(self):
        try:self.cache=json.loads(CACHE.read_text())
        except (FileNotFoundError,ValueError):self.cache={}
        try:self.review=json.loads(OVERRIDES.read_text())
        except (FileNotFoundError,ValueError):self.review={}
        self.model=None; self.model_error=None
    def save(self):
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(dict(list(self.cache.items())[-200:]),ensure_ascii=False,indent=1)+"\n")
    def title_only(self,row):
        title=row["original"]
        digest=hashlib.sha256(json.dumps([VERSION,MODEL_ID,"title-only",title],ensure_ascii=False).encode()).hexdigest()
        if digest not in self.cache:
            if self.model_error:raise RuntimeError(self.model_error)
            if self.model is None:
                try:self.model=OfflineTranslator()
                except Exception as error:self.model_error=str(error);raise
            self.cache[digest]={"title_zh":self.model.many([title])[0],"translation_status":"title_only","model":MODEL_ID}
            self.save()
        row.update(self.cache[digest])
    def apply(self,row,title,paragraphs,official_action=None):
        row["body_en"]=paragraphs
        row["detail_status"]="ok";row["body_title_en"]=title
        digest=hashlib.sha256(json.dumps([VERSION,MODEL_ID,title,paragraphs,official_action],ensure_ascii=False).encode()).hexdigest()
        row["content_hash"]=digest
        if digest not in self.cache:
            # Translate paragraph sentences separately to preserve source alignment.
            groups=[sentences(p) for p in paragraphs]
            all_s=[s for g in groups for s in g]
            action_src=[official_action] if official_action else []
            source=[title]+all_s+action_src
            if self.model_error:raise RuntimeError(self.model_error)
            if self.model is None:
                try:self.model=OfflineTranslator()
                except Exception as error:self.model_error=str(error);raise
            zh=self.model.many(source)
            pairs=[{"en":s,"zh":z} for s,z in zip(all_s,zh[1:])]
            pos=0; body_zh=[]
            for g in groups:
                body_zh.append(" ".join(x["zh"] for x in pairs[pos:pos+len(g)]));pos+=len(g)
            evidence={}
            for key,pattern in PATTERNS.items():
                # Each is an excerpt mentioning a topic, not verified scope/action.
                evidence[key]=[x for x in pairs if re.search(pattern,x["en"],re.I)][:1]
            if official_action:evidence["action"]=[{"en":official_action,"zh":zh[-1]}]
            self.cache[digest]={"title_zh":zh[0],"body_zh":body_zh,"summary":pairs[:2],"evidence":evidence,"translation_status":"machine","model":MODEL_ID}
            self.save()
        row.update(self.cache[digest])
        reviewed=self.review.get(digest)
        if reviewed:row["reviewed"]=reviewed
        return row
