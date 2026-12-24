import copy
import unittest
import tempfile
from pathlib import Path
from datetime import date
from unittest.mock import patch, Mock
import pipeline as p

SOURCE = "Student Design Challenge. Apply now. International design competition. Students worldwide. Remote participation. No entry fee. Deadline: 3 February 2027. Submit a product concept."
DRAFT = {"relevant":True,"title":"Student Design Challenge","category":"competition","summary":"Конкурс дизайна с созданием концепции продукта.","eligibility":"Студенты со всего мира","format":"Удаленно","cost":"Бесплатно","deadline":"2027-02-03","deadline_note":"3 февраля 2027","availability":"open","benefit":"Можно потренировать работу над концепцией.","evidence":{"title":"Student Design Challenge","summary":"Submit a product concept","eligibility":"Students worldwide","format":"Remote participation","cost":"No entry fee","deadline":"3 February 2027","availability":"Apply now"}}
DAY = date(2026,12,24)

class PipelineTests(unittest.TestCase):
    def draft(self):
        return copy.deepcopy(DRAFT)
    def test_correct_draft(self):
        self.assertEqual(p.validate(self.draft(),SOURCE,DAY)["deadline"],"2027-02-03")
    def test_expired(self):
        d=self.draft(); d["deadline"]="2026-02-03"
        with self.assertRaisesRegex(p.Reject,"Дедлайн прошел"):
            p.validate(d,SOURCE,DAY)
    def test_unverified_price(self):
        d=self.draft(); d["evidence"]["cost"]="Free for everyone"
        with self.assertRaisesRegex(p.Reject,"cost"):
            p.validate(d,SOURCE,DAY)
    def test_unknown_price_allowed(self):
        d=self.draft(); d["cost"]=p.UNKNOWN; d["evidence"]["cost"]=""
        p.validate(d,SOURCE,DAY)
    def test_no_evidence(self):
        d=self.draft(); del d["evidence"]
        with self.assertRaises(p.Reject):
            p.validate(d,SOURCE,DAY)
    def test_closed(self):
        with self.assertRaises(p.Reject):
            p.validate({"relevant":False,"reason":"Прием закрыт"},SOURCE,DAY)
    def test_upcoming_without_deadline(self):
        d=self.draft(); d["deadline"]=None; d["availability"]="upcoming"
        with self.assertRaises(p.Reject):
            p.validate(d,SOURCE,DAY)
    def test_url_normalization(self):
        self.assertEqual(p.uid("https://example.com/a?utm_source=x"),p.uid("https://example.com/a"))
        self.assertNotEqual(p.uid("https://example.com/a?id=1"),p.uid("https://example.com/a?id=2"))
    def test_title_duplicates(self):
        self.assertTrue(p.similar_title("Student Design Challenge","student design challenge!"))
        self.assertFalse(p.similar_title("Summer internship","Illustration award"))
    def test_publication_requires_approval(self):
        items=[{"id":"abc","status":"ready"},{"id":"def","status":"published"}]
        with self.assertRaises(p.PipelineError):
            p.select_items(items,"")
        with self.assertRaises(p.PipelineError):
            p.select_items(items,"def")
        self.assertEqual(p.select_items(items,"abc"),items[:1])
    def test_html_safe(self):
        d=self.draft(); d["title"]="Test <ABC> & design"
        item={"draft":d,"checked_at":"2026-12-24","url":"https://example.com"}
        result=p.format_post(item)
        self.assertIn("Test &lt;ABC&gt; &amp; design",result)
        self.assertIn("2027-02-03",result)
    def test_extract_html(self):
        content='<html><title>Test</title><nav>ignore navigation</nav><main>'+SOURCE*4+'</main></html>'
        text=p.extract_text(content.encode(),"text/html")
        self.assertIn("Student Design Challenge",text)
        self.assertNotIn("ignore navigation",text)
    @patch.dict("os.environ",{"TELEGRAM_BOT_TOKEN":"dummy-token","TELEGRAM_CHAT_ID":"@CreativeOp"})
    @patch("pipeline.httpx.post")
    def test_telegram_format(self,post):
        response=Mock(status_code=200)
        response.json.return_value={"ok":True,"result":{"message_id":12}}
        post.return_value=response
        self.assertEqual(p.Telegram().send("test")["message_id"],12)
        self.assertEqual(post.call_args.kwargs["json"]["chat_id"],"@CreativeOp")
        self.assertEqual(post.call_args.kwargs["json"]["parse_mode"],"HTML")

    def test_end_to_end_mock(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(p,"DATA",Path(tmp)), patch.object(p,"today",return_value=DAY), patch.object(p,"Gemini") as gem, patch.object(p,"Telegram") as telegram, patch.object(p,"discover",return_value=[{"id":"abc","name":"Example","url":"https://example.com","discovery":"seed"}]), patch.object(p,"get_source",return_value=(SOURCE,"https://example.com")), patch.object(p.time,"sleep"), patch.object(p,"remote_checkpoint"):
            gem.return_value.model="test-model"
            gem.return_value.json.side_effect=[self.draft(),{"pass":True,"issues":[]}]
            telegram.return_value.send.return_value={"message_id":44}
            telegram.return_value.call.return_value=5
            materials,events=[],[]
            p.collect(materials,events,1)
            self.assertEqual(materials[0]["status"],"ready")
            p.publish(materials,events,"abc")
            self.assertEqual(materials[0]["status"],"published")
            self.assertTrue((Path(tmp)/"stats.json").exists())
            self.assertIn("https://t.me/CreativeOp/44",(Path(tmp)/"stats.json").read_text())
            self.assertIn("Telegram Bot API",(Path(tmp)/"audience.csv").read_text())

if __name__=="__main__":
    unittest.main()
