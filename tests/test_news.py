import tempfile, unittest
from pathlib import Path
from gss.database import Database
from gss.marketdata import init_market_db
from gss.news import init_news, create_source, create_article, moderate_article, get_articles, get_article, set_source_status

class NewsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=Database(str(Path(self.tmp.name)/'news.sqlite3'))
        init_market_db(self.db); init_news(self.db); self.user=self.db.register('editor@example.com','hash')
    def tearDown(self): self.tmp.cleanup()
    def test_article_is_draft_and_not_public(self):
        src=create_source(self.db,'Example Exchange','https://example.com','licensed')
        article=create_article(self.db,{'source_id':src['id'],'title':'Issuer update','canonical_url':'https://example.com/a1','article_type':'company_announcement','symbol':'AAPL'},self.user['id'])
        self.assertEqual(article['status'],'draft'); self.assertEqual(get_articles(self.db),[])
    def test_publication_requires_active_licensed_verified_source(self):
        src=create_source(self.db,'Licensed Source','https://example.com','licensed')
        article=create_article(self.db,{'source_id':src['id'],'title':'Market update','canonical_url':'https://example.com/a2'},self.user['id'])
        with self.assertRaisesRegex(ValueError,'active'): moderate_article(self.db,article['id'],'published',self.user['id'],True)
        set_source_status(self.db,src['id'],True)
        with self.assertRaisesRegex(ValueError,'Explicit'): moderate_article(self.db,article['id'],'published',self.user['id'],False)
        out=moderate_article(self.db,article['id'],'published',self.user['id'],True)
        self.assertEqual(out['status'],'published'); self.assertEqual(len(get_articles(self.db)),1)
    def test_unverified_license_cannot_publish(self):
        src=create_source(self.db,'Unverified','https://example.org')
        set_source_status(self.db,src['id'],True)
        a=create_article(self.db,{'source_id':src['id'],'title':'x','canonical_url':'https://example.org/x'},self.user['id'])
        with self.assertRaisesRegex(ValueError,'license'): moderate_article(self.db,a['id'],'published',self.user['id'],True)
    def test_invalid_url_and_duplicate_url_rejected(self):
        with self.assertRaises(ValueError): create_article(self.db,{'title':'x','canonical_url':'javascript:alert(1)'},self.user['id'])
        a={'title':'x','canonical_url':'https://example.net/x'}; create_article(self.db,a,self.user['id'])
        with self.assertRaises(Exception): create_article(self.db,a,self.user['id'])
    def test_public_article_detail_hides_unpublished(self):
        src=create_source(self.db,'Licensed','https://example.com','licensed'); set_source_status(self.db,src['id'],True)
        a=create_article(self.db,{'source_id':src['id'],'title':'AAPL earnings','canonical_url':'https://example.com/a3','symbol':'AAPL'},self.user['id'])
        self.assertIsNone(get_article(self.db,a['id']))
        moderate_article(self.db,a['id'],'published',self.user['id'],True)
        self.assertEqual(get_article(self.db,a['id'])['symbol'],'AAPL')

if __name__=='__main__': unittest.main()
