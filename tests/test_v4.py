import unittest,sys,json,tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import collect,policy
class V4Tests(unittest.TestCase):
 def test_filter(self):
  self.assertEqual(policy.relevance({"original":"MDH honors healthcare workers for service on Rural Health Day","kind":"news"})[0],"exclude")
  self.assertEqual(policy.relevance({"original":"Health officials warn of potential public measles exposure","kind":"news"})[0],"keep")
 def test_geo(self):
  g=json.loads(policy.GEO.read_text());self.assertIn("27109",g["cities"]["rochester"])
  self.assertEqual(policy.geographic({"kind":"news","original":"Health alert for all Minnesotans","body_en":[]},g)["scope"],"statewide")
  self.assertEqual(policy.geographic({"kind":"weather","same":["027109"]},g)["counties"],["27109"])
 def test_retry(self):
  log=[]
  with patch.object(collect,"read",side_effect=[TimeoutError("test timeout"),"actual response"]),patch.object(collect.time,"sleep"):
   val,u=collect.request("https://www.health.state.mn.us/a","test",log)
   self.assertEqual(val,"actual response");self.assertEqual(log[-1]["result"],"success_retry")
  with patch.object(collect,"read",side_effect=HTTPError("u",403,"Forbidden",None,None)) as r,patch.object(collect.time,"sleep"):
   with self.assertRaises(HTTPError):collect.request("https://www.health.state.mn.us/a","test",[],backup="https://www.web.health.state.mn.us/a")
   self.assertEqual(r.call_count,1)
 def test_cache_protect(self):
  row={"id":"https://www.health.state.mn.us/a","url":"https://www.health.state.mn.us/a","original":"Health officials warn of exposure","kind":"news","body_en":["Existing body"],"body_zh":["已有正文"],"title_zh":"暴露公告","translation_status":"machine","detail_status":"ok"}
  q={}
  with patch.object(collect,"request",side_effect=TimeoutError("test")):
   collect.update_article(row,None,q,[])
  self.assertEqual(row["body_en"],["Existing body"]);self.assertEqual(row["body_zh"],["已有正文"]);self.assertEqual(row["detail_status"],"cached");self.assertIn(row["id"],q)
 def test_archive_cancel(self):
  f={"features":[{"id":"https://api.weather.gov/alerts/test","properties":{"status":"Actual","messageType":"Cancel","event":"Blizzard Warning","geocode":{"UGC":["MNC109"]}}}]}
  self.assertEqual(collect.weather(json.dumps(f)),[]);self.assertEqual(collect.weather(json.dumps(f),True)[0]["weather_state"],"cancelled")
 def test_dedup(self):
  rows=[{"id":"a","original":"Blizzard Warning","vtec":["/O.NEW.KDLH.BZ.W.0001.261224T0000Z-261224T2300Z/"],"ugcs":["MNZ011"],"sent":"2026-12-24T01:00:00Z"},{"id":"b","original":"Blizzard Warning","vtec":["/O.CON.KDLH.BZ.W.0001.261224T0000Z-261224T2300Z/"],"ugcs":["MNZ011"],"sent":"2026-12-24T02:00:00Z"}]
  self.assertEqual(collect.dedup_weather(rows)[0]["id"],"b");self.assertEqual(len(collect.dedup_weather(rows)),1)
if __name__=="__main__":unittest.main()
