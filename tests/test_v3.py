"""Run: python -m unittest discover -s tests -v (no network/model download)."""
import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import collect,enrich
class FakeModel:
    """Only a deterministic test double; never used for production."""
    calls=0
    def many(self,items):
        FakeModel.calls+=1
        return ["测试译文 "+str(i) for i,_ in enumerate(items)]
class Tests(unittest.TestCase):
    def test_body_and_end(self):
        raw='<main><article><div class="field__item"><p>News release</p><h1>Test article headline</h1><p>'+('First sentence is long enough for this synthetic extraction test. ' * 3)+'</p><p>MDH is still investigating.</p><p>-MDH-</p><p>Contact data</p></div></article></main>'
        title,body=enrich.extract_mdh(raw,"Test article headline")
        self.assertEqual(len(body),2);self.assertTrue(body[-1].startswith("MDH is"))
        with self.assertRaises(ValueError):enrich.extract_mdh(raw,"Different article")
    def test_weather_no_cancel(self):
        raw=json.dumps({"features":[{"id":"https://api.weather.gov/alerts/test","properties":{"status":"Actual","messageType":"Cancel","event":"Tornado Warning"}},{"id":"https://api.weather.gov/alerts/test2","properties":{"status":"Actual","messageType":"Alert","event":"Blizzard Warning","description":"Test description","instruction":"Test instruction"}}]})
        rows=collect.weather(raw);self.assertEqual(len(rows),1);self.assertEqual(rows[0]["instruction"],"Test instruction")
    def test_cache_and_evidence(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(enrich,"CACHE",Path(temp)/"cache.json"),patch.object(enrich,"OVERRIDES",Path(temp)/"review.json"),patch.object(enrich,"OfflineTranslator",FakeModel):
            FakeModel.calls=0;e=enrich.Enricher()
            title="Test article";body=["Residents in Example County may be affected. Officials urge residents to contact their provider."]
            row=e.apply({},title,body)
            self.assertEqual(len(row["evidence"]["area"]),1);self.assertEqual(len(row["evidence"]["uncertainty"]),1)
            self.assertEqual(FakeModel.calls,1);e2=enrich.Enricher();e2.apply({},title,body);self.assertEqual(FakeModel.calls,1)
            e2.apply({},title,body+["Updated details."]);self.assertEqual(FakeModel.calls,2)
if __name__=="__main__":unittest.main()
